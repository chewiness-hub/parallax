"""Reconstruct what changed when, from the three records that exist.

Sources: the curator ledger (create/patch/write_file events), tool calls recorded in
state.db, and file mtimes. Usage is deliberately absent — `.usage.json` holds a counter
and one timestamp, not a history, so nothing here invents a usage curve.

A skill's date is only "known" when at least one source mentions it; otherwise the node
carries date_known False and must be drawn on every date.
"""
from collections import defaultdict
from datetime import datetime, timezone

def _day(ts) -> str:
    if isinstance(ts, str):
        return ts[:10]
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime('%Y-%m-%d')


def build(ledger: list[dict], tool_events: list[tuple[float, str]],
          mtimes: dict[str, float]) -> dict[str, dict]:
    """Return {skill_name: {first_seen, date_known, events}}."""
    first: dict[str, str] = {}
    days: dict[str, set] = defaultdict(set)

    for row in ledger:
        skill = row.get('skill')
        if not skill or not row.get('ts'):
            continue
        day = _day(row['ts'])
        days[skill].add(day)
        # any event is evidence the skill existed by that day
        first[skill] = min(first.get(skill, day), day)

    for ts, skill in tool_events:
        if not skill or not ts:
            continue
        day = _day(ts)
        days[skill].add(day)
        first[skill] = min(first.get(skill, day), day)

    for skill, mtime in mtimes.items():
        day = _day(mtime)
        first[skill] = min(first.get(skill, day), day)

    return {
        skill: {
            'first_seen': first[skill],
            'date_known': skill in first,
            'events': sorted(days.get(skill, ())),
        }
        for skill in set(first) | set(days)
    }
