"""统一解析并只读打开完整定额库；缺库时不静默退化为空数据。"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DB_NAME = "sjms_quota.sqlite"


class QuotaDbError(RuntimeError):
    """完整定额库不可用。"""


def _workspace_root() -> Path:
    raw = (os.environ.get("JXJIA_WS") or "").strip()
    if not raw:
        return PACKAGE_ROOT
    path = Path(raw).expanduser()
    return (path if path.is_absolute() else Path.cwd() / path).resolve()


def _configured_path(raw: str, *, env_value: bool = False) -> Path:
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path.resolve()
    base = Path.cwd()
    if env_value and (os.environ.get("JXJIA_WS") or "").strip():
        base = _workspace_root()
    return (base / path).resolve()


def quota_db_path(db: str | None = None, required: bool = True) -> str | None:
    """按显式参数、环境变量、工作区、包根顺序解析既有定额库。

    显式参数与环境变量是使用者的明确选择；所选文件缺失时直接报错，
    不偷偷改读另一份库。未指定它们时，工作区文件优先于包内文件。
    """
    explicit = str(db).strip() if db is not None else ""
    env_db = (os.environ.get("JXJIA_QUOTA_DB") or "").strip()
    if explicit:
        candidates = [_configured_path(explicit)]
    elif env_db:
        candidates = [_configured_path(env_db, env_value=True)]
    else:
        candidates = []
        if (os.environ.get("JXJIA_WS") or "").strip():
            candidates.append(_workspace_root() / "out" / _DEFAULT_DB_NAME)
        candidates.append(PACKAGE_ROOT / "out" / _DEFAULT_DB_NAME)

    attempted: list[str] = []
    for candidate in candidates:
        resolved = candidate.resolve()
        value = str(resolved)
        if value in attempted:
            continue
        attempted.append(value)
        if resolved.is_file():
            return value
    if required:
        raise QuotaDbError(
            f"定额库不可用：已尝试路径 {'；'.join(attempted)}。请提供完整 out/sjms_quota.sqlite，"
            "或设置 JXJIA_QUOTA_DB/JXJIA_WS。"
        )
    return None


def open_quota_ro(db: str | None = None) -> sqlite3.Connection:
    """打开既有完整定额库（mode=ro）；连接关闭责任由调用方负责。"""
    path = quota_db_path(db)
    if path is None:  # required=True 时不会到达，保留类型收敛
        raise QuotaDbError("定额库不可用：未解析到数据库路径")
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)
