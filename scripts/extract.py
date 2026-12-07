#!/usr/bin/env python3
"""PARALLAX — extract a Hermes estate into parallax-data.json (v2 schema).

Read-only walk of the real sources. Decisions live in sources/history/lenses/edges/
islands; this module only assembles. Re-run after any cleanup, then re-render:

    .venv/bin/python scripts/extract.py && .venv/bin/python scripts/render.py

The estate root, the Hermes home and the unit scope come from the environment
(see scripts/settings.py), so nothing about one machine is compiled in.
"""
import glob
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import anchors as anchor_mod  # noqa: E402
import edges as edge_mod  # noqa: E402
import history  # noqa: E402
import islands as island_mod  # noqa: E402
import lenses  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

import yaml  # noqa: E402

H = settings.HERMES_HOME
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'parallax-data.json'
PROJECTS = settings.ESTATE_ROOT
TODAY = datetime.now(timezone.utc).date()
START = date.fromisoformat(settings.SINCE) if settings.SINCE else date.fromordinal(
    TODAY.toordinal() - 30)
STATE_KNOWN_FROM = settings.STATE_KNOWN_FROM
LIMITS = {'max_per_skill': 4}
WIDTH, HEIGHT = 960, 780


def sh(*args) -> str:
    """Run a command, returning '' when it is not installed.

    `systemctl` does not exist on macOS, Windows or a container without systemd, and the
    extractor must still map the rest of the install rather than dying on the first read.
    """
    try:
        return subprocess.run(list(args), capture_output=True, text=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def unit_rows(pattern: str) -> dict[str, list[str]]:
    """The systemd user units to consider, keyed by unit name.

    An empty *pattern* lists everything and lets `unit_facts` plus the estate root decide
    which units are relevant, so the extractor is not tied to one naming convention.
    """
    out: dict[str, list[str]] = {}
    for line in sh('systemctl', '--user', 'list-units', pattern or '*',
                   '--no-legend', '--plain', '--all').splitlines():
        parts = line.split()
        if parts and parts[0].endswith(('.service', '.timer', '.socket', '.path')):
            out[parts[0]] = parts
    return out


def parse_unit_facts(text: str) -> dict[str, dict]:
    """Parse `systemctl show -p Id -p ExecStart -p WorkingDirectory -p TriggeredBy` output.

    Properties are alphabetical and units are separated by a blank line, so ``Id=`` arrives
    *after* the values it belongs to. Keying off the block, not the last Id seen, is what keeps
    each unit's ExecStart with its own unit — read it line-first and every service inherits the
    previous unit's working directory, which looks like six correct edges pointing at the wrong
    directories.
    """
    facts: dict[str, dict] = {}
    for block in text.split('\n\n'):
        unit, rec = None, {'exec': '', 'workdir': '', 'triggered_by': ''}
        for line in block.splitlines():
            key, _, val = line.partition('=')
            if key == 'Id':
                unit = val.strip()
            elif key == 'ExecStart':
                rec['exec'] = val
            elif key == 'WorkingDirectory':
                rec['workdir'] = val
            elif key == 'TriggeredBy':
                rec['triggered_by'] = val.strip()
        if unit:
            facts[unit] = rec
    return facts


def unit_facts(names: list[str]) -> dict[str, dict]:
    """ExecStart, WorkingDirectory and TriggeredBy per unit, in one systemctl call."""
    if not names:
        return {}
    return parse_unit_facts(
        sh('systemctl', '--user', 'show', *names, '-p', 'Id', '-p', 'ExecStart',
           '-p', 'WorkingDirectory', '-p', 'TriggeredBy'))


def write_atomic(path: Path, text: str) -> None:
    """Replace *path* in one step: a request must never be served a half-written file."""
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)


