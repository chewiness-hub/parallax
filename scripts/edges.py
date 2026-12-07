"""Edges, and the difference between a fact and a guess.

`measured` edges need a receipt: a literal path, directory, unit, script or skill name
appearing in a body block, with the matched line stored on the edge. Matches whose
surroundings are a URL are rejected, and frontmatter is never scanned — the v1 spike
produced `artpipe → github` purely because artpipe's homepage is a github.com link.

`similar` edges come from TF-IDF cosine over the documents. They are inferences, carry no
provenance, and must be rendered in their own style.
"""
import math
import re
from collections import Counter

FRONTMATTER = re.compile(r'\A---\n.*?\n---\s*\n', re.S)
STOP = set("""the and for with use used using your you this that from into when which each other skill
agent file path run tool step also only just like than then they their them there here more most less some
any are was were been being not but can may should must will has have had does did done one two three first
second of to in on is be as at by it if so over under per via e g i""".split())
SNIPPET = 40
SKILL_PATH = re.compile(r'\.hermes/skills/[A-Za-z0-9_-]+/([A-Za-z0-9_-]+)/SKILL\.md', re.I)

_ROOT = None


def configure_root(root) -> None:
    """Declare where the estate root is, so path evidence is matched without hardcoding it.

    Called once by the extractor; the tests call it with their own fixture root.
    """
    from pathlib import Path
    global _ROOT
    _ROOT = Path(root)


def _body(text: str) -> str:
    """Strip YAML frontmatter; only the prose below it counts as evidence."""
    return FRONTMATTER.sub('', text)


def _snippet(text: str, start: int, end: int) -> str:
    lo, hi = max(0, start - SNIPPET), min(len(text), end + SNIPPET)
    return ' '.join(text[lo:hi].split())[:120]


def _bad_context(text: str, start: int, end: int) -> bool:
    """True when a match is a URL, a filename/domain, inline code, or a link target.

    Those are mentions, not relationships: `opencode.ai` in a design-system list is not
    evidence that one skill depends on another.
    """
    if end < len(text) and text[end] == '.':
        return True
    window = text[max(0, start - SNIPPET): end + SNIPPET]
    return '://' in window or '](' in window or window.count('`') % 2 == 1


def _token_re(token: str) -> re.Pattern:
    return re.compile(r'(?<![a-z0-9])' + re.escape(token) + r'(?![a-z0-9])')


def measured(nodes: list[dict], skill_text: dict[str, str], limits: dict) -> list[dict]:
    """Literal edges with provenance. Returns [{s, t, k, evidence, w, provenance}]."""
    cap = int(limits.get('max_per_skill', 4))
    by_label = {}
    skill_ids = {}
    for n in nodes:
        if n.get('kind') in ('project', 'artifact', 'service'):
            tok = n['label'].replace('.service', '').replace('.timer', '').lower()
            if len(tok) >= 5:
                by_label.setdefault(tok, n['id'])
        elif n.get('kind') == 'skill':
            skill_ids[n['label']] = n['id']

    out, seen = [], set()
    for name, raw in skill_text.items():
        src = f'skill:{name}'
        body = _body(raw or '')
        low = body.lower()
        found = []
        for tok, tid in by_label.items():
            if tid == src:
                continue
            for m in _token_re(tok).finditer(low):
                if _bad_context(low, m.start(), m.end()):
                    continue
                found.append((m.start(), src, tid, 'dir' if tid.startswith(('proj:', 'art:')) else 'unit',
                              _snippet(low, m.start(), m.end())))
                break
        for other, oid in skill_ids.items():
            if oid == src or len(other) < 6:
                continue
            m = _token_re(other.lower()).search(low)
            if not m or _bad_context(low, m.start(), m.end()):
                continue
            found.append((m.start(), src, oid, 'skill', _snippet(low, m.start(), m.end())))

        found.sort()
        for _, s, t, kind, snip in found[:cap]:
            key = tuple(sorted((s, t)))
            if key in seen:
                continue
            seen.add(key)
            out.append({'s': s, 't': t, 'k': 'uses' if kind in ('dir', 'unit') else 'refs',
                        'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': kind, 'snippet': snip}]})
    return out


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r'[a-z][a-z0-9_-]{2,}', text.lower()) if w not in STOP]


