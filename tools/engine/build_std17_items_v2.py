# -*- coding: utf-8 -*-
"""2017 定额条目化 v2：块行拆条目并给出可信度分级（不猜、不编）。

输入 std17 块索引 CSV；输出 std17_item_v2 表：
  trust = A（编号数=金额数，且金额全部可解析、量级合理）
          B（编号数=金额数，但有金额缺失/量级异常）
          C（编号数与金额数不等，只能保留整块）
"""
from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
CSVP = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\std17\2017房建装饰_定额块索引.csv"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")

SPLIT_CODE = re.compile(r"[、,，;；/\s]+")


def split_codes(s: str) -> list[str]:
    return [x for x in SPLIT_CODE.split((s or "").strip()) if x]


def split_vals(s: str) -> list[float | None]:
    parts = [p for p in re.split(r"[/／|]", (s or "").strip()) if p.strip()]
    out: list[float | None] = []
    for p in parts:
        t = p.replace(",", "").strip()
        try:
            out.append(float(t))
        except ValueError:
            out.append(None)
    return out


def main() -> int:
    rows = list(csv.DictReader(io.open(CSVP, encoding="utf-8-sig")))
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute("DROP TABLE IF EXISTS std17_item_v2")
    cur.execute("""CREATE TABLE std17_item_v2(
      定额编号 TEXT, 名称 TEXT, 单位 TEXT, 章节 TEXT, 页码 TEXT,
      基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL, 块号 TEXT, trust TEXT)""")
    stats = {"A": 0, "B": 0, "C": 0, "rows": 0}
    for r in rows:
        codes = split_codes(r.get("定额编号", ""))
        base = split_vals(r.get("基价", ""))
        rg = split_vals(r.get("人工费", ""))
        cl = split_vals(r.get("材料费", ""))
        jx = split_vals(r.get("机械费", ""))
        stats["rows"] += 1
        if not codes:
            continue
        if len(codes) == len(base):
            for i, code in enumerate(codes):
                v = base[i]
                trust = "A"
                if v is None or not (0 < v < 2_000_000):
                    trust = "B"
                stats[trust] += 1
                cur.execute("INSERT INTO std17_item_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    code, r.get("名称候选") or "", r.get("计量单位") or "", r.get("章节") or "",
                    str(r.get("页码") or ""), v,
                    rg[i] if len(rg) == len(codes) else None,
                    cl[i] if len(cl) == len(codes) else None,
                    jx[i] if len(jx) == len(codes) else None,
                    str(r.get("块号") or ""), trust))
        else:
            stats["C"] += 1
            cur.execute("INSERT INTO std17_item_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                r.get("定额编号") or "", r.get("名称候选") or "", r.get("计量单位") or "",
                r.get("章节") or "", str(r.get("页码") or ""),
                base[0] if len(base) == 1 else None, None, None, None,
                str(r.get("块号") or ""), "C"))
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM std17_item_v2").fetchone()[0]
    con.close()
    print(f"块 {stats['rows']} → 条目 {total}；A={stats['A']} B={stats['B']} C(整块)={stats['C']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