def read_text(path: Path) -> str:
    """File text, or '' when the source is absent.

    A fresh Hermes install has fewer files than a lived-in one — no curator ledger, no cron
    jobs, no memories yet. A first run has to produce an empty map, not a traceback.
    """
    try:
        return path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(out: Path | None = None) -> None:
    cfg = yaml.safe_load(read_text(H / 'config.yaml')) or {}
    disabled = set(((cfg.get('skills') or {}).get('disabled')) or [])
    skills = sources.load_skills(H / 'skills', disabled)
    usage = sources.load_usage(H / 'skills')
    ghosted = sources.ghosts(skills, usage)

    skill_text = {}
    for name, rec in skills.items():
        skill_text[name] = Path(rec['path']).read_text(encoding='utf-8', errors='replace').lower()

    # ---- history for skills
    ledger = []
    for line in read_text(H / 'skills/.curator_ledger.jsonl').splitlines():
        try:
            ledger.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    tool_events = []
    try:
        con = sqlite3.connect(f'file:{H}/state.db?mode=ro', uri=True)
        for ts, tc in con.execute(
                "select timestamp, tool_calls from messages where tool_name in ('skill_manage','skill_view')"):
            if not tc or not ts:
                continue
            for name in skills:
                if f'"{name}"' in tc or f"'{name}'" in tc or f'name={name}' in tc:
                    tool_events.append((ts, name))
        con.close()
    except sqlite3.Error:
        pass
    hist = history.build(ledger, tool_events, {n: r['mtime'] for n, r in skills.items()})

    nodes = []

    def add(nid, **kw):
        kw.setdefault('lens', ['live'])
        kw.setdefault('date_known', False)
        kw.setdefault('state_known', True)
        kw.setdefault('first_seen', None)
        kw.setdefault('events', [])
        kw.setdefault('uses', 0)
        kw.setdefault('last_used', '')
        kw.setdefault('desc', '')
        kw.setdefault('path', '')
        kw.setdefault('enabled', True)
        nodes.append(dict(id=nid, **kw))

    # ---- skills
    for name, rec in sorted(skills.items()):
        h = hist.get(name, {})
        u = usage.get(name, {})
        node = {'id': f'skill:{name}', 'label': name, 'kind': 'skill', 'cat': rec['cat'],
                'enabled': rec['enabled'], 'uses': u.get('use_count') or 0,
                'last_used': (u.get('last_used_at') or '')[:10],
                'first_seen': h.get('first_seen'), 'date_known': bool(h.get('date_known')),
                'events': h.get('events') or [],
                'state_known': (not STATE_KNOWN_FROM) or TODAY.isoformat() >= STATE_KNOWN_FROM,
                'desc': rec['desc'], 'path': str(rec['path']).replace(str(H), '~/.hermes')}
        node['lens'] = lenses.tag(node, usage, TODAY)
        nodes.append(node)

    # ---- ghosts: usage history, no file
    for name, g in sorted(ghosted.items()):
        add(f'removed:{name}', label=name, kind='removed', cat='removed', enabled=False,
            uses=g['uses'], last_used=g['last_used'], lens=['removed'], date_known=bool(g['last_used']),
            first_seen=g['last_used'] or None,
            desc='usage record with no skill on disk',
            events=[g['last_used']] if g['last_used'] else [])

    # ---- memory + user facts
    for i, entry in enumerate(x for x in read_text(H / 'memories/MEMORY.md').split('\n§\n') if x.strip()):
        add(f'mem:{i}', label=' '.join(entry.split()[:3]), kind='memory', cat='memory',
            desc=entry.strip()[:400], path='~/.hermes/memories/MEMORY.md')
    for i, entry in enumerate(x for x in read_text(H / 'memories/USER.md').split('\n§\n') if x.strip()):
        add(f'user:{i}', label=' '.join(entry.split()[:3]), kind='user', cat='profile',
            desc=entry.strip()[:400], path='~/.hermes/memories/USER.md')

    # ---- project dirs and loose artifacts
    # a directory named after a skill needs its own label, or the page draws two nodes that
    # look like the same entity (and every label-based lookup picks whichever came first)
    skill_names = {n['label'] for n in nodes if n['kind'] == 'skill'}
    for p in sorted(PROJECTS.iterdir() if PROJECTS.is_dir() else []):
        if p.resolve() == ROOT:          # never map this tool's own checkout
            continue
        label = p.name if p.name not in skill_names else f'{p.name} dir'
        try:
            mt = p.stat().st_mtime
            if p.is_dir():
                size = sum(f.stat().st_size for f in p.rglob('*') if f.is_file())
                add(f'proj:{p.name}', label=label, kind='project', cat='project',
                    desc=f'{size / 1e6:.1f} MB', path=str(p), mtime=round(mt))
            else:
                add(f'art:{p.name}', label=label, kind='artifact', cat='project',
                    desc=f'{p.stat().st_size / 1e3:.0f} KB', path=str(p), mtime=round(mt))
        except OSError:
            # a dangling symlink or an unreadable entry is not a reason to fail the whole map
            continue

    # ---- cron jobs
    cron_text = {}
    try:
        jobs = json.loads(read_text(H / 'cron/jobs.json') or '{}').get('jobs') or []
    except json.JSONDecodeError:
        jobs = []
    for job in jobs:
        created = (job.get('created_at') or '')[:10]
        node = {'id': f"cron:{job.get('name') or job['id']}", 'label': job.get('name') or job['id'],
                'kind': 'cron', 'cat': 'cron', 'enabled': bool(job.get('enabled')),
                'uses': (job.get('repeat') or {}).get('completed') or 0,
                'last_used': (job.get('last_run_at') or '')[:10],
                'first_seen': created or None, 'date_known': bool(created),
                'events': [created] if created else [],
                'desc': f"{job.get('schedule_display', '')} · last {str(job.get('last_run_at'))[:10]}"
                        f" · {job.get('last_status', '')}",
                'path': '~/.hermes/cron/jobs.json'}
        node['lens'] = lenses.tag(node, usage, TODAY)
        nodes.append(node)
        cron_text[node['id']] = cron_blob(job)

    # ---- systemd units
    # `list-timers --plain` starts each row with the weekday, so the unit name is the
    # second-to-last field; reading field 0 collected {"Mon","Tue",...} and every
    # timer-driven service looked switched off.
    timers = {ln.split()[-2] for ln in sh('systemctl', '--user', 'list-timers', '--all',
                                          '--no-legend', '--plain').splitlines() if len(ln.split()) >= 2}
    units = {}
    parts_of = unit_rows(settings.UNIT_GLOB)
    facts = unit_facts(list(parts_of))
    if not settings.UNIT_GLOB:
        # no explicit scope: keep the units that actually point inside the project root
        facts = {u: f for u, f in facts.items()
                 if str(PROJECTS) in f['exec'] + ' ' + f['workdir']}
    # a timer that drives a oneshot service is not a second entity: fold it into the service
    services = {u.split('.')[0] for u in facts if u.endswith('.service')}
    for unit in [u for u in facts if not (u.endswith('.timer') and u.split('.')[0] in services)]:
        parts = parts_of[unit]
        base = unit.split('.')[0]
        enabled = sh('systemctl', '--user', 'is-enabled', unit).strip() in ('enabled', 'static')
        timer_active = bool(facts[unit].get('triggered_by')) or any(
            t.split('.')[0] == base for t in timers)
        units[unit] = facts[unit]
        node = {'id': f'svc:{unit}', 'label': base, 'kind': 'service', 'cat': 'service',
                'enabled': enabled or timer_active, 'timer_active': timer_active,
                'desc': ' '.join(parts[1:]), 'path': f'systemd --user {unit}'}
        node['lens'] = lenses.tag(node, usage, TODAY)
        nodes.append(node)

    # ---- profiles (fork counts, not edges)
    base_hashes = {n: sha(Path(r['path'])) for n, r in skills.items()}
    profile_info = {}
    for pdir in sorted((H / 'profiles').iterdir() if (H / 'profiles').is_dir() else []):
        if not pdir.is_dir() or not (pdir / 'skills').exists():
            continue
        same, diverged, unique = 0, 0, 0
        drifted, texts = [], []
        for p in (pdir / 'skills').rglob('SKILL.md'):
            body = p.read_text(encoding='utf-8', errors='replace')
            m = re.search(r'^name:\s*(\S+)', body, re.M)
            if not m:
                continue
            name = m.group(1).strip('"\'')
            texts.append(body[:4000])
            if name not in base_hashes:
                unique += 1
            elif sha(p) == base_hashes[name]:
                same += 1
            else:
                diverged += 1
                drifted.append(name)
        add(f'profile:{pdir.name}', label=f'{pdir.name} profile', kind='profile', cat='profile',
            desc=f'{same + diverged + unique} skills · {same} identical · {diverged} diverged · {unique} unique',
            diverged=diverged, path=str(pdir))
        profile_info[pdir.name] = {'text': '\n'.join(texts), 'diverged': drifted}

    # ---- edges
    edge_mod.configure_root(PROJECTS)
    all_edges = edge_mod.measured(nodes, skill_text, LIMITS)
    all_edges += edge_mod.similar(nodes, skill_text, threshold=0.16, max_per_skill=2)
    fact_text = {n['id']: (n.get('desc') or '') for n in nodes if n['kind'] in ('memory', 'user')}
    fact_text.update(cron_text)
    all_edges += edge_mod.mentions(nodes, fact_text)
    all_edges += edge_mod.name_links(nodes)
    docs = doc_texts(nodes, cron_text)
    all_edges += edge_mod.doc_paths(nodes, docs)
    all_edges += edge_mod.inventory_links(nodes, docs)
    all_edges += edge_mod.unit_links(nodes, units)
    all_edges += edge_mod.profile_links(nodes, profile_info)
    all_edges += inferred_associations(nodes, skill_text)

    isl = island_mod.compute(nodes, WIDTH, HEIGHT)
    for i in isl:
        # normalised so the page can lay out at any window size
        i['nx'], i['ny'] = round(i['cx'] / WIDTH, 4), round(i['cy'] / HEIGHT, 4)
    pos = anchor_mod.compute(nodes, all_edges, isl, WIDTH, HEIGHT)
    for n in nodes:
        ax, ay = pos.get(n['id']) or [WIDTH / 2, HEIGHT / 2]
        n['anchor'] = [round(ax / WIDTH, 4), round(ay / HEIGHT, 4)]   # 0..1

    data = {
        'nodes': nodes,
        'edges': all_edges,
        'islands': isl,
        'meta': {
            'today': TODAY.isoformat(),
            'dates': day_range(START, TODAY),
            'state_known_from': STATE_KNOWN_FROM or None,
            'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%MZ'),
            'dormancy_days': lenses.DEFAULT_RULES['dormancy_days'],
        },
    }
    target = out or OUT
    write_atomic(target, json.dumps(data))
    n = len(nodes)
    e = len(all_edges)
    print(settings.describe())
    if not PROJECTS.is_dir():
        print(f'warning: {PROJECTS} is not a directory — no project nodes were mapped; '
              f'set PARALLAX_ROOT to the tree you want to see')
    print(f'{n} nodes, {e} edges -> {target}')
    print('kinds:', {k: sum(1 for x in nodes if x['kind'] == k) for k in sorted({x['kind'] for x in nodes})})
    print('lenses:', lenses.counts(nodes))
    print('edges:', {k: sum(1 for x in all_edges if x['k'] == k) for k in sorted({x['k'] for x in all_edges})})
    print('evidence:', {k: sum(1 for x in all_edges if x['evidence'] == k)
                        for k in sorted({x['evidence'] for x in all_edges})})


