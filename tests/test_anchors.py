import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import anchors  # noqa: E402

ISLANDS = [
    {'cat': 'receipts', 'cx': 200, 'cy': 300, 'rad': 60, 'weight': 5, 'count': 5},
    {'cat': 'market', 'cx': 700, 'cy': 500, 'rad': 60, 'weight': 4, 'count': 4},
]

NODES = [
    {'id': 'skill:a', 'kind': 'skill', 'cat': 'receipts'},
    {'id': 'skill:b', 'kind': 'skill', 'cat': 'market'},
    {'id': 'mem:0', 'kind': 'memory', 'cat': 'memory'},
    {'id': 'proj:x', 'kind': 'project', 'cat': 'project'},
    {'id': 'svc:y', 'kind': 'service', 'cat': 'service'},
]

EDGES = [
    {'s': 'mem:0', 't': 'skill:a'},
    {'s': 'proj:x', 't': 'skill:b'},
]


def test_skills_sit_on_their_island():
    a = anchors.compute(NODES, EDGES, ISLANDS, 960, 780)
    assert a['skill:a'] == [200, 300]
    assert a['skill:b'] == [700, 500]


def test_satellite_leans_toward_what_it_links_to():
    a = anchors.compute(NODES, EDGES, ISLANDS, 960, 780)
    mx, my = a['mem:0']
    assert abs(mx - 200) < 80 and abs(my - 300) < 80        # near receipts
    assert abs(mx - 700) > 200                              # not near market


def test_unlinked_satellite_is_placed_inside_the_frame():
    a = anchors.compute(NODES, EDGES, ISLANDS, 960, 780)
    x, y = a['svc:y']
    assert 40 <= x <= 920 and 150 <= y <= 670


def test_every_node_gets_an_anchor_deterministically():
    first = anchors.compute(NODES, EDGES, ISLANDS, 960, 780)
    assert set(first) == {n['id'] for n in NODES}
    assert first == anchors.compute(NODES, EDGES, ISLANDS, 960, 780)


def test_two_satellites_on_the_same_island_do_not_share_a_point():
    nodes = NODES + [{'id': 'mem:1', 'kind': 'memory', 'cat': 'memory'}]
    edges = EDGES + [{'s': 'mem:1', 't': 'skill:a'}]
    a = anchors.compute(nodes, edges, ISLANDS, 960, 780)
    assert a['mem:0'] != a['mem:1']
