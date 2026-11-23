# -*- coding: utf-8 -*-
"""Phase 0 环境自检：只检测与报告，**不安装、不升级、不改环境**。

口径（与 Phase 0 计划 Task 1 一致）：
  · `blocking` 只放两类硬伤：UTF-8/控制台编码问题、basetemp 不可写；
  · 依赖缺失或 import 失败只进 `warnings`——本工具**不擅自安装**，只报缺口；
  · 依赖状态按**真实 import 结果**记，不靠 find_spec 蒙混
    （onnxruntime 可能已安装但 DLL 装不上，必须按 import 判定）。

用法：
    python tools/qa/recon/env_check.py --json out/qa/recon/env_check.json
退出码：有 blocking 返回 1，否则 0。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import importlib.util
import io
import json
import locale
import os
import platform
import sys
import tempfile

# 依赖清单：键为 import 名（与 pip 包名一致者直接同名）
DEPS: tuple[str, ...] = (
    "openpyxl",              # .xlsx 读取
    "xlrd",                  # 老式 .xls 读取
    "onnxruntime",           # OCR / AI 推理（装了也可能 DLL 起不来，按 import 判定）
    "rapidocr_onnxruntime",  # OCR
    "rapidfuzz",             # 清单名称相似度（引擎多处在用）
    "numpy",
    "PIL",
    "fastapi",               # tools/web
    "multipart",             # pip 名 python-multipart
    "pytest",
    "cryptography",          # GBQ/GSP 容器解密
    "lxml",
    "pymupdf",               # tools 里的 fitz
)

# 本机禁用目录：Grok Bot 占用，pytest --basetemp 不得使用
FORBIDDEN_TEMP = "d:\\dsh\\pytest_tmp"
RECOMMENDED_TEMP = r"C:\Users\admin\AppData\Local\Temp\opencode"


def _is_utf8(text: str) -> bool:
    """编码串归一后是否表示 UTF-8（utf-8 / utf8 / utf_8 皆可）。"""
    s = (text or "").strip().lower().replace("_", "-")
    return "utf-8" in s or "utf8" in s


def _console_encoding(env_encoding: str = "") -> str:
    """有效控制台编码：env 给了 PYTHONIOENCODING 就以它为准，否则取当前 stdout 编码。"""
    if env_encoding:
        return env_encoding
    enc = getattr(sys.stdout, "encoding", None) or ""
    if not enc:
        try:
            enc = locale.getpreferredencoding(False) or ""
        except Exception:  # pragma: no cover - 极端环境
            enc = ""
    return enc


def _short_error(exc: BaseException) -> str:
    """异常文本压成单行短句——numpy 之类的报错能刷几十行，报告里只留头一句。"""
    text = f"{type(exc).__name__}: {exc}"
    text = " ".join(text.split())
    return text if len(text) <= 200 else text[:197] + "..."


def _check_dep(name: str) -> dict:
    """单个依赖：found=可发现，import_ok=真能 import，error=失败原因。

    探测 import 时静音 stdout/stderr——rapidocr 这类库 import 完会自己 print，
    不静音会把体检报告冲花。
    """
    found = False
    try:
        found = importlib.util.find_spec(name) is not None
    except Exception:
        found = False
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            importlib.import_module(name)
    except Exception as exc:
        return {"found": found, "import_ok": False, "error": _short_error(exc)}
    return {"found": True, "import_ok": True, "error": ""}


def _basetemp_status() -> tuple[str, bool, str]:
    """临时目录路径 + 是否可写（真建一个临时文件再删掉）+ 失败原因。

    清理走 finally：即便 close/remove 自己抛错，也要保证探针文件不留在盘上、
    文件描述符不漏；同时把**原始**失败原因留给调用方（清理异常不覆盖它）。
    """
    path = tempfile.gettempdir()
    fd: int | None = None
    tmp: str | None = None
    err = ""
    try:
        fd, tmp = tempfile.mkstemp(prefix="env_check_", dir=path)
        os.close(fd)
        fd = None
        os.remove(tmp)
        tmp = None
    except Exception as exc:
        err = _short_error(exc)
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        if tmp is not None:
            try:
                os.remove(tmp)
            except Exception:
                pass
    return path, not err, err


def _is_forbidden_temp(path: str) -> bool:
    """临时目录是否就是被占用的 `D:\\dsh\\pytest_tmp`（或其子目录）。

    不能用裸字符串 startswith：那样 `D:\\dsh\\pytest_tmp_other` 也会被误判。
    这里按规范化路径分量比：等于目标，或真在目标之下。
    """
    try:
        target = os.path.normcase(os.path.normpath(FORBIDDEN_TEMP))
        candidate = os.path.normcase(os.path.normpath(path))
    except Exception:
        return False
    if not candidate or not target:
        return False
    if candidate == target:
        return True
    return candidate.startswith(target.rstrip("\\/") + os.sep)


def check(env: dict[str, str] | None = None) -> dict:
    """环境体检。`env` 给了就用它（可复现），没给才读 os.environ。"""
    effective = os.environ if env is None else env
    raw = effective.get("PYTHONIOENCODING") or ""
    utf8 = _is_utf8(raw)

    deps = {name: _check_dep(name) for name in DEPS}

    bt_path, bt_writable, bt_err = _basetemp_status()
    console = _console_encoding(raw)

    blocking: list[str] = []
    warnings: list[str] = []

    if not utf8:
        blocking.append(
            f"PYTHONIOENCODING 未设置为 utf-8（当前：{raw or '未设置'}；控制台编码：{console}）；"
            "本机跑全量测试需 PYTHONIOENCODING=utf-8 才全绿"
        )
    if not bt_writable:
        blocking.append(f"basetemp 不可写：{bt_path}（{bt_err}）")

    for name, info in deps.items():
        if info["import_ok"]:
            continue
        if info["found"]:
            warnings.append(f"依赖 {name} 已安装但 import 失败：{info['error']}")
        else:
            warnings.append(f"缺少依赖 {name}：{info['error']}")

    if _is_forbidden_temp(bt_path):
        warnings.append(
            f"临时目录指向被占用的 {bt_path}；pytest --basetemp 请用 {RECOMMENDED_TEMP}\\..."
        )

    return {
        "python": platform.python_version(),
        "utf8": utf8,
        "deps": deps,
        "basetemp": {"path": bt_path, "writable": bt_writable},
        "blocking": blocking,
        "warnings": warnings,
    }


def _emit(line: str) -> None:
    """打印一行；控制台编码不支汉字时退回 UTF-8 容错输出，不让报告本身崩掉。"""
    try:
        print(line)
    except UnicodeEncodeError:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        print(line)


def _render(result: dict) -> str:
    lines = [
        f"python      : {result['python']}",
        f"utf8        : {result['utf8']}",
        f"basetemp    : {result['basetemp']['path']} (writable={result['basetemp']['writable']})",
        "deps        :",
    ]
    for name, info in result["deps"].items():
        state = "OK" if info["import_ok"] else ("IMPORT_FAIL" if info["found"] else "MISSING")
        lines.append(f"  - {name:<22} {state}{'  ' + info['error'] if info['error'] else ''}")
    for title, key in (("blocking", "blocking"), ("warnings", "warnings")):
        lines.append(f"{title:<12}:")
        items = result[key]
        if items:
            lines.extend(f"  - {x}" for x in items)
        else:
            lines.append("  (无)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="环境自检（只报告，不安装）")
    parser.add_argument("--json", metavar="PATH", help="把体检结果写成 JSON 文件")
    args = parser.parse_args(argv)

    result = check()

    if args.json:
        path = os.path.abspath(args.json)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

    _emit(_render(result))
    return 1 if result["blocking"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