def similar(nodes: list[dict], skill_text: dict[str, str], threshold: float = 0.12,
            max_per_skill: int = 2) -> list[dict]:
    """TF-IDF cosine edges between skills. Inferred, never a fact."""
    ids = {n['label']: n['id'] for n in nodes if n.get('kind') == 'skill' and n['label'] in skill_text}
    docs = {sid: Counter(_tokens(_body(skill_text[label]))) for label, sid in ids.items()}
    n = len(docs)
    if n < 2:
        return []
    df = Counter()
    for c in docs.values():
        df.update(set(c))
    idf = {w: math.log((n + 1) / (d + 1)) + 1 for w, d in df.items()}
    vecs = {}
    for sid, c in docs.items():
        v = {w: (1 + math.log(k)) * idf[w] for w, k in c.items() if idf[w] > 1.05}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vecs[sid] = {w: x / norm for w, x in v.items()}

    scored = []
    keys = list(vecs)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = vecs[keys[i]], vecs[keys[j]]
            if len(a) > len(b):
                a, b = b, a
            s = sum(x * b.get(w, 0) for w, x in a.items())
            if s > threshold:
                scored.append((s, keys[i], keys[j]))
    scored.sort(reverse=True)

    out, per = [], Counter()
    for s, a, b in scored:
        if per[a] >= max_per_skill or per[b] >= max_per_skill:
            continue
        per[a] += 1
        per[b] += 1
        out.append({'s': a, 't': b, 'k': 'similar', 'evidence': 'inferred',
                    'w': round(s, 2), 'provenance': []})
    return out


def unit_links(nodes: list[dict], units: dict[str, dict]) -> list[dict]:
    """service -> project, from what the unit file actually runs.

    A loopback service that serves a directory usually names it in ExecStart or
    WorkingDirectory. That is a measured fact with the unit line as its receipt, and it is
    the only thing that connects a project directory whose skills live in another profile.
    """
    projs = {n['label']: n['id'] for n in nodes
             if n.get('kind') in ('project', 'artifact') and n.get('path')}
    out, seen = [], set()
    for unit, info in units.items():
        svc = f'svc:{unit}'
        blob = _hay(' '.join(str(info.get(k) or '') for k in ('exec', 'workdir')))
        if not blob.strip():
            continue
        for label, pid in projs.items():
            m = _root_dir_re(label, r'(?=[/\s`)\]|,;:$"]|$)').search(blob)
            if not m:
                continue
            key = (svc, pid)
            if key in seen:
                continue
            seen.add(key)
            lo = max(blob.rfind('=', 0, m.start()), blob.rfind(';', 0, m.start()),
                     blob.rfind('{', 0, m.start()), 0)
            hi = blob.find(';', m.end())
            hi = m.end() + 24 if hi == -1 else min(hi, m.end() + 60)
            snippet = ' '.join(blob[lo:hi].split())[:110]
            out.append({'s': svc, 't': pid, 'k': 'serves', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'unit', 'snippet': snippet}]})
    return out


def profile_links(nodes: list[dict], profiles: dict[str, dict]) -> list[dict]:
    """profile -> project (what that profile's skills work on) and profile -> skill for
    copies that have diverged from the base skill.

    Identical copies stay a count in the dossier: 78 of them at one edge each would tether
    every skill to three hubs. A copy that has drifted is the thing you cannot trust.
    """
    projs = {n['label']: n['id'] for n in nodes
             if n.get('kind') in ('project', 'artifact') and n.get('path')}
    out, seen = [], set()
    for name, info in profiles.items():
        pid = f'profile:{name}'
        text = _hay(info.get('text'))
        for label, projid in projs.items():
            m = _root_dir_re(label, r'(?=[/\s`)\]|,;:$"]|$)').search(text)
            if not m:
                continue
            key = (pid, projid)
            if key in seen:
                continue
            seen.add(key)
            out.append({'s': pid, 't': projid, 'k': 'works-on', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'path',
                                        'snippet': ' '.join(text[max(0, m.start() - 30): m.end() + 20].split())[:120]}]})
        for skill in info.get('diverged') or []:
            sid = f'skill:{skill}'
            if sid not in {n['id'] for n in nodes}:
                continue
            key = (pid, sid)
            if key in seen:
                continue
            seen.add(key)
            out.append({'s': pid, 't': sid, 'k': 'fork', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'hash',
                                        'snippet': f'copy differs from the default-profile {skill}'}]})
    return out


