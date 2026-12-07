import pathlib
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent


def day(y, m, d):
    return datetime(y, m, d, tzinfo=timezone.utc).timestamp()
sys.path.insert(0, str(ROOT / 'scripts'))

import history  # noqa: E402


def ev(ts, action, skill):
    return {'ts': ts, 'action': action, 'skill': skill}


def test_create_event_sets_first_seen():
    h = history.build([ev('2026-11-05T03:14:00+00:00', 'create', 'voice-wake-word-pipelines')], [], {})
    assert h['voice-wake-word-pipelines']['first_seen'] == '2026-11-05'
    assert h['voice-wake-word-pipelines']['date_known'] is True


def test_mtime_alone_is_not_a_birth_date():
    """An edit says when a skill was last touched, so it may suggest a sighting, not a date."""
    h = history.build([], [], {'pdf': day(2026, 11, 9)})
    assert h['pdf']['date_known'] is False
    assert h['pdf']['first_seen'] == '2026-11-09'
    assert h['pdf']['events'] == []


def test_unknown_date_when_no_source_says_anything():
    h = history.build([], [], {})
    assert h == {}


def test_events_are_unique_per_day():
    h = history.build([ev('2026-11-06T01:00:00+00:00', 'patch', 'x'),
                       ev('2026-11-06T05:00:00+00:00', 'patch', 'x')], [], {})
    assert h['x']['events'] == ['2026-11-06']


def test_tool_events_count_as_activity_and_can_beat_mtime():
    h = history.build([], [(day(2026, 11, 4), 'pdf')], {'pdf': day(2026, 11, 9)})
    assert h['pdf']['first_seen'] == '2026-11-04'
    assert h['pdf']['events'] == ['2026-11-04']


def test_first_seen_comes_from_a_record_and_mtime_does_not_backdate_it():
    """A record says when the skill appeared; an earlier mtime is only when it was last edited."""
    h = history.build([ev('2026-11-10T00:00:00+00:00', 'create', 'pdf')], [], {'pdf': day(2026, 11, 9)})
    assert h['pdf']['first_seen'] == '2026-11-10'
    assert h['pdf']['date_known'] is True


def test_write_file_events_prove_existence_too():
    h = history.build([ev('2026-11-07T00:00:00+00:00', 'write_file', 'y')], [], {'y': day(2026, 11, 9)})
    assert h['y']['first_seen'] == '2026-11-07'
    assert h['y']['events'] == ['2026-11-07']
