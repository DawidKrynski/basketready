"""Failure paths that can be checked without a running IRIS process."""
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready import install


@pytest.mark.parametrize('failures,expected,succeeds', [(2, 3, True), (8, 6, False)])
def test_cube_lock_retry_is_bounded(monkeypatch, failures, expected, succeeds):
    attempts = []
    sleeps = []
    def build(*args):
        attempts.append(args)
        return '#20005 cube is busy' if len(attempts) <= failures else 1
    fake = SimpleNamespace(_BuildCube=build, IsError=lambda status: status != 1, GetErrorText=str)
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: fake))
    monkeypatch.setattr(install.time, 'sleep', sleeps.append)
    if succeeds:
        install.build_cube('BRWeather')
    else:
        with pytest.raises(RuntimeError, match='#20005'):
            install.build_cube('BRWeather')
    assert len(attempts) == expected and sleeps == [1] * (expected - 1)


def test_non_lock_cube_error_is_not_retried(monkeypatch):
    fake = SimpleNamespace(_BuildCube=lambda *args: 'invalid expression', IsError=lambda status: True, GetErrorText=str)
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: fake))
    monkeypatch.setattr(install.time, 'sleep', lambda _: pytest.fail('Permanent error retried'))
    with pytest.raises(RuntimeError, match='invalid expression'):
        install.build_cube('BRWeather')


def test_kpi_reader_holds_refresh_lock_and_releases_on_failure(monkeypatch):
    calls = []
    runtime = SimpleNamespace(AcquireRead=lambda: calls.append("lock") or 1,
                              ReleaseRead=lambda: calls.append("unlock"))
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda _: runtime))
    def failed(*args):
        calls.append("read")
        raise RuntimeError("native read failed")
    monkeypatch.setattr(install, '_request', failed)
    with pytest.raises(RuntimeError, match="native read failed"):
        install.api('/api/SC/scbi/v1/kpi/values/BR_CurrentHumidity')
    assert calls == ["lock", "read", "unlock"]


def test_kpi_reader_does_not_call_native_api_before_readiness(monkeypatch):
    runtime = SimpleNamespace(AcquireRead=lambda: 0)
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda _: runtime))
    monkeypatch.setattr(install, '_request', lambda *args: pytest.fail('Read an unready cube'))
    with pytest.raises(RuntimeError, match="not ready"):
        install.api('/api/SC/scbi/v1/kpi/values/BR_CurrentHumidity')


def test_ipm_packages_all_packing_screen_files():
    from xml.etree import ElementTree

    root = Path(__file__).resolve().parents[1]
    copies = {node.attrib["Name"]: node.attrib["Target"]
              for node in ElementTree.parse(root / "module.xml").iter("FileCopy")}
    for file in ("web/entry/index.html", "web/iris/Home.cls", "web/iris/Session.cls", "web/static/index.html"):
        folder = file.rsplit("/", 1)[0] + "/"
        assert copies[folder] == "${mgrdir}basketready/" + folder
        assert (root / file).is_file()