def _label_re(label: str) -> re.Pattern:
    """Match a hyphen/underscore label against prose that spells it with spaces.

    ``nightly-report`` has to hit the sentence "Sweet Dreams weekly"; a literal token
    comparison never does, which left every such mention unlinked.
    """
    parts = [re.escape(p) for p in re.split(r'[-_\s]+', label.strip()) if p]
    return re.compile(r'(?<![a-z0-9])' + r'[\s_-]+'.join(parts) + r'(?![a-z0-9])', re.I)


def _aliases(nodes: list[dict]) -> dict[str, str]:
    """First word of a multi-word label, when it is long and unambiguous ("Meridian").

    A memory entry says "Meridian", never "acme-web". Only a segment of eight or
    more characters qualifies, and only when exactly one node owns it, so "session" from
    handoff-pack never becomes a magnet.
    """
    owners: dict[str, set[str]] = {}
    for n in nodes:
        if n.get('kind') not in ('project', 'artifact', 'skill', 'service'):
            continue
        for seg in re.split(r'[-_]', n['label']):
            if len(seg) >= 8:
                owners.setdefault(seg.lower(), set()).add(n['id'])
    return {seg: next(iter(ids)) for seg, ids in owners.items() if len(ids) == 1}


def mentions(nodes: list[dict], texts: dict[str, str], cap: int = 3) -> list[dict]:
    """fact -> the directory, service, skill or job it names outright.

    A memory line that says "mic-gate is parked" is a measured mention, and it is the only
    thing connecting a project directory that no skill and no unit refers to.
    """
    targets = {n['label'].replace('.service', '').replace('.timer', ''): n['id'] for n in nodes
               if n.get('kind') in ('project', 'artifact', 'service', 'cron', 'skill')
               and len(n['label']) >= 5}
    direct = {tid: _label_re(label) for label, tid in targets.items()}
    alias = {tid: re.compile(r'(?<![a-z0-9])' + re.escape(a) + r'(?![a-z0-9])', re.I)
             for a, tid in _aliases(nodes).items()}

    out = []
    for nid, text in texts.items():
        low = (text or '').lower()
        if not low:
            continue
        per = 0
        for tid, pat in list(direct.items()) + list(alias.items()):
            if tid == nid or per >= cap:
                continue
            m = pat.search(low)
            if not m or _bad_context(low, m.start(), m.end()):
                continue
            if any({e['s'], e['t']} == {nid, tid} for e in out):
                continue
            out.append({'s': nid, 't': tid, 'k': 'mentions', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'fact', 'snippet': _snippet(low, m.start(), m.end())}]})
            per += 1
    return out


def name_links(nodes: list[dict]) -> list[dict]:
    """project directory -> skill, when the two carry the same name.

    `handoff-pack/` on disk and the `handoff-pack` skill are one
    subject with two artefacts. The name is the evidence, so the receipt says so.
    """
    dirs = [n for n in nodes if n.get('kind') in ('project', 'artifact')]
    skills = [n for n in nodes if n.get('kind') == 'skill']
    out = []
    for d in dirs:
        dl = _bare(d['id']).lower()
        for s in skills:
            sl = _bare(s['id']).lower()
            if sl == dl:
                why = 'directory name equals skill name'
            elif sl.startswith(dl + '-') or dl.startswith(sl + '-'):
                why = 'directory and skill share a name prefix'
            else:
                continue
            out.append({'s': d['id'], 't': s['id'], 'k': 'uses', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'name', 'snippet': f'{why}: {dl} / {sl}'}]})
    return out


def _bare(node_id: str) -> str:
    """The name inside a node id: `proj:x`, `skill:x`, `art:x` all carry the same subject."""
    return node_id.split(':', 1)[1]


