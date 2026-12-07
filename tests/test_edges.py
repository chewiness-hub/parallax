import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import edges  # noqa: E402

# path evidence is matched against a configured estate root; this suite uses its own
edges.configure_root('/srv/estate')

LIMITS = {'max_per_skill': 3}

NODES = [
    {'id': 'skill:songsee', 'label': 'songsee', 'kind': 'skill'},
    {'id': 'skill:github', 'label': 'github', 'kind': 'skill'},
    {'id': 'skill:hsa-receipt-ledger', 'label': 'hsa-receipt-ledger', 'kind': 'skill'},
    {'id': 'proj:hsa-receipts', 'label': 'hsa-receipts', 'kind': 'project'},
    {'id': 'svc:hud.service', 'label': 'hud', 'kind': 'service'},
]

BODY = '---\nname: x\nhomepage: https://github.com/foo\n---\n# x\n\n## Use\nWrite rows into /srv/estate/hsa-receipts/ inbox.\n'


def test_url_host_alone_is_not_an_edge():
    e = edges.measured(NODES, {'songsee': 'homepage https://github.com/foo'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:songsee', 'skill:github'}]


def test_frontmatter_is_not_scanned():
    e = edges.measured(NODES, {'songsee': BODY}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:songsee', 'skill:github'}]


def test_body_path_match_carries_a_snippet():
    e = edges.measured(NODES, {'hsa-receipt-ledger': BODY}, LIMITS)
    hit = [x for x in e if {x['s'], x['t']} == {'skill:hsa-receipt-ledger', 'proj:hsa-receipts'}][0]
    assert hit['evidence'] == 'measured'
    assert 'hsa-receipts' in hit['provenance'][0]['snippet']
    assert hit['provenance'][0]['kind'] == 'dir'
    assert len(hit['provenance'][0]['snippet']) <= 120


def test_edges_per_skill_are_capped():
    chatty = {'x': BODY + 'Also /srv/estate/hsa-receipts and hud and github and songsee.'}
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
    e = edges.measured(NODES, {'songsee': 'see opencode.ai and `github.md` for the pattern'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:songsee', 'skill:github'}]


def test_markdown_link_target_is_not_an_edge():
    e = edges.measured(NODES, {'songsee': 'read [the guide](github) for detail'}, LIMITS)
    assert not [x for x in e if {x['s'], x['t']} == {'skill:songsee', 'skill:github'}]


def test_unit_links_a_service_to_the_directory_it_serves():
    units = {'market-refresh.service': {
        'exec': '/bin/sh /srv/estate/market-deck/refresh.sh', 'workdir': ''}}
    nodes = NODES + [{'id': 'svc:market-refresh.service', 'label': 'market-refresh', 'kind': 'service'},
                     {'id': 'proj:market-deck', 'label': 'market-deck', 'kind': 'project',
                      'path': '/srv/estate/market-deck'}]
    e = edges.unit_links(nodes, units)
    hit = [x for x in e if {x['s'], x['t']} == {'svc:market-refresh.service', 'proj:market-deck'}]
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'market-deck/refresh.sh' in hit[0]['provenance'][0]['snippet']


def test_unit_links_ignore_unrelated_units():
    units = {'hud.service': {'exec': '/usr/bin/python3 server.py', 'workdir': '/srv/estate/app'}}
    nodes = NODES + [{'id': 'svc:hud.service', 'label': 'hud', 'kind': 'service'},
                     {'id': 'proj:market-deck', 'label': 'market-deck', 'kind': 'project',
                      'path': '/srv/estate/market-deck'}]
    assert not [x for x in edges.unit_links(nodes, units) if 'market-deck' in x['t']]


def test_profile_links_only_diverged_copies_and_referenced_projects():
    nodes = NODES + [{'id': 'profile:market', 'label': 'market', 'kind': 'profile'},
                     {'id': 'proj:market-deck', 'label': 'market-deck', 'kind': 'project',
                      'path': '/srv/estate/market-deck'}]
    prof = {'market': {'text': 'deploy at /srv/estate/market-deck and restart',
                            'diverged': ['songsee', 'not-a-node']}}
    e = edges.profile_links(nodes, prof)
    kinds = {(x['k'], x['t']) for x in e}
    assert ('works-on', 'proj:market-deck') in kinds
    assert ('fork', 'skill:songsee') in kinds
    assert not [x for x in e if x['t'] == 'skill:not-a-node']


def test_memory_mention_links_a_project_with_a_receipt():
    nodes = NODES + [{'id': 'mem:0', 'label': 'Parked', 'kind': 'memory'},
                     {'id': 'proj:voice-gate', 'label': 'voice-gate', 'kind': 'project',
                      'path': '/srv/estate/voice-gate'}]
    e = edges.mentions(nodes, {'mem:0': 'voice-gate is parked, do not resume'})
    hit = [x for x in e if x['s'] == 'mem:0']
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'voice-gate' in hit[0]['provenance'][0]['snippet']


def test_mention_matches_a_scripted_label_spelled_with_spaces():
    """sweet-dreams is written "Sweet Dreams weekly"; a literal token match never fires."""
    nodes = NODES + [{'id': 'mem:0', 'label': 'Reminders', 'kind': 'memory'},
                     {'id': 'proj:sweet-dreams', 'label': 'sweet-dreams', 'kind': 'project',
                      'path': '/srv/estate/sweet-dreams'}]
    e = edges.mentions(nodes, {'mem:0': 'the Sweet Dreams weekly review runs Monday'})
    assert [x for x in e if {x['s'], x['t']} == {'mem:0', 'proj:sweet-dreams'}]


def test_mention_alias_needs_a_unique_long_first_segment():
    nodes = NODES + [{'id': 'user:0', 'label': 'Graphitale', 'kind': 'user'},
                     {'id': 'proj:Graphitale-SaaS', 'label': 'Graphitale-SaaS', 'kind': 'project',
                      'path': '/srv/estate/Graphitale-SaaS'},
                     {'id': 'proj:session-handoff-package', 'label': 'session-handoff-package',
                      'kind': 'project', 'path': '/srv/estate/session-handoff-package'}]
    e = edges.mentions(nodes, {'user:0': 'Graphitale (pet-comic POC): driven by income'})
    assert [x for x in e if x['t'] == 'proj:Graphitale-SaaS']
    # "session" is only seven characters, so it must never act as an alias magnet
    e2 = edges.mentions(nodes, {'user:0': 'a session on the package manager'})
    assert not [x for x in e2 if x['t'] == 'proj:session-handoff-package']


def test_name_link_joins_a_directory_to_the_skill_it_is_named_after():
    nodes = NODES + [
        {'id': 'proj:session-handoff-package', 'label': 'session-handoff-package', 'kind': 'project',
         'path': '/srv/estate/session-handoff-package'},
        {'id': 'skill:session-handoff-package', 'label': 'session-handoff-package', 'kind': 'skill'},
        {'id': 'proj:property-3d', 'label': 'property-3d', 'kind': 'project',
         'path': '/srv/estate/property-3d'},
        {'id': 'skill:property-3d-reconstruction', 'label': 'property-3d-reconstruction',
         'kind': 'skill'}]
    e = edges.name_links(nodes)
    pairs = {frozenset((x['s'], x['t'])) for x in e}
    assert frozenset(('proj:session-handoff-package', 'skill:session-handoff-package')) in pairs
    assert frozenset(('proj:property-3d', 'skill:property-3d-reconstruction')) in pairs
    assert all(x['provenance'][0]['snippet'] for x in e)


def test_doc_paths_links_a_project_to_the_sibling_directory_it_addresses():
    nodes = NODES + [{'id': 'proj:market-deck', 'label': 'market-deck', 'kind': 'project',
                      'path': '/srv/estate/market-deck'}]
    docs = {'proj:hsa-receipts': ['the refresh lives in /srv/estate/market-deck/refresh.sh']}
    e = edges.doc_paths(nodes, docs)
    hit = [x for x in e if {x['s'], x['t']} == {'proj:hsa-receipts', 'proj:market-deck'}]
    assert hit and hit[0]['evidence'] == 'measured'
    assert 'market-deck/refresh.sh' in hit[0]['provenance'][0]['snippet']


def test_doc_paths_links_a_project_to_the_skill_it_cites_by_path():
    docs = {'proj:hsa-receipts': ['see ~/.hermes/skills/productivity/hsa-receipt-ledger/SKILL.md']}
    e = edges.doc_paths(NODES, docs)
    hit = [x for x in e if {x['s'], x['t']} == {'proj:hsa-receipts', 'skill:hsa-receipt-ledger'}]
    assert hit and hit[0]['k'] == 'uses'


def test_doc_paths_ignores_prose_without_an_address():
    e = edges.doc_paths(NODES, {'proj:hsa-receipts': ['the market deck is a dashboard']})
    assert not [x for x in e if x['t'] == 'proj:market-deck']


def test_inventory_links_needs_three_skills_in_the_file():
    nodes = NODES + [{'id': f'skill:{n}', 'label': n, 'kind': 'skill'}
                     for n in ('architecture-diagram', 'blocked-page-recovery')]
    art = [{'id': 'art:ranking.md', 'label': 'ranking.md', 'kind': 'artifact',
            'path': '/srv/estate/ranking.md'}]
    listed = {'art:ranking.md': ['architecture-diagram 4 uses | hsa-receipt-ledger 2 | blocked-page-recovery 1']}
    assert len(edges.inventory_links(nodes + art, listed)) == 3
    passing = {'art:ranking.md': ['architecture-diagram is mentioned once']}
    assert edges.inventory_links(nodes + art, passing) == []
