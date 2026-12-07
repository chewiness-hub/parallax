"""The extractor's own parsers — nothing here touches a live estate."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import extract  # noqa: E402

# Real shape: properties alphabetical, units separated by one blank line, so `Id=` trails the
# ExecStart and WorkingDirectory it belongs to.
SAMPLE = """ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -m http.server 8732 --bind 127.0.0.1 --directory /srv/estate/receipts ; ignore_errors=no }
WorkingDirectory=/srv/estate/receipts
Id=receipts.service

ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 front.py }
WorkingDirectory=/srv/estate/front
Id=front.service
"""


def test_unit_facts_binds_values_to_their_own_block():
    facts = extract.parse_unit_facts(SAMPLE)
    assert facts['receipts.service']['workdir'] == '/srv/estate/receipts'
    assert facts['front.service']['workdir'] == '/srv/estate/front'
    assert 'front.py' in facts['front.service']['exec']


def test_unit_facts_does_not_leak_the_previous_units_directory():
    facts = extract.parse_unit_facts(SAMPLE)
    assert 'receipts' not in facts['front.service']['workdir']


def test_unit_facts_tolerates_empty_output():
    assert extract.parse_unit_facts('') == {}


def test_a_missing_command_is_not_an_error():
    """macOS and Windows have no systemctl; the map must survive reading fewer sources."""
    assert extract.sh('definitely-not-a-real-binary-xyz', '--version') == ''


def test_read_text_tolerates_a_missing_source(tmp_path):
    assert extract.read_text(tmp_path / 'nope.md') == ''


def test_main_survives_a_bare_install(tmp_path, monkeypatch):
    """A fresh Hermes home has no ledger, memories, cron jobs or profiles — and must not crash."""
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'config.yaml').write_text('skills:\n  disabled: []\n')
    (home / 'skills').mkdir()
    estate = tmp_path / 'estate'
    estate.mkdir()
    monkeypatch.setattr(extract, 'H', home)
    monkeypatch.setattr(extract, 'PROJECTS', estate)
    monkeypatch.setattr(extract, 'sh', lambda *a: '')
    out = tmp_path / 'data.json'
    extract.main(out=out)
    data = json.loads(out.read_text())
    assert data['nodes'] == [] and data['edges'] == []
    assert data['meta']['dates']


def test_doctor_says_nothing_to_map_and_fails(tmp_path, monkeypatch, capsys):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setattr(extract, 'H', home)
    monkeypatch.setattr(extract, 'PROJECTS', tmp_path / 'absent')
    monkeypatch.setattr(extract, 'sh', lambda *a: '')
    assert extract.doctor() == 1
    printed = capsys.readouterr().out
    assert 'MISSING' in printed and 'Nothing to map' in printed


def test_doctor_finds_a_skill_and_passes(tmp_path, monkeypatch, capsys):
    home = tmp_path / 'home'
    d = home / 'skills' / 'cat' / 'one'
    d.mkdir(parents=True)
    (d / 'SKILL.md').write_text('---\nname: one\ndescription: x\n---\n# one\n')
    (home / 'config.yaml').write_text('skills:\n  disabled: []\n')
    monkeypatch.setattr(extract, 'H', home)
    monkeypatch.setattr(extract, 'PROJECTS', tmp_path / 'absent')
    monkeypatch.setattr(extract, 'sh', lambda *a: '')
    assert extract.doctor() == 0
    printed = capsys.readouterr().out
    assert '1 skill' in printed and 'Something to map' in printed
