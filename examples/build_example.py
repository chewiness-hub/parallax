#!/usr/bin/env python3
"""Build the demo page from a synthetic Hermes home and project tree.

    .venv/bin/python examples/build_example.py

Writes ``examples/parallax-data.json`` and ``examples/parallax.html``. Nothing here reads a
real install: the home, the skills, the memories and the projects are all created in a
temporary directory first, which is what makes the output safe to publish.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))

SKILLS = {
    ('graphics', 'rendering'): (
        'Draw a force-directed graph on a canvas, with labels placed by collision.',
        'The demo projects under `~/code/alpha` use this for their bloom pass.'),
    ('graphics', 'typography'): (
        'Pair a display face with a mono face and keep the label budget honest.',
        'Used by rendering whenever a label would overlap another.'),
    ('data', 'data-shaping'): (
        'Turn records into nodes and edges, keeping the line that proves each link.',
        'Reads the raw store, writes `data.json` next to the page.'),
    ('data', 'provenance'): (
        'Every measured edge carries a snippet; an inference is never drawn as a fact.',
        'Rejects a match whose surroundings are a URL or inline code.'),
    ('ops', 'deploy'): (
        'Ship a loopback service behind a tunnel you already trust.',
        'Serves `~/code/alpha` on 127.0.0.1 and is mounted at a path.'),
    ('ops', 'backup'): (
        'Snapshot the curated state nightly and keep the last fourteen days.',
        'Skips the clone at `~/code/beta` because it is rebuilt from git.'),
}

PROJECTS = {
    'alpha': 'alpha owns the renderer. It reads `~/code/beta` for the shared theme,\n'
             'and the canvas work follows `.hermes/skills/graphics/rendering/SKILL.md`.\n',
    'beta': 'beta holds the theme tokens and nothing else.\n',
    'gamma': '',
}

MEMORIES = ['alpha is the active project; do not rename its directory.\n'
            '§\nbeta is a dependency of alpha, not a separate product.\n',
            'A weekly digest touches beta every Monday.\n']

CRON = {'jobs': [{
    'id': 'demo-digest', 'name': 'weekly digest', 'enabled': True,
    'schedule_display': '0 9 * * 1', 'created_at': '2026-11-21T09:00:00Z',
    'last_run_at': '2026-12-01T09:00:00Z', 'last_status': 'ok',
    'prompt': 'Summarise activity in ~/code/beta and post it.',
}]}


def make_fixture(base: Path) -> tuple[Path, Path]:
    home, tree = base / 'hermes', base / 'code'
    for (cat, name), (desc, body) in SKILLS.items():
        d = home / 'skills' / cat / name
        d.mkdir(parents=True)
        (d / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: "{desc}"\n---\n# {name}\n\n{body}\n')
    (home / 'skills' / '.usage.json').write_text(json.dumps({
        'rendering': {'use_count': 14, 'last_used_at': '2026-12-06T10:00:00Z'},
        'typography': {'use_count': 2, 'last_used_at': '2026-11-19T10:00:00Z'},
        'data-shaping': {'use_count': 9, 'last_used_at': '2026-12-04T10:00:00Z'},
        'provenance': {'use_count': 6, 'last_used_at': '2026-12-02T10:00:00Z'},
        'deploy': {'use_count': 3, 'last_used_at': '2026-11-28T10:00:00Z'},
        'backup': {'use_count': 1, 'last_used_at': '2026-11-14T10:00:00Z'},
        'retired-widget': {'use_count': 4, 'last_used_at': '2026-11-16T10:00:00Z'},
    }))
    (home / 'skills' / '.curator_ledger.jsonl').write_text(''.join(
        json.dumps({'ts': f'2026-11-{10 + i:02d}T00:00:00Z', 'action': 'created',
                    'skill': name, 'category': cat}) + '\n'
        for i, (cat, name) in enumerate(SKILLS)))
    (home / 'config.yaml').write_text('skills:\n  disabled: []\n')
    (home / 'memories').mkdir()
    (home / 'memories' / 'MEMORY.md').write_text(MEMORIES[0])
    (home / 'memories' / 'USER.md').write_text(MEMORIES[1])
    (home / 'cron').mkdir()
    (home / 'cron' / 'jobs.json').write_text(json.dumps(CRON))
    for name, readme in PROJECTS.items():
        d = tree / name
        d.mkdir(parents=True)
        if readme:
            (d / 'README.md').write_text(readme)
        (d / 'notes.txt').write_text(f'{name} notes\n')
    return home, tree


def _rewrite_paths(data: Path, home: Path, tree: Path) -> None:
    """Show the fixture's own temp paths as `~/.hermes/...` and `~/code/...` in the demo data."""
    payload = json.loads(data.read_text(encoding='utf-8'))
    text = json.dumps(payload, indent=1)
    text = text.replace(str(tree), '~/code').replace(str(home), '~/.hermes')
    data.write_text(json.dumps(json.loads(text)), encoding='utf-8')


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        home, tree = make_fixture(base)
        import extract
        import render
        # the extractor reads these module-level paths; env is irrelevant once they are set
        extract.H, extract.PROJECTS = home, tree
        extract.settings.HERMES_HOME, extract.settings.ESTATE_ROOT = home, tree
        data = OUT / 'parallax-data.json'
        extract.main(out=data)
        _rewrite_paths(data, home, tree)

        build_root = base / 'root'
        shutil.copytree(ROOT / 'web', build_root / 'web')
        shutil.copytree(ROOT / 'assets', build_root / 'assets')
        shutil.copy(data, build_root / 'parallax-data.json')
        page, size = render.build(build_root)
        shutil.copy(page, OUT / 'parallax.html')
        print(f'{OUT / "parallax.html"} {size} bytes')


if __name__ == '__main__':
    main()