TEXT_EXT = {'.md', '.txt', '.json', '.yaml', '.yml', '.py', '.sh', '.ps1', '.html', '.csv', '.toml'}
SKIP_DIRS = {'.git', 'node_modules', '.venv', '__pycache__', '.cache', '.pytest_cache',
             '.mypy_cache', 'dist', 'build', 'backups'}
MAX_DOC_FILES, MAX_DOC_BYTES = 300, 512_000


def _safe_text(path: Path) -> str:
    """File contents, or '' when it is too big or is really a binary."""
    try:
        if path.stat().st_size > MAX_DOC_BYTES:
            return ''
        raw = path.read_bytes()
    except OSError:
        return ''
    if b'\0' in raw[:8192]:          # a .bak or a .bin wearing a text extension
        return ''
    return raw.decode('utf-8', 'replace')


def cron_blob(job: dict) -> str:
    """A cron job's prompt, plus whatever its wrapper script says."""
    parts = [str(job.get('prompt') or '')]
    scripts = (H / 'scripts').resolve()
    for key in ('script', 'monitor_script'):
        name = job.get(key)
        if not name:
            continue
        path = (scripts / str(name)).resolve()
        if scripts not in path.parents:      # a job may not point outside ~/.hermes/scripts
            continue
        parts.append(str(name) + '\n' + _safe_text(path))
    return '\n'.join(p for p in parts if p)


