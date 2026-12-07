"""Invariants of an extracted snapshot — cheap guards against duplicate or dangling data.

Runs against the committed fixture by default, so the suite passes on a clone that has never
extracted anything. Point ``PARALLAX_DATA`` at a real snapshot to check that instead:

    PARALLAX_DATA=parallax-data.json .venv/bin/pytest -q
"""
import json
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
DATA = pathlib.Path(os.environ.get('PARALLAX_DATA') or HERE / 'fixtures' / 'parallax-data.json')


def load():
    return json.loads(DATA.read_text())


def test_labels_are_unique():
    d = load()
    seen = {}
    for n in d['nodes']:
        seen.setdefault(n['label'], []).append(n['kind'])
    dupes = {k: v for k, v in seen.items() if len(v) > 1}
    assert dupes == {}, f'duplicate node labels: {dupes}'


def test_every_edge_endpoint_exists():
    d = load()
    ids = {n['id'] for n in d['nodes']}
    for e in d['edges']:
        assert e['s'] in ids and e['t'] in ids, e


def test_anchors_are_normalised():
    d = load()
    for n in d['nodes']:
        x, y = n['anchor']
        assert 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0, n['id']


def test_measured_edges_carry_a_receipt():
    d = load()
    for e in d['edges']:
        if e['evidence'] == 'measured':
            assert e['provenance'] and e['provenance'][0].get('snippet'), e


def test_dated_nodes_have_a_first_seen():
    d = load()
    for n in d['nodes']:
        if n.get('date_known'):
            assert n.get('first_seen'), n['id']
