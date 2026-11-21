# -*- coding: utf-8 -*-
r"""核实数据侧那条：B 系是否在两个库并存 —— 决定 cross_lib_hits 判据该按库还是按前缀。
只读 out\sjms_quota.sqlite。
"""
import datetime
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

DB = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")
B5_259_LIKE = ["B5-259", "B1-1", "A1-1", "A1-110", "A1-29"]


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    cur = con.cursor()

    print("=== 各库按编号首字母（族）统计 ===")
    fam = defaultdict(lambda: defaultdict(int))
    for lib, no in cur.execute("select 库, 编号 from quota"):
        m = re.match(r"^([A-Za-z]+)", (no or "").strip())
        f = m.group(1).upper()[:1] if m else "(空/无字母)"
        fam[f][lib] += 1
    for f in sorted(fam):
        parts = " ｜ ".join(f"{k}={v}" for k, v in sorted(fam[f].items()))
        multi = "  ★多库并存" if len(fam[f]) > 1 else ""
        print(f"  族 {f:<12} {parts}{multi}")

    print("\n=== 具体编号落在哪些库 ===")
    for no in B5_259_LIKE:
        libs = [r[0] for r in cur.execute(
            "select distinct 库 from quota where 编号=?", (no,))]
        print(f"  {no:<8} → {libs if libs else '（无）'}")

    print("\n=== 前缀（如 B5-）落在哪些库 ===")
    for pfx in ("A1-", "A2-", "A6-", "B1-", "B5-", "C1-", "D8-"):
        libs = sorted({r[0] for r in cur.execute(
            "select 库 from quota where 编号 like ?", (pfx + "%",))})
        flag = "★多库" if len(libs) > 1 else ""
        print(f"  {pfx:<6} → {libs} {flag}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
