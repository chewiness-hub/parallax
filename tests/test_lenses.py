import pathlib
import sys
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import lenses  # noqa: E402

TODAY = date(2026, 11, 21)
RULES = {'dormancy_days': 14}


def skill(**kw):
    return {'id': 'skill:pdf', 'kind': 'skill', 'enabled': True, **kw}


def test_untracked_skill_is_uncharted_not_dormant():
    assert lenses.tag(skill(), {}, TODAY, RULES) == ['uncharted']


def test_tracked_enabled_but_idle_is_dormant():
    u = {'pdf': {'use_count': 3, 'last_used_at': '2026-11-01T00:00:00+00:00'}}
    assert lenses.tag(skill(), u, TODAY, RULES) == ['dormant']


def test_recently_used_is_live():
    u = {'pdf': {'use_count': 3, 'last_used_at': '2026-11-15T00:00:00+00:00'}}
    assert lenses.tag(skill(), u, TODAY, RULES) == ['live']


def test_dormancy_boundary_is_fourteen_days():
    u = {'pdf': {'use_count': 1, 'last_used_at': '2026-11-07T00:00:00+00:00'}}
    assert lenses.tag(skill(), u, TODAY, RULES) == ['dormant']


def test_disabled_comes_only_from_config():
    assert lenses.tag(skill(enabled=False), {'pdf': {'use_count': 0}}, TODAY, RULES) == ['disabled']


def test_oneshot_service_is_not_disabled():
    n = {'id': 'svc:app-alert.service', 'kind': 'service', 'enabled': True, 'timer_active': True}
    assert 'disabled' not in lenses.tag(n, {}, TODAY, RULES)


def test_stopped_service_without_timer_is_disabled():
    n = {'id': 'svc:old.service', 'kind': 'service', 'enabled': False, 'timer_active': False}
    assert lenses.tag(n, {}, TODAY, RULES) == ['disabled']


def test_ghost_is_removed_only():
    n = {'id': 'removed:retired-widget', 'kind': 'removed', 'enabled': False}
    assert lenses.tag(n, {}, TODAY, RULES) == ['removed']


def test_counts_are_per_lens():
    nodes = [dict(skill(), lens=['live']), dict(skill(), lens=['dormant']), dict(skill(), lens=['dormant'])]
    assert lenses.counts(nodes) == {'live': 1, 'dormant': 2}
