# -*- coding: utf-8 -*-
"""环境整备：只装白名单缺包，并打印 UTF-8 可复现命令。

与 `tools/qa/recon/env_check.py` 分工：env_check 只报告；本脚本在用户授权后才安装。
用法：
    python tools/qa/env_setup.py --check
    python tools/qa/env_setup.py --install
    python tools/qa/env_setup.py --print
退出码：0=就绪，1=有缺口，2=用法错误。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

# 允许 `python tools/qa/env_setup.py ...` 直接跑（此时 sys.path[0] 是脚本目录）。
if __package__ in (None, ""):  # pragma: no cover - CLI bootstrap
    _ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)

# import 名 -> pip 包名（只允许这几个，禁止把本脚本当任意安装器）
REQUIRED = {
    "openpyxl": "openpyxl",
    "xlrd": "xlrd",
    "rapidfuzz": "rapidfuzz",
    "multipart": "python-multipart",
    "fastapi": "fastapi",
    "pytest": "pytest",
}
_ALLOWED = set(REQUIRED.values())


def missing_packages(deps: dict) -> list[str]:
    """按真实 import 结果返回缺失的 pip 包名。"""
    out: list[str] = []
    for module, package in REQUIRED.items():
        if not (deps.get(module) or {}).get("import_ok"):
            out.append(package)
    return out


def build_install_command(packages) -> list[str]:
    unknown = [p for p in packages if p not in _ALLOWED]
    if unknown:
        raise ValueError("不在白名单：%s" % ", ".join(unknown))
    return [sys.executable, "-m", "pip", "install", *packages]


def check_ready(deps: dict | None = None):
    if deps is None:
        from tools.qa.recon.env_check import check
        deps = check()["deps"]
    blockers = []
    for module, package in REQUIRED.items():
        info = deps.get(module) or {}
        if not info.get("import_ok"):
            blockers.append("%s（pip: %s）import 失败：%s"
                            % (module, package, info.get("error") or "未安装"))
    return (not blockers, blockers)


def utf8_hint() -> str:
    return (
        "PYTHONUTF8=1 PYTHONIOENCODING=utf-8 python -m pytest <用例> -o addopts=\"\" -q "
        "--basetemp=out/qa/_basetemp_<id>"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="环境整备（白名单安装 + UTF-8 提示）")
    parser.add_argument("--check", action="store_true", help="只检查（默认）")
    parser.add_argument("--install", action="store_true", help="安装白名单缺包")
    parser.add_argument("--print", action="store_true", help="打印 UTF-8 启动命令")
    args = parser.parse_args(argv)
    if args.print:
        print(utf8_hint())
        return 0

    from tools.qa.recon.env_check import check
    deps = check()["deps"]
    missing = missing_packages(deps)
    if args.install and missing:
        print("install:", " ".join(missing))
        code = subprocess.call(build_install_command(missing))
        if code != 0:
            print("ENV_SETUP=FAIL install_exit=%d" % code)
            return 1
        deps = check()["deps"]

    ok, blockers = check_ready(deps)
    for line in blockers:
        print("BLOCK:", line)
    print("ENV_SETUP=%s missing=%d" % ("PASS" if ok else "FAIL", len(missing_packages(deps))))
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())