# -*- coding: utf-8 -*-
"""严格评估 2017 条目名称质量：区分「真子目名」与「表头/规格/说明残留」。"""
from __future__ import annotations

import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
BAD_KW = ("工作内容", "额编", "定额编", "元）", "元)", "项目名称", "计量单位",
          "单价", "合价", "序号", "说明", "其中", "价差")
SPEC = re.compile(r"^[0-9A-Za-z×xX*.\-/（）()\s]+$")


def is_real(n: str) -> bool:
    t = (n or "").strip()
    if len(t) < 4:
        return False
    if any(k in t for k in BAD_KW):
        return False
    if SPEC.match(t):
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", t))
    return cjk >= 3


def main() -> int:
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("SELECT 编号, 名称 FROM quota_2017_full").fetchall()
    con.close()
    good = [no for no, nm in rows if is_real(nm)]
    print("2017 条目 %d｜真子目名 %d（%.1f%%）｜不可用 %d"
          % (len(rows), len(good), 100.0 * len(good) / max(len(rows), 1),
             len(rows) - len(good)))
    for no, nm in rows[:8]:
        print("   %-12s %-26s %s" % (no, (nm or "")[:24], "✓" if is_real(nm) else "✗"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
