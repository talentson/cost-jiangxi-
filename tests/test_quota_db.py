from pathlib import Path

import pytest

from tools.engine import quota_db


def test_explicit_path_wins(tmp_path, monkeypatch):
    explicit = tmp_path / "explicit.sqlite"
    explicit.write_bytes(b"x")
    env = tmp_path / "env.sqlite"
    env.write_bytes(b"x")
    monkeypatch.setenv("JXJIA_QUOTA_DB", str(env))
    assert quota_db.quota_db_path(str(explicit)) == str(explicit.resolve())


def test_env_then_workspace_order(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    target = ws / "out" / "sjms_quota.sqlite"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x")
    monkeypatch.setenv("JXJIA_WS", str(ws))
    monkeypatch.delenv("JXJIA_QUOTA_DB", raising=False)
    assert quota_db.quota_db_path() == str(target.resolve())


def test_missing_library_is_explicit(tmp_path, monkeypatch):
    monkeypatch.setenv("JXJIA_QUOTA_DB", str(tmp_path / "missing.sqlite"))
    with pytest.raises(quota_db.QuotaDbError, match="定额库不可用") as exc_info:
        quota_db.quota_db_path()
    assert str((tmp_path / "missing.sqlite").resolve()) in str(exc_info.value)
    assert quota_db.quota_db_path(required=False) is None


def test_relative_env_path_uses_workspace_or_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JXJIA_WS", raising=False)
    monkeypatch.setenv("JXJIA_QUOTA_DB", "relative.sqlite")
    target = tmp_path / "relative.sqlite"
    target.write_bytes(b"x")
    assert quota_db.quota_db_path() == str(target.resolve())

    ws = tmp_path / "ws"
    ws_target = ws / "relative.sqlite"
    ws_target.parent.mkdir()
    ws_target.write_bytes(b"x")
    monkeypatch.setenv("JXJIA_WS", "ws")
    assert quota_db.quota_db_path() == str(ws_target.resolve())


def test_relative_explicit_path_uses_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    target = Path(tmp_path) / "explicit.sqlite"
    target.write_bytes(b"x")
    assert quota_db.quota_db_path("explicit.sqlite") == str(target.resolve())
