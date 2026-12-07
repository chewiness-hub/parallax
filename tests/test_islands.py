import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import islands  # noqa: E402


def node(cat, uses=1):
    return {'id': f'skill:{cat}-{uses}', 'cat': cat, 'uses': uses}


NODES = (
    [node('productivity', 20) for _ in range(30)]
    + [node('software-development', 15) for _ in range(20)]
    + [node('memory', 0) for _ in range(11)]
    + [node('project', 0) for _ in range(16)]
    + [node('service', 0) for _ in range(9)]
)


def test_heaviest_islands_are_far_apart():
    isl = islands.compute(NODES, 960, 780)
    assert isl[0]['cat'] == 'productivity'
    a, b = isl[0], isl[1]
    ang = abs(math.atan2(a['cy'] - 390, a['cx'] - 480) - math.atan2(b['cy'] - 390, b['cx'] - 480))
    assert min(ang, 2 * math.pi - ang) > math.pi / 2


def test_positions_are_deterministic():
    assert islands.compute(NODES, 960, 780) == islands.compute(NODES, 960, 780)


def test_every_centre_is_inside_the_safe_rect():
    for isl in islands.compute(NODES, 960, 780):
        assert 64 <= isl['cx'] <= 960 - 56
        assert 136 <= isl['cy'] <= 780 - 64


def test_radius_grows_with_count_but_is_capped():
    isl = {i['cat']: i for i in islands.compute(NODES, 960, 780)}
    assert isl['productivity']['rad'] > isl['service']['rad']
    assert max(i['rad'] for i in isl.values()) <= 84


def test_weight_counts_uses_not_nodes():
    isl = {i['cat']: i for i in islands.compute(NODES, 960, 780)}
    assert isl['productivity']['weight'] > isl['memory']['weight']
