import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import sources  # noqa: E402

SKILLS = ROOT / 'tests' / 'fixtures' / 'skills'


@pytest.fixture(scope='module')
def usage():
    return sources.load_usage(SKILLS)


@pytest.fixture(scope='module')
def skills(usage):
    return sources.load_skills(SKILLS, disabled={'beta'})


def test_usage_key_folds_category_prefix(usage):
    assert 'beta' in usage
    assert 'utility/beta' not in usage
    assert 'alpha' in usage


def test_folding_keeps_the_richer_record(usage):
    # fixture has both "alpha" (4 uses) and "alpha/alpha" (1 use)
    assert usage['alpha']['use_count'] == 4


def test_load_skills_keys_by_frontmatter_name(skills):
    assert set(skills) == {'alpha', 'beta'}
    assert skills['alpha']['cat'] == 'alpha'
    assert skills['beta']['cat'] == 'utility'
    assert skills['alpha']['desc'] == 'Fixture skill alpha.'


def test_enabled_reflects_the_disabled_set(skills):
    assert skills['alpha']['enabled'] is True
    assert skills['beta']['enabled'] is False


def test_ghosts_are_usage_without_a_file(usage, skills):
    assert sorted(sources.ghosts(skills, usage)) == ['retired-widget']


def test_ghost_carries_its_last_use(usage, skills):
    g = sources.ghosts(skills, usage)['retired-widget']
    assert g['uses'] == 3
    assert g['last_used'] == '2026-11-16'