def _root_forms() -> tuple[str, ...]:
    """The spellings a document may use for the estate root, always with forward slashes.

    Windows paths arrive with backslashes from ``str(Path)``; the matchers normalise the text
    they read instead, so one posix-looking pattern works on every platform.
    """
    if _ROOT is None:
        return ()
    forms = [str(_ROOT).replace('\\', '/'), '~/' + _ROOT.name]
    return tuple(dict.fromkeys(forms))


def _hay(text: str) -> str:
    """Lowercased text with Windows separators folded, for path matching."""
    return (text or '').lower().replace('\\', '/')


def _root_any_re() -> re.Pattern:
    """The estate root followed by one path segment, capturing that segment."""
    forms = '|'.join(re.escape(f) for f in _root_forms())
    if not forms:
        return re.compile(r'(?!x)x')
    return re.compile(r'(?:' + forms + r')/([A-Za-z0-9._-]+)', re.I)


def _root_dir_re(label: str, tail: str = r'(?=[/\s`)\]|,;:$]|$)') -> re.Pattern:
    """The estate root followed by exactly *label*, for unit and profile evidence."""
    forms = '|'.join(re.escape(f) for f in _root_forms())
    if not forms:
        return re.compile(r'(?!x)x')
    return re.compile(r'(?:' + forms + r')/' + re.escape(label) + tail, re.I)


def doc_paths(nodes: list[dict], docs: dict[str, list[str]], cap: int = 4) -> list[dict]:
    """node -> the directory or skill its own documents name by absolute path.

    A project's docs are the one place that records which skills work on it, and a cron
    wrapper script names the directory it drives. Both are addresses, not adjectives, so
    the edge is measured and the matched line is the receipt.
    """
    projs = {n['label'].lower(): n['id'] for n in nodes
             if n.get('kind') in ('project', 'artifact') and n.get('path')}
    skills = {n['label'].lower(): n['id'] for n in nodes if n.get('kind') == 'skill'}
    path_re = _root_any_re()
    out, seen = [], set()
    for src, texts in docs.items():
        found = []
        for text in texts:
            low = _hay(text)
            for m in path_re.finditer(low):
                tid = projs.get(m.group(1).rstrip('.,;:').lower())
                if tid and tid != src:
                    found.append((m.start(), tid, 'works-with', _snippet(low, m.start(), m.end())))
            for m in SKILL_PATH.finditer(low):
                tid = skills.get(m.group(1).lower())
                if tid and tid != src:
                    found.append((m.start(), tid, 'uses', _snippet(low, m.start(), m.end())))
        found.sort()
        per = 0
        for _, tid, kind, snip in found:
            key = (src, tid)
            if key in seen or per >= cap:
                continue
            seen.add(key)
            per += 1
            out.append({'s': src, 't': tid, 'k': kind, 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'path', 'snippet': snip}]})
    return out


def inventory_links(nodes: list[dict], docs: dict[str, list[str]], cap: int = 3) -> list[dict]:
    """A loose root file that lists skills by bare name (a lockfile, a ranking) -> those skills.

    Only for artefacts, only for names of eight characters or more, only when the file names
    at least three of them: an inventory is a reference, a passing word is not.
    """
    arts = {n['id'] for n in nodes if n.get('kind') == 'artifact'}
    skills = {n['label'].lower(): n['id'] for n in nodes
              if n.get('kind') == 'skill' and len(n['label']) >= 8}
    out = []
    for src, texts in docs.items():
        if src not in arts:
            continue
        counts: Counter = Counter()
        snips: dict[str, str] = {}
        for text in texts:
            low = _hay(text)
            for label, tid in skills.items():
                m = _token_re(label).search(low)
                if not m or _bad_context(low, m.start(), m.end()):
                    continue
                counts[tid] += 1
                snips.setdefault(tid, _snippet(low, m.start(), m.end()))
        if len(counts) < 3:
            continue
        for tid, _ in counts.most_common(cap):
            out.append({'s': src, 't': tid, 'k': 'refs', 'evidence': 'measured', 'w': 1,
                        'provenance': [{'kind': 'path', 'snippet': snips[tid]}]})
    return out
