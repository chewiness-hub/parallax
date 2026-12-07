"""The server routes exactly two files, whatever the request looks like."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import serve  # noqa: E402


def test_aliases_map_to_the_page():
    for path in ('/', '/index.html', '/parallax', '/parallax?refresh=1'):
        assert serve.route(path) == '/parallax.html', path


def test_the_data_file_is_servable():
    assert serve.route('/parallax-data.json') == '/parallax-data.json'


def test_repo_internals_are_not_servable():
    """A proxy in front of this must not be able to hand out the repository behind it."""
    for path in ('/.git/config', '/.git/objects/ab/cdef', '/.venv/pyvenv.cfg',
                 '/tests/test_edges.py', '/scripts/extract.py', '/assets/backdrop.webp',
                 '/../etc/passwd', '/parallax.html/../../etc/passwd', '/.env',
                 '/parallax-data.json.bak'):
        assert serve.route(path) is None, path


def test_a_forced_rebuild_is_floored(monkeypatch, tmp_path):
    """?refresh=1 drives a subprocess; a request loop must not be able to pin the machine."""
    calls = []

    class Done:
        returncode = 0
        stderr = ''

    data = tmp_path / 'parallax-data.json'
    data.write_text('{}')          # fresh, so the TTL is not what triggers anything
    monkeypatch.setattr(serve, 'DATA', data)
    monkeypatch.setattr(serve, 'subprocess', type('S', (), {'run': staticmethod(
        lambda *a, **k: calls.append(a) and None or Done())}))
    monkeypatch.setattr(serve, '_last_build', 0.0)
    serve.rebuild(force=True)
    assert len(calls) == 2        # extract + render
    serve.rebuild(force=True)     # immediately again: floored, no new processes
    assert len(calls) == 2
