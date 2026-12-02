# -*- coding: utf-8 -*-
"""环境自检（doctor）：解释器 / 第三方库 / 数据库 / 临时目录。

用法（仓库根）::

    TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -m tools.engine.doctor

退出码：0 = 全绿；1 = 有硬项失败。

口径（Task 0 纪律，勿改）：

1. **只报读数，不写等值断言**——这里不做 ``fastapi == "0.165.0"`` 之类的判断，
   版本怎么升都不该让自检变红。
2. ``全绿`` 只由三件硬项决定：解释器满足下限、临时目录可写、库文件全部可只读打开。
   第三方库缺失不计入 ``全绿``（可能是可选库），但必须逐个列名并记 ``"缺失"``。
3. 库文件清单从 ``DB_FILES`` 读取，缺哪个就在 ``数据库`` 里标 ``False`` 并留路径，
   **不抛异常**——自检本身不允许因为环境不全而崩。
"""
from __future__ import annotations

import importlib
import importlib.metadata as metadata
import json
import os
import sqlite3
import sys
from pathlib import Path

#: 仓库根（本文件位于 tools/engine/doctor.py）
REPO_ROOT = Path(__file__).resolve().parents[2]

#: 解释器版本下限（major, minor）
MIN_PYTHON = (3, 12)

#: 库清单：(报告键名, import 模块名, 发行包名)
#: 键名按 brief 写法；python-docx 的模块名是 docx，
#: rapidocr 在基线解释器里的可导入模块是 rapidocr_onnxruntime（发行名 rapidocr-onnxruntime）。
LIBRARIES: tuple[tuple[str, str, str], ...] = (
    ("rapidfuzz", "rapidfuzz", "rapidfuzz"),
    ("openpyxl", "openpyxl", "openpyxl"),
    ("pymupdf", "pymupdf", "pymupdf"),
    ("python-docx", "docx", "python-docx"),
    ("rapidocr_onnxruntime", "rapidocr_onnxruntime", "rapidocr-onnxruntime"),
)

#: 需要可只读打开的项目库（相对仓库根；路径本身是数据，不加等值断言）
DB_FILES: tuple[str, ...] = (
    "out/sjms_quota.sqlite",
    "out/信息价/info_price.sqlite",
    "out/gld.sqlite",
    "out/gld_derived.sqlite",
)

#: 临时目录环境变量，按顺序取第一个非空值
TEMP_ENV_VARS = ("TEMP", "TMP")

MISSING = "缺失"

#: 用法提示（main 遇到未知参数时打印；退出码 2，与 AGENTS §5 的「2=用法错误」一致）
USAGE = "用法: python -m tools.engine.doctor   # 无参数即自检；0=全绿 1=有硬项失败 2=用法错误"


def _interpreter() -> dict:
    """解释器版本、路径、是否满足下限。"""
    v = sys.version_info
    return {
        "版本": "%d.%d.%d" % (v.major, v.minor, v.micro),
        "路径": os.path.abspath(sys.executable),
        "满足下限": (v.major, v.minor) >= MIN_PYTHON,
    }


def _library_version(module_name: str, dist_name: str) -> str:
    """取库版本：先读模块 ``__version__``，失败再用发行包元数据兜底，仍失败记「缺失」。"""
    version = None
    try:
        module = importlib.import_module(module_name)
    except Exception:  # 任何 import 期异常都只降级为「缺失」，不让自检崩
        module = None
    if module is not None:
        raw = getattr(module, "__version__", None)
        if raw:
            version = str(raw).strip() or None
    if version is None:
        try:
            version = str(metadata.version(dist_name)).strip() or None
        except Exception:
            version = None
    return version or MISSING


def _libraries() -> dict:
    return {
        display: _library_version(module_name, dist_name)
        for display, module_name, dist_name in LIBRARIES
    }


def _resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else REPO_ROOT / path_str


def _db_readable(path_str: str) -> bool:
    """库文件存在且能以 mode=ro 打开并读到 sqlite_master。"""
    path = _resolve(path_str)
    try:
        if not path.is_file():
            return False
    except OSError:
        return False
    uri = "file:" + path.as_posix().replace("?", "%3f").replace("#", "%23") + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error:
        return False
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def _temp_dir() -> dict:
    """TEMP/TMP 指向的目录存在且可写（写一个探针文件再删掉）。

    终审 fix 3：TEMP/TMP 都没设时**回落到 ``tempfile.gettempdir()``**。原先只读环境
    变量，没设的机器上第一步就判「临时目录不可写」、整条演示死在第 1 步——那是把
    「没配环境变量」当成了「目录不可用」，读数本身是错的。

    但回落只发生在**两个变量都没有非空值**时：用户显式指了一个不可写路径（比如
    ``TEMP=/nonexistent``），就必须如实报不可写，不许拿平台默认目录把它救回来——
    那是替环境撒谎，自检也就没有意义了。
    """
    path_str = next((os.environ.get(n) for n in TEMP_ENV_VARS if os.environ.get(n)), "")
    source = "环境变量 " + "/".join(TEMP_ENV_VARS)
    if not path_str:
        import tempfile
        path_str = tempfile.gettempdir()
        source = "系统默认（TEMP/TMP 未设置，回落 tempfile.gettempdir()）"
    info = {"路径": path_str, "可写": False, "来源": source}
    if not path_str:
        return info
    try:
        path = Path(path_str)
        if not path.is_dir():
            return info
        probe = path / ("_doctor_probe_%d.tmp" % os.getpid())
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        info["可写"] = True
    except OSError:
        info["可写"] = False
    return info


def check(db_paths=None) -> dict:
    """跑一遍自检并返回读数。

    :param db_paths: 可选的库文件清单覆盖（默认为 ``DB_FILES``）；仅供测试与临时排查用。
    """
    db_list = tuple(DB_FILES if db_paths is None else db_paths)
    interpreter = _interpreter()
    libraries = _libraries()
    databases = {rel: _db_readable(rel) for rel in db_list}
    temp = _temp_dir()
    full_green = (
        interpreter["满足下限"]
        and temp["可写"]
        and all(databases.values())
    )
    return {
        "解释器": interpreter,
        "库": libraries,
        "数据库": databases,
        "临时目录": temp,
        "全绿": bool(full_green),
    }


def main(argv=None) -> int:
    """CLI 入口：打印 JSON 读数，全绿返回 0，否则 1；未知参数打印用法返回 2。"""
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        print(USAGE, file=sys.stderr)
        return 2
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["全绿"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
