"""The built page: self-contained, and driven by the data it is handed."""
import json
import pathlib
import shutil
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import render  # noqa: E402


@pytest.fixture(scope='module')
def built(tmp_path_factory):
    """Build in a scratch tree from the committed fixture data, never from a live install."""
    return render.build(tree_from(tmp_path_factory.mktemp('build')))


def tree_from(base: pathlib.Path) -> pathlib.Path:
    """A buildable tree: this repo's web/ and assets/, plus the fixture snapshot."""
    shutil.copytree(ROOT / 'web', base / 'web')
    if (ROOT / 'assets').is_dir():
        shutil.copytree(ROOT / 'assets', base / 'assets')
    shutil.copy(ROOT / 'tests' / 'fixtures' / 'parallax-data.json', base / 'parallax-data.json')
    return base


def test_data_cannot_close_the_script_tag(tmp_path):
    """Skill text is written by other people; `</script>` in it must not become markup."""
    tree = tree_from(tmp_path)
    data = json.loads((tree / 'parallax-data.json').read_text(encoding='utf-8'))
    data['nodes'][0]['desc'] = '</script><img src=x onerror=alert(1)>'
    (tree / 'parallax-data.json').write_text(json.dumps(data))
    html = render.build(tree)[0].read_text(encoding='utf-8')
    assert html.count('</script>') == 1
    assert '<img src=x' not in html


def test_output_is_self_contained(built):
    out, size = built
    html = out.read_text(encoding='utf-8')
    # the page must load nothing: no external scripts, styles, images or links
    assert '<script src' not in html
    assert 'rel="stylesheet"' not in html
    assert ' src=' not in html and ' href=' not in html
    assert 'fetch(' not in html and 'XMLHttpRequest' not in html
    assert size > 40000


def test_header_and_subtitle_present(built):
    html = built[0].read_text(encoding='utf-8')
    # the brand line above the subtitle is per-instance; the subtitle is the shared style
    assert 'id="title"' in html
    assert 'cortex map · skills · memory · projects · services' in html
    assert '"nodes":[' in html


def test_the_built_page_carries_the_data_it_was_given(built):
    html = built[0].read_text(encoding='utf-8')
    # the fixture's nodes and its one edge of each kind, not the live estate's
    for needle in ('"id":"skill:rendering"', '"id":"skill:data-shaping"', '"id":"proj:alpha"',
                   '"k":"similar"', '"k":"mentions"', '"evidence":"inferred"',
                   'alpha is parked until the next release'):
        assert needle in html, needle


def test_placeholders_are_gone(built):
    html = built[0].read_text(encoding='utf-8')
    assert '{{CSS}}' not in html and '{{JS}}' not in html and '__DATA__' not in html
    # the payload must land as live JS, not inside a comment or a string
    assert 'const DATA = {"nodes":' in html
