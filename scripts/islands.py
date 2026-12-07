"""Island geometry, computed once in Python so the layout is deterministic and testable.

Categories become islands on two rings inside a safe rectangle. Islands are ordered by
weight (total recorded uses, not node count) and the heaviest are placed opposite each
other, because the v1 spike's one real layout flaw was the two biggest clusters landing
adjacent in the middle of the canvas.
"""
import math

SAFE = {'x0': 64, 'y0': 136, 'x1_pad': 56, 'y1_pad': 64}
MAX_RAD = 84


def _runs(n: int) -> list[int]:
    """Interleave 0..n-1 so consecutive entries land half a ring apart: 0, n/2, 1, n/2+1…"""
    order, lo, hi = [], 0, (n + 1) // 2
    while len(order) < n:
        order.append(lo)
        if hi < n:
            order.append(hi)
        lo, hi = lo + 1, hi + 1
    return order[:n]


def compute(nodes: list[dict], width: int, height: int) -> list[dict]:
    """Return [{cat, cx, cy, rad, weight, count}] ordered by weight descending."""
    cats: dict[str, list[dict]] = {}
    for n in nodes:
        cats.setdefault(n.get('cat') or 'root', []).append(n)

    def weight(group: list[dict]) -> int:
        return sum(int(n.get('uses') or 0) for n in group) + len(group)

    ranked = sorted(cats.items(), key=lambda kv: (-weight(kv[1]), kv[0]))

    cx = (SAFE['x0'] + width - SAFE['x1_pad']) / 2
    cy = (SAFE['y0'] + height - SAFE['y1_pad']) / 2
    rx = (width - SAFE['x1_pad'] - SAFE['x0']) / 2 - 40
    ry = (height - SAFE['y1_pad'] - SAFE['y0']) / 2 - 40

    n = len(ranked)
    slots = _runs(n)
    out = []
    for rank, ((cat, group), slot) in enumerate(zip(ranked, slots)):
        angle = slot / n * 2 * math.pi - math.pi / 2
        # the heavier half lives on the outer ring: the two biggest clusters must not
        # sit in the middle of the canvas (v1's one real layout flaw)
        base = 0.88 if rank < (n + 1) // 2 else 0.45
        # vary the radius deterministically per category, otherwise every island of the
        # same half sits on the same circle and the map reads as concentric arcs
        h = sum(ord(c) for c in cat) % 17
        ring = base * (0.86 + 0.013 * h)
        out.append({
            'cat': cat,
            'cx': round(cx + math.cos(angle) * rx * ring, 1),
            'cy': round(cy + math.sin(angle) * ry * ring, 1),
            'rad': min(MAX_RAD, 22 + 11 * math.sqrt(len(group))),
            'weight': weight(group),
            'count': len(group),
        })
    return out