def _text_files(root: Path):
    """Text files under *root*, pruning heavy directories instead of filtering after the walk.

    `rglob('*')` descends into node_modules and .git and only then discards them, which on a
    large checkout costs seconds per rebuild.
    """
    import os
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            f = Path(dirpath) / name
            if f.suffix.lower() in TEXT_EXT:
                yield f


def doc_texts(nodes: list[dict], cron_text: dict[str, str]) -> dict[str, list[str]]:
    """The documents owned by each satellite node.

    A project directory's own files are the only record of which skills work on it, a loose
    root file may be an inventory of skills, and a cron wrapper script names the directory it
    drives. Reading them here is what turns three classes of floating node into measured edges.
    """
    docs: dict[str, list[str]] = {}
    for n in nodes:
        if n.get('kind') == 'project' and n.get('path'):
            texts = []
            try:
                for f in _text_files(Path(n['path'])):
                    if len(texts) >= MAX_DOC_FILES:
                        break
                    t = _safe_text(f)
                    if t:
                        texts.append(t)
            except OSError:
                pass
            if texts:
                docs[n['id']] = texts
        elif n.get('kind') == 'artifact' and n.get('path'):
            t = _safe_text(Path(n['path']))
            if t:
                docs[n['id']] = [t]
    for nid, text in cron_text.items():
        if text:
            docs[nid] = [text]
    return docs


