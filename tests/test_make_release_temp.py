from pathlib import Path

from tools import make_release


def test_release_temp_is_project_local_even_when_env_temp_is_posix(monkeypatch):
    monkeypatch.setenv("TEMP", "/tmp")
    monkeypatch.setenv("TMP", "/tmp")
    import importlib
    module = importlib.reload(make_release)
    root = Path(module.ROOT)
    assert Path(module.TEMP) == root / "_tmp"
