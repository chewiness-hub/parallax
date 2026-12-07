"""Where each node wants to sit.

Skills keep their category island — the category is real (a skill about receipts belongs
with the receipt skills). Everything else has no meaningful cluster of its own: memory
entries, project directories, services, cron jobs and profiles are *satellites* of the
skills they relate to. Anchoring them near those skills is what stops every purple node
piling into one blob on the left and every green one into another.

Satellites with no links at all are scattered on a deterministic golden-angle spiral so
they still read as part of the map rather than a ghetto.
"""
import math
from collections import defaultdict

SATELLITE_KINDS = {'memory', 'user', 'project', 'artifact', 'service', 'cron', 'profile', 'removed'}
TWO_PI = 2 * math.pi


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def compute(nodes: list[dict], edges: list[dict], islands: list[dict],
            width: int, height: int) -> dict[str, list[float]]:
    """Return {node_id: [x, y]} — one anchor per node."""
    isl = {i['cat']: i for i in islands}
    by_id = {n['id']: n for n in nodes}

    links = defaultdict(list)
    for e in edges:
        s, t = e['s'], e['t']
        if s in by_id and t in by_id:
            links[s].append(t)
            links[t].append(s)

    out: dict[str, list[float]] = {}
    satellites = []
    for n in nodes:
        if n.get('kind') in SATELLITE_KINDS:
            satellites.append(n)
            continue
        centre = isl.get(n.get('cat'))
        if centre:
            out[n['id']] = [centre['cx'], centre['cy']]

    # each satellite leans toward the islands its neighbours live in
    for idx, n in enumerate(sorted(satellites, key=lambda x: x['id'])):
        targets = [isl.get(by_id[o].get('cat')) for o in links.get(n['id'], []) if o in by_id]
        targets = [t for t in targets if t]
        if targets:
            cx = sum(t['cx'] for t in targets) / len(targets)
            cy = sum(t['cy'] for t in targets) / len(targets)
            # spread satellites around their centre of gravity instead of stacking on it
            a = idx * 2.399963
            r = 26 + 9 * math.sqrt(idx % 7)
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r * 0.85
        else:
            a = idx * 2.399963
            # genuinely unattached: park them on an outer belt so they read as a halo of
            # orphans rather than landing in the middle of somebody else's cluster
            r = min(width, height) * (0.40 + 0.07 * ((idx % 5) / 4))
            x = width / 2 + math.cos(a) * r * 1.35
            y = height / 2 + math.sin(a) * r
        out[n['id']] = [_clamp(round(x, 1), 40, width - 40), _clamp(round(y, 1), 150, height - 110)]
    return out