def inferred_associations(nodes: list[dict], skill_text: dict[str, str]) -> list[dict]:
    """memory/user → skill, and project → skill: keyword overlap. Always inferred."""
    import math
    from collections import Counter

    def toks(t):
        return [w for w in re.findall(r'[a-z][a-z0-9_-]{2,}', t.lower()) if w not in edge_mod.STOP]

    docs = {n['id']: Counter(toks(skill_text[n['label']])) for n in nodes
            if n['kind'] == 'skill' and n['label'] in skill_text}
    total = len(docs) or 1
    df = Counter()
    for c in docs.values():
        df.update(set(c))
    idf = {w: math.log((total + 1) / (d + 1)) + 1 for w, d in df.items()}

    def vec(tokens):
        v = {w: (1 + math.log(k)) * idf[w] for w, k in Counter(tokens).items() if idf.get(w, 0) > 1.4}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / norm for w, x in v.items()}

    svecs = {}
    for k, c in docs.items():
        norm = math.sqrt(sum(((1 + math.log(v)) * idf[w]) ** 2 for w, v in c.items() if idf.get(w, 0) > 1.4)) or 1
        svecs[k] = {w: (1 + math.log(v)) * idf[w] / norm for w, v in c.items() if idf.get(w, 0) > 1.4}

    out, seen = [], set()
    for n in nodes:
        if n['kind'] not in ('memory', 'user', 'project', 'artifact'):
            continue
        v = vec(toks(n.get('desc', '') + ' ' + n.get('label', '')))
        scored = []
        for sid, sv in svecs.items():
            s = sum(x * sv.get(w, 0) for w, x in v.items())
            if s > (0.06 if n['kind'] in ('memory', 'user') else 0.10):
                scored.append((s, sid))
        scored.sort(reverse=True)
        for s, sid in scored[:2]:
            key = tuple(sorted((n['id'], sid)))
            if key in seen:
                continue
            seen.add(key)
            out.append({'s': n['id'], 't': sid, 'k': 'about' if n['kind'] in ('memory', 'user') else 'topic',
                        'evidence': 'inferred', 'w': round(s, 2), 'provenance': []})
    return out


