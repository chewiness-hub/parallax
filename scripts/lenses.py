"""Which bucket does a node belong in, and is that bucket a decision or a data gap?

`disabled` is something the owner chose. `dormant` is a tracked document nobody has used
recently — a candidate. `uncharted` means no usage record exists at all: a gap in the
telemetry, never evidence of disuse. Conflating those is how a working skill gets archived,
so they stay separate all the way to the UI.

`live` is the catch-all for tracked-and-recent, and for node kinds that carry no on/off
decision (memory facts, project directories, profiles).
"""
from datetime import date, datetime

DEFAULT_RULES = {'dormancy_days': 14}

DECISIONLESS = {'memory', 'user', 'project', 'artifact', 'profile'}


def _last_used(rec: dict) -> date | None:
    raw = (rec or {}).get('last_used_at') or ''
    if len(raw) < 10:
        return None
    try:
        return datetime.fromisoformat(raw[:19]).date() if 'T' in raw else date.fromisoformat(raw[:10])
    except ValueError:
        return None


def tag(node: dict, usage: dict, today: date, rules: dict | None = None) -> list[str]:
    """Return the lens tags for one node: a subset of live/disabled/dormant/uncharted/removed."""
    rules = rules or DEFAULT_RULES
    kind = node.get('kind')
    name = node.get('label') or node.get('id', '').split(':')[-1]

    if kind == 'removed':
        return ['removed']

    if kind == 'skill':
        if node.get('enabled') is False:
            return ['disabled']
        rec = usage.get(name)
        if not rec:
            return ['uncharted']
        last = _last_used(rec)
        idle = (today - last).days if last else None
        if idle is None or idle >= int(rules['dormancy_days']) or not (rec.get('use_count') or 0):
            return ['dormant']
        return ['live']

    if kind in ('service', 'cron'):
        return ['disabled'] if node.get('enabled') is False else ['live']

    return ['live']


def counts(nodes: list[dict]) -> dict[str, int]:
    """Count nodes per lens tag."""
    out: dict[str, int] = {}
    for n in nodes:
        for t in n.get('lens') or []:
            out[t] = out.get(t, 0) + 1
    return out
