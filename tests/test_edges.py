import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import edges  # noqa: E402

# path evidence is matched against a configured estate root; this suite uses its own
edges.configure_root('/srv/estate')

LIMITS = {'max_per_skill': 3}

NODES = [
    {'id': 'skill:artpipe', 'label': 'artpipe', 'kind': 'skill'},
    {'id': 'skill:github', 'label': 'github', 'kind': 'skill'},
    {'id': 'skill:receipts-ledger', 'label': 'receipts-ledger', 'kind': 'skill'},
    {'id': 'proj:receipts', 'label': 'receipts', 'kind': 'project'},
    {'id': 'svc:hud.service', 'label': 'hud', 'kind': 'service'},
]

BODY = '---\nname: x\nhomepage: https://github.com/foo\n---\n# x\n\n## Use\nWrite rows into /srv/estate/receipts/ inbox.\n'


def test_url_host_alone_is_not_an_edge():
    e = edges.measured(NODES, {'artpipe': 'homepage https://github.com/foo'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:artpipe', 'skill:github'}]


def test_frontmatter_is_not_scanned():
    e = edges.measured(NODES, {'artpipe': BODY}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:artpipe', 'skill:github'}]


def test_body_path_match_carries_a_snippet():
    e = edges.measured(NODES, {'receipts-ledger': BODY}, LIMITS)
    hit = [x for x in e if {x['s'], x['t']} == {'skill:receipts-ledger', 'proj:receipts'}][0]
    assert hit['evidence'] == 'measured'
    assert 'receipts' in hit['provenance'][0]['snippet']
    assert hit['provenance'][0]['kind'] == 'dir'
    assert len(hit['provenance'][0]['snippet']) <= 120


def test_edges_per_skill_are_capped():
    chatty = {'x': BODY + 'Also /srv/estate/receipts and hud and github and artpipe.'}
    nodes = NODES + [{'id': 'skill:x', 'label': 'x', 'kind': 'skill'}]
    e = edges.measured(nodes, chatty, LIMITS)
    assert 1 <= len([x for x in e if x['s'] == 'skill:x']) <= 3


def test_similarity_edges_are_marked_inferred():
    text = {'a': 'render a force directed graph layout on a canvas',
            'b': 'the force directed graph layout for a canvas render',
            'c': 'send an email to the inbox with attachments'}
    nodes = NODES + [{'id': f'skill:{k}', 'label': k, 'kind': 'skill'} for k in text]
    e = edges.similar(nodes, text, threshold=0.3)
    assert e and all(x['evidence'] == 'inferred' and x['provenance'] == [] for x in e)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:a', 'skill:c'}]


def test_domain_or_filename_suffix_is_not_an_edge():
    e = edges.measured(NODES, {'artpipe': 'see opencode.ai and `github.md` for the pattern'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:artpipe', 'skill:github'}]


def test_markdown_link_target_is_not_an_edge():
    e = edges.measured(NODES, {'artpipe': 'read [the guide](github) for detail'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:artpipe', 'skill:github'}]


def test_unit_links_a_service_to_the_directory_it_serves():
    units = {'market-refresh.service': {
        'exec': '/bin/sh /srv/estate/dashboard/refresh.sh', 'workdir': ''}}
    nodes = NODES + [{'id': 'svc:market-refresh.service', 'label': 'market-refresh', 'kind': 'service'},
                     {'id': 'proj:dashboard', 'label': 'dashboard', 'kind': 'project',
                      'path': '/srv/estate/dashboard'}]
    e = edges.unit_links(nodes, units)
    hit = [x for x in e if {x['s'], x['t']} == {'svc:market-refresh.service', 'proj:dashboard'}]
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'dashboard/refresh.sh' in hit[0]['provenance'][0]['snippet']


def test_unit_links_ignore_unrelated_units():
    units = {'hud.service': {'exec': '/usr/bin/python3 server.py', 'workdir': '/srv/estate/app'}}
    nodes = NODES + [{'id': 'svc:hud.service', 'label': 'hud', 'kind': 'service'},
                     {'id': 'proj:dashboard', 'label': 'dashboard', 'kind': 'project',
                      'path': '/srv/estate/dashboard'}]
    assert not [x for x in edges.unit_links(nodes, units) if 'dashboard' in x['t']]


def test_profile_links_only_diverged_copies_and_referenced_projects():
    nodes = NODES + [{'id': 'profile:market', 'label': 'market', 'kind': 'profile'},
                     {'id': 'proj:dashboard', 'label': 'dashboard', 'kind': 'project',
                      'path': '/srv/estate/dashboard'}]
    prof = {'market': {'text': 'deploy at /srv/estate/dashboard and restart',
                            'diverged': ['artpipe', 'not-a-node']}}
    e = edges.profile_links(nodes, prof)
    kinds = {(x['k'], x['t']) for x in e}
    assert ('works-on', 'proj:dashboard') in kinds
    assert ('fork', 'skill:artpipe') in kinds
    assert not [x for x in e if x['t'] == 'skill:not-a-node']


def test_memory_mention_links_a_project_with_a_receipt():
    nodes = NODES + [{'id': 'mem:0', 'label': 'Parked', 'kind': 'memory'},
                     {'id': 'proj:mic-gate', 'label': 'mic-gate', 'kind': 'project',
                      'path': '/srv/estate/mic-gate'}]
    e = edges.mentions(nodes, {'mem:0': 'mic-gate is parked, do not resume'})
    hit = [x for x in e if x['s'] == 'mem:0']
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'mic-gate' in hit[0]['provenance'][0]['snippet']


def test_mention_matches_a_scripted_label_spelled_with_spaces():
    """nightly-report is written "Sweet Dreams weekly"; a literal token match never fires."""
    nodes = NODES + [{'id': 'mem:0', 'label': 'Reminders', 'kind': 'memory'},
                     {'id': 'proj:nightly-report', 'label': 'nightly-report', 'kind': 'project',
                      'path': '/srv/estate/nightly-report'}]
    e = edges.mentions(nodes, {'mem:0': 'the Nightly Report weekly review runs Monday'})
    assert [x for x in e if {x['s'], x['t']} == {'mem:0', 'proj:nightly-report'}]


def test_mention_alias_needs_a_unique_long_first_segment():
    nodes = NODES + [{'id': 'user:0', 'label': 'Meridian', 'kind': 'user'},
                     {'id': 'proj:meridian-web', 'label': 'meridian-web', 'kind': 'project',
                      'path': '/srv/estate/meridian-web'},
                     {'id': 'proj:handoff-pack', 'label': 'handoff-pack',
                      'kind': 'project', 'path': '/srv/estate/handoff-pack'}]
    e = edges.mentions(nodes, {'user:0': 'Meridian (sample project): driven by income'})
    assert [x for x in e if x['t'] == 'proj:meridian-web']
    # "session" is only seven characters, so it must never act as an alias magnet
    e2 = edges.mentions(nodes, {'user:0': 'a session on the package manager'})
    assert not [x for x in e2 if x['t'] == 'proj:handoff-pack']


def test_name_link_joins_a_directory_to_the_skill_it_is_named_after():
    nodes = NODES + [
        {'id': 'proj:handoff-pack', 'label': 'handoff-pack', 'kind': 'project',
         'path': '/srv/estate/handoff-pack'},
        {'id': 'skill:handoff-pack', 'label': 'handoff-pack', 'kind': 'skill'},
        {'id': 'proj:model-3d', 'label': 'model-3d', 'kind': 'project',
         'path': '/srv/estate/model-3d'},
        {'id': 'skill:model-3d-reconstruction', 'label': 'model-3d-reconstruction',
         'kind': 'skill'}]
    e = edges.name_links(nodes)
    pairs = {frozenset((x['s'], x['t'])) for x in e}
    assert frozenset(('proj:handoff-pack', 'skill:handoff-pack')) in pairs
    assert frozenset(('proj:model-3d', 'skill:model-3d-reconstruction')) in pairs
    assert all(x['provenance'][0]['snippet'] for x in e)


def test_doc_paths_links_a_project_to_the_sibling_directory_it_addresses():
    nodes = NODES + [{'id': 'proj:dashboard', 'label': 'dashboard', 'kind': 'project',
                      'path': '/srv/estate/dashboard'}]
    docs = {'proj:receipts': ['the refresh lives in /srv/estate/dashboard/refresh.sh']}
    e = edges.doc_paths(nodes, docs)
    hit = [x for x in e if {x['s'], x['t']} == {'proj:receipts', 'proj:dashboard'}]
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'dashboard/refresh.sh' in hit[0]['provenance'][0]['snippet']


def test_doc_paths_links_a_project_to_the_skill_it_cites_by_path():
    docs = {'proj:receipts': ['see ~/.hermes/skills/productivity/receipts-ledger/SKILL.md']}
    e = edges.doc_paths(NODES, docs)
    hit = [x for x in e if {x['s'], x['t']} == {'proj:receipts', 'skill:receipts-ledger'}]
    assert hit and hit[0]['k'] == 'uses'


def test_doc_paths_ignores_prose_without_an_address():
    e = edges.doc_paths(NODES, {'proj:receipts': ['the market deck is a dashboard']})
    assert not [x for x in e if x['t'] == 'proj:dashboard']


def test_doc_paths_matches_windows_separators():
    """Docs written on Windows use backslashes; the pattern is built from posix forms."""
    nodes = NODES + [{'id': 'proj:dashboard', 'label': 'dashboard', 'kind': 'project',
                      'path': '/srv/estate/dashboard'}]
    docs = {'proj:receipts': ['the refresh lives in \\srv\\estate\\dashboard\\refresh.sh']}
    e = edges.doc_paths(nodes, docs)
    hit = [x for x in e if {x['s'], x['t']} == {'proj:receipts', 'proj:dashboard'}]
    assert hit and hit[0]['evidence'] == 'measured'


def test_inventory_links_needs_three_skills_in_the_file():
    nodes = NODES + [{'id': f'skill:{n}', 'label': n, 'kind': 'skill'}
                     for n in ('architecture-diagram', 'blocked-page-recovery')]
    art = [{'id': 'art:ranking.md', 'label': 'ranking.md', 'kind': 'artifact',
            'path': '/srv/estate/ranking.md'}]
    listed = {'art:ranking.md': ['architecture-diagram 4 uses | receipts-ledger 2 | blocked-page-recovery 1']}
    assert len(edges.inventory_links(nodes + art, listed)) == 3
    passing = {'art:ranking.md': ['architecture-diagram is mentioned once']}
    assert edges.inventory_links(nodes + art, passing) == []
