"""Read-only readers for the sources PARALLAX maps.

Each reader takes an explicit path so tests can point it at a fixture tree. Nothing here
interprets meaning: this module produces records, not edges, tags or layout.
"""
import json
import pathlib
import re

import yaml

FRONTMATTER = re.compile(r'\A---\n(.*?)\n---\s*\n', re.S)


def _parse_skill(path: pathlib.Path) -> dict:
    text = path.read_text(encoding='utf-8', errors='replace')
    meta: dict = {}
    block = FRONTMATTER.match(text)
    if block:
        try:
            loaded = yaml.safe_load(block.group(1))
            if isinstance(loaded, dict):
                meta = loaded
        except yaml.YAMLError:
            meta = {}          # a hand-broken header must not lose the skill
    name = str(meta.get('name') or '').strip()
    if not name:
        m = re.search(r'^name:\s*(\S+)', text, re.M)
        name = m.group(1).strip('"\'') if m else path.parent.name
    return {
        'name': name,
        'desc': ' '.join(str(meta.get('description') or '').split()),
        'path': path,
        'mtime': path.stat().st_mtime,
    }


def load_skills(skills_dir: pathlib.Path, disabled: set[str]) -> dict[str, dict]:
    """Return {name: {name, cat, enabled, path, desc, mtime}} for every SKILL.md under skills_dir."""
    skills_dir = pathlib.Path(skills_dir)
    out: dict[str, dict] = {}
    for p in sorted(skills_dir.rglob('SKILL.md')):
        rec = _parse_skill(p)
        rel = p.relative_to(skills_dir)
        rec['cat'] = rel.parts[0] if len(rel.parts) > 1 else 'root'
        rec['enabled'] = rec['name'] not in disabled
        out[rec['name']] = rec
    return out


def load_usage(skills_dir: pathlib.Path) -> dict[str, dict]:
    """Return usage records keyed by skill name.

    `.usage.json` is inconsistent: most keys are bare names, some are `category/name`.
    Fold to the last path segment and keep the richer record when two keys collide. A
    truncated or hand-broken file yields no usage rather than aborting the whole map.
    """
    path = pathlib.Path(skills_dir) / '.usage.json'
    try:
        raw = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict] = {}
    for key, rec in raw.items():
        if not isinstance(rec, dict):
            continue
        name = key.split('/')[-1]
        prev = out.get(name)
        if prev is None or (rec.get('use_count') or 0) > (prev.get('use_count') or 0):
            out[name] = dict(rec, key=key)
    return out


def ghosts(skills: dict[str, dict], usage: dict[str, dict]) -> dict[str, dict]:
    """Usage records with no skill file on disk: real use history, nothing to load."""
    out = {}
    for name, rec in usage.items():
        if name in skills:
            continue
        out[name] = {
            'name': name,
            'uses': rec.get('use_count') or 0,
            'last_used': (rec.get('last_used_at') or '')[:10],
        }
    return out
