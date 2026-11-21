# -*- coding: utf-8 -*-
r"""两条硬事实核验（Chief 2026-11-19 派，只读）。

1) A13 族（轨道式基础铺拆费）基价 ≠ 人工+材料+机械 —— 差在哪、差多少
2) 跨库价差：同一编号在多个库有不同基价的有几组（裸编码取价会取到不确定值）

用法：python tools\real\check_a13_and_ambiguous_price.py
"""
import sqlite3
import sys


def main() -> int:
    c = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    cols = [r[1] for r in c.execute("PRAGMA table_info(quota)")]
    print("quota 列：%s" % cols)

    print("\n== A13 族 基价 vs 人+材+机 ==")
    rows = c.execute(
        'SELECT 库, 编号, 名称, "基价", "人工费", "材料费", "机械费" FROM quota '
        'WHERE 编号 LIKE ? ORDER BY 编号', ("A13-%",)).fetchall()
    for lib, no, name, base, rg, cl, jx in rows:
        b = base or 0
        s = (rg or 0) + (cl or 0) + (jx or 0)
        diff = round(b - s, 2)
        print("   %-8s %-8s 基价=%9.2f 人材机合计=%9.2f 差=%9.2f  %s"
              % (lib, no, b, s, diff, (name or "")[:22]))

    print("\n== 跨库价差：同编号、不同库、基价不同 ==")
    grp = c.execute(
        'SELECT 编号, COUNT(DISTINCT 库) k FROM quota '
        "WHERE TRIM(COALESCE(编号,''))<>'' GROUP BY 编号 HAVING k>1").fetchall()
    print("   同编号跨库（任意价）%d 个" % len(grp))
    diff_price = []
    for no, _k in grp:
        vals = c.execute('SELECT 库, "基价" FROM quota WHERE 编号=?', (no,)).fetchall()
        prices = {str(v[1]) for v in vals}
        if len(prices) > 1:
            diff_price.append((no, vals))
    print("   其中基价不同 %d 个" % len(diff_price))
    for no, vals in diff_price[:10]:
        print("   %-12s %s" % (no, " ｜ ".join("%s=%s" % (l, p) for l, p in vals)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
