# -*- coding: utf-8 -*-
"""一键刷新数据链路：生产表 → 基价回填 → 消耗量审计 → 可计价判定 → 覆盖率。

用法：python tools/engine/refresh_all.py [--measure]
"""
from __future__ import annotations

import subprocess
import sys
import time

PY = sys.executable
ROOT = r"D:/dsh/计价软件"
STEPS = [
    ("解析基价（旧序列 dat）", ["tools/engine/parse_old_quota_price.py", "--all"]),
    ("构建生产表", ["tools/engine/build_quota_book.py"]),
    ("基价回填（含模糊）", ["tools/engine/join_price.py"]),
    ("消耗量审计", ["tools/engine/audit_consumption.py"]),
    ("可计价判定", ["tools/engine/rebuild_base_price.py"]),
]


def run(args: list[str]) -> int:
    cmd = [PY, "-B", "-X", "utf8"] + args
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    out = (p.stdout or "").strip().splitlines()
    tail = out[-1] if out else ""
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()[-1:] or tail
    print("  %-22s rc=%d %5.1fs  %s" % (args[0].split("/")[-1], p.returncode, time.time() - t0,
                                        str(tail)[:90]))
    return p.returncode


def main() -> int:
    rc = 0
    for name, args in STEPS:
        if args[-1] == "--all":          # 该脚本无 --all 时跳过
            args = args[:-1]
            if "parse_old_quota_price" in args[0]:
                continue
        print(name)
        rc |= run(args)
    if "--measure" in sys.argv:
        for prof in ("01", "03", "04", "05"):
            run(["tools/engine/measure_ocr_coverage.py", "--prefix", prof, "--n", "100"])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
