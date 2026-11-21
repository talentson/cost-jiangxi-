# -*- coding: utf-8 -*-
r"""基价恒等式的正确形式核验（只读）。

问题：A13 族「基价 ≠ 人+材+机」，差额是不是 `其他`（D 类架线费/回程费）列？
若 基价 == 人工+材料+机械+其他 全库成立，那么「排除 A13 族」就不必了，
应写成「恒等式要带其他列」——前者是躲，后者是修。

用法：python tools\real\check_base_identity_forms.py
"""
import sqlite3
import sys
from collections import Counter

DB = "file:out/sjms_quota.sqlite?mode=ro"


def num(v):
    return 0.0 if v in (None, "") else float(v)


def main() -> int:
    c = sqlite3.connect(DB, uri=True)
    rows = c.execute(
        'SELECT 库, 编号, 名称, "基价", "人工费", "材料费", "机械费", "其他", "主材", "设备" '
        'FROM quota WHERE 编号 IS NOT NULL AND TRIM(编号)<>\'\''
    ).fetchall()
    print("有编号行数 %d" % len(rows))

    forms = {
        "人+材+机": lambda rg, cl, jx, qt, zc, sb: rg + cl + jx,
        "人+材+机+其他": lambda rg, cl, jx, qt, zc, sb: rg + cl + jx + qt,
        "人+材+机+其他+主材+设备": lambda rg, cl, jx, qt, zc, sb: rg + cl + jx + qt + zc + sb,
    }
    for name, f in forms.items():
        ok = bad = 0
        worst = []
        for lib, no, nm, base, rg, cl, jx, qt, zc, sb in rows:
            b = num(base)
            s = f(num(rg), num(cl), num(jx), num(qt), num(zc), num(sb))
            if abs(b - round(s, 2)) <= 0.011:
                ok += 1
            else:
                bad += 1
                if len(worst) < 5:
                    worst.append((no, round(b, 2), round(s, 2), round(b - s, 2)))
        print("  %-26s 成立 %5d ｜ 不成立 %5d   例：%s" % (name, ok, bad, worst))

    # A13 族的 其他 列取值
    print("\nA13 族带差额的行，其他列：")
    for no, base, rg, cl, jx, qt in c.execute(
            'SELECT 编号, "基价","人工费","材料费","机械费","其他" FROM quota '
            "WHERE 编号 IN ('A13-24','A13-25','A13-26','A13-18','A13-19') ORDER BY 编号"):
        print("   %-8s 基价=%9.2f 人+材+机=%9.2f 其他=%8.2f  差=%8.2f"
              % (no, num(base), num(rg) + num(cl) + num(jx), num(qt),
                 num(base) - (num(rg) + num(cl) + num(jx))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
