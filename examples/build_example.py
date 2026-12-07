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
    ('writing', 'notes-summary'): (
        'Turn meeting notes into the decisions and the questions nobody answered.',
        'Writes each summary into `~/code/notes`.'),
    ('writing', 'email-drafts'): (
        'Draft a reply in the house voice, short and specific.',
        'Never sends anything. A human reads the draft first.'),
    ('code', 'code-review'): (
        'Review a diff for bugs and missing tests before it lands.',
        'Reads the checkout at `~/code/website` and writes findings beside it.'),
    ('code', 'test-runner'): (
        'Find the project test recipe and run it.',
        'Same root as code-review, and it stops at the first failure.'),
    ('ops', 'backup-check'): (
        'Restore last night backup somewhere temporary and check the file count.',
        'Skips the clone in `~/code/archive`, which is rebuilt from git anyway.'),
    ('ops', 'deploy-site'): (
        'Ship a static site behind a tunnel you already trust.',
        'Serves the build in `~/code/website/dist` from loopback.'),
    ('media', 'photo-tidy'): (
        'Sort photos into year and month folders, drop the duplicates.',
        'Moves nothing until asked, and keeps originals in place.'),
    ('research', 'web-research'): (
        'Prefer primary sources, keep the citation, date every claim.',
        'Writes findings under `~/code/notes/research`.'),
}

PROJECTS = {
    'website': 'The public site. Sources in `src/`, build output in `dist/`, and the deploy\n'
               'steps follow `.hermes/skills/ops/deploy-site/SKILL.md`.\n',
    'notes': 'Research output and meeting summaries land here. See `~/code/website` for the\n'
             'site that publishes some of it.\n',
    'invoices': 'Bookkeeping, one folder per year.\n',
    'archive': '',
}

MEMORIES = ['notes is where research output lands. Do not delete it in a cleanup.\n'
            '§\nThe website deploy is behind a tunnel, not a public URL.\n',
            'Prefers plain prose over bullet lists in written documents.\n']

CRON = {'jobs': [{
    'id': 'demo-backup', 'name': 'nightly backup check', 'enabled': True,
    'schedule_display': '0 3 * * *', 'created_at': '2026-11-21T09:00:00Z',
    'last_run_at': '2026-12-06T03:00:00Z', 'last_status': 'ok',
    'prompt': 'Check that last night backup of ~/code/notes restored.', 'script': 'check_backup.py',
}]}


def make_fixture(base: Path) -> tuple[Path, Path]:
    home, tree = base / 'hermes', base / 'code'
    for (cat, name), (desc, body) in SKILLS.items():
        d = home / 'skills' / cat / name
        d.mkdir(parents=True)
        (d / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: "{desc}"\n---\n# {name}\n\n{body}\n')
    (home / 'scripts').mkdir()
    (home / 'scripts' / 'check_backup.py').write_text(
        '"""Restore the nightly backup of ~/code/notes and count files."""\n')
    (home / 'skills' / '.usage.json').write_text(json.dumps({
        'notes-summary': {'use_count': 21, 'last_used_at': '2026-12-06T10:00:00Z'},
        'email-drafts': {'use_count': 8, 'last_used_at': '2026-12-05T10:00:00Z'},
        'code-review': {'use_count': 17, 'last_used_at': '2026-12-06T08:00:00Z'},
        'test-runner': {'use_count': 12, 'last_used_at': '2026-12-04T10:00:00Z'},
        'backup-check': {'use_count': 5, 'last_used_at': '2026-12-02T10:00:00Z'},
        'deploy-site': {'use_count': 3, 'last_used_at': '2026-11-28T10:00:00Z'},
        'photo-tidy': {'use_count': 2, 'last_used_at': '2026-11-21T10:00:00Z'},
        'web-research': {'use_count': 9, 'last_used_at': '2026-12-03T10:00:00Z'},
        'old-newsletter': {'use_count': 4, 'last_used_at': '2026-11-16T10:00:00Z'},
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
