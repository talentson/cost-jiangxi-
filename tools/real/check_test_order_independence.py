# -*- coding: utf-8 -*-
r"""顺序无关性判据：同一条用例放在任意前缀下都必须过（Chief 2026-11-19 要求）。

为什么：今天出现过「单跑绿、全量红」。排除测试环境因素之前，不许用 skip 绕。
本脚本把目标用例分别放在几种前缀之后跑，任何一组红即 `ORDER_INDEPENDENT=FAIL`。

用法：python tools\real\check_test_order_independence.py
"""
import subprocess
import sys
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
PY = sys.executable

TARGETS = [
    "tests/test_pricing_cli_system.py::test_source_empty_rows_are_zero_with_backing_not_missing",
    "tests/test_official_2017_ingest.py::test_load_keeps_unverified_and_failed_figures",
]

PREFIXES = [
    [],
    ["tests/test_fee_labels.py"],
    ["tests/test_error_causes.py"],
    ["tests/test_cross_lib_hits.py"],
    ["tests/test_total_complete.py"],
    ["tests/test_profession_alias.py"],
    ["tests/test_pricing_cli_system.py"],
    ["tests/test_fee_rate_2004.py"],
    ["tests/test_official_2017_ingest.py"],
]


def run(args: list[str]) -> tuple[int, str]:
    p = subprocess.run([PY, "-m", "pytest", *args, "-p", "no:cacheprovider"],
                       cwd=str(WS), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    tail = [ln for ln in p.stdout.strip().splitlines() if "passed" in ln or "failed" in ln]
    return p.returncode, (tail[-1] if tail else p.stdout.strip().splitlines()[-1:] or "")


def main() -> int:
    bad = 0
    for target in TARGETS:
        print("=" * 78)
        print("目标：%s" % target.split("::")[-1])
        for prefix in PREFIXES:
            if any(prefix and prefix[0] in target for _ in (0,)):
                pass
            rc, line = run([*prefix, target])
            flag = "ok " if rc == 0 else "RED"
            print("   %s  前缀=%-45s %s" % (flag, ",".join(prefix) or "（无）", line))
            if rc != 0:
                bad += 1
    print("-" * 78)
    print("ORDER_INDEPENDENT=%s  （红 %d 组）" % ("PASS" if bad == 0 else "FAIL", bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
