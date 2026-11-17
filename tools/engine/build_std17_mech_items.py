# -*- coding: utf-8 -*-
"""把 2017 机械台班（std17_mech 460 块）也条目化，追加进 std17_item_v2。

评级沿用 A/B/C：
  A：编号数=金额数，金额可解析且 0<v<2e5（台班单价量级）
  B：可对齐但金额缺失/量级异常
  C：编号数与金额数不等（整块保留）
重复编号以房建装饰（既有）优先，台班只补缺。
"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
SPLIT_CODE = re.compile(r"[、,，;；/\s]+")


def split_codes(s):
    return [x for x in SPLIT_CODE.split((s or "").strip()) if x]


def split_vals(s):
    parts = [p for p in re.split(r"[/／|]", (s or "").strip()) if p.strip()]
    out = []
    for p in parts:
        try:
            out.append(float(p.replace(",", "").strip()))
        except ValueError:
            out.append(None)
    return out


def main() -> int:
    con = sqlite3.connect(DB)
    cur = con.cursor()
    existing = {r[0] for r in cur.execute('SELECT "定额编号" FROM std17_item_v2')}
    rows = cur.execute(
        'SELECT "定额编号","名称候选","计量单位","章节","页码","基价","人工费","材料费","机械费","块号" FROM std17_mech'
    ).fetchall()
    stats = {"A": 0, "B": 0, "C": 0, "dup": 0}
    for no, name, unit, sec, page, base, rg, cl, jx, blk in rows:
        codes = split_codes(no)
        bases = split_vals(base)
        if not codes:
            continue
        if len(codes) == len(bases):
            rgs, cls, jxs = split_vals(rg), split_vals(cl), split_vals(jx)
            for i, code in enumerate(codes):
                if code in existing:
                    stats["dup"] += 1
                    continue
                v = bases[i]
                trust = "A" if (v is not None and 0 < v < 200_000) else "B"
                stats[trust] += 1
                existing.add(code)
                cur.execute(
                    'INSERT INTO std17_item_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                    (code, name or "", unit or "", sec or "机械台班", str(page or ""), v,
                     rgs[i] if len(rgs) == len(codes) else None,
                     cls[i] if len(cls) == len(codes) else None,
                     jxs[i] if len(jxs) == len(codes) else None,
                     str(blk or ""), trust))
        else:
            stats["C"] += 1
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM std17_item_v2").fetchone()[0]
    a = cur.execute("SELECT COUNT(*) FROM std17_item_v2 WHERE trust='A'").fetchone()[0]
    con.close()
    print(f"台班块 {len(rows)}：新增 A={stats['A']} B={stats['B']} C(整块)={stats['C']} 重复跳过={stats['dup']}")
    print(f"std17_item_v2 合计 {total} 条，A 级 {a} 条")


if __name__ == "__main__":
    raise SystemExit(main())