def doctor() -> int:
    """Print what each source contributes, so a thin map explains itself.

    Every check reads the same files the extractor does; none of them guess. The exit code is
    0 when there is something to map and 1 when there is not, which makes it usable in CI or a
    first-run script.
    """
    cfg = yaml.safe_load(read_text(H / 'config.yaml')) or {}
    disabled = set(((cfg.get('skills') or {}).get('disabled')) or [])
    skills = sources.load_skills(H / 'skills', disabled)
    usage = sources.load_usage(H / 'skills')
    ledger = [ln for ln in read_text(H / 'skills/.curator_ledger.jsonl').splitlines() if ln.strip()]
    memory = [x for x in read_text(H / 'memories/MEMORY.md').split('\n§\n') if x.strip()]
    user = [x for x in read_text(H / 'memories/USER.md').split('\n§\n') if x.strip()]
    try:
        jobs = json.loads(read_text(H / 'cron/jobs.json') or '{}').get('jobs') or []
    except json.JSONDecodeError:
        jobs = []
    profiles = [p for p in (H / 'profiles').iterdir() if (p / 'skills').is_dir()] \
        if (H / 'profiles').is_dir() else []
    projects = [p for p in PROJECTS.iterdir() if p.resolve() != ROOT] if PROJECTS.is_dir() else []
    has_systemd = bool(sh('systemctl', '--version'))
    units = unit_rows(settings.UNIT_GLOB) if has_systemd else {}

    rows = [
        ('hermes home', H.is_dir(), str(H)),
        ('skills', (H / 'skills').is_dir(), _count(len(skills), 'skill')),
        ('usage', (H / 'skills/.usage.json').exists(), _count(len(usage), 'record')),
        ('ledger', (H / 'skills/.curator_ledger.jsonl').exists(), _count(len(ledger), 'event')),
        ('state.db', (H / 'state.db').exists(), ''),
        ('memory', (H / 'memories/MEMORY.md').exists(), _count(len(memory), 'entry')),
        ('user facts', (H / 'memories/USER.md').exists(), _count(len(user), 'entry')),
        ('cron', (H / 'cron/jobs.json').exists(), _count(len(jobs), 'job')),
        ('profiles', (H / 'profiles').is_dir(), _count(len(profiles), 'profile')),
        ('project root', PROJECTS.is_dir(), _count(len(projects), 'entry')),
        ('units', has_systemd, _count(len(units), 'unit') if has_systemd else 'no systemd here'),
    ]

    print(f'parallax --check\n  root   {PROJECTS}\n  hermes {H}\n')
    for label, present, detail in rows:
        print(f'  {label:<13} {"found" if present else "MISSING":<9} {detail}'.rstrip())

    mappable = bool(skills or projects)
    if mappable:
        print('\nSomething to map: run scripts/extract.py, then scripts/render.py.')
    else:
        print('\nNothing to map. Point HERMES_HOME at your Hermes home and PARALLAX_ROOT at a '
              'directory of projects.')
    return 0 if mappable else 1


def _count(n: int, noun: str) -> str:
    if not n:
        return 'none'
    plural = {'entry': 'entries', 'category': 'categories'}.get(noun, noun + 's')
    return f'{n} {noun if n == 1 else plural}'


def day_range(start: date, end: date) -> list[str]:
    days, cur = [], start
    while cur <= end:
        days.append(cur.isoformat())
        cur = date.fromordinal(cur.toordinal() + 1)
    return days


if __name__ == '__main__':
    import argparse

    ap = argparse.ArgumentParser(description='Extract a Hermes install into parallax-data.json.')
    ap.add_argument('--check', action='store_true',
                    help='report what each source contributes and exit; writes nothing')
    args = ap.parse_args()
    if args.check:
        raise SystemExit(doctor())
    main()
