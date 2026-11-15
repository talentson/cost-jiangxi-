# -*- coding: utf-8 -*-
"""从审核书【费1】送审列取 13 本 v1 缺失的规费/税金，复算 total 是否闭合，出补源表。

用途：D-01 缺陷的可执行补源清单（数据侧直接照抄即可，不需重新建模）。
"""
import csv
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, r"D:\dsh\计价软件\tools\qa")
import qa_c1c5_independent as Q

ROOT = (r"D:\dsh\计价软件\samples\白改黑\1、高新区航空小镇基础设施一期工程"
        r"设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）"
        r"\高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
PROJ = r"D:\dsh\计价软件\out\projects\real"
OUT = r"D:\dsh\计价软件\out\qa\补源_version_info_v1_20261111.csv"
ROADS = ["丰源路", "兴园路", "创元路", "合盛路", "梧桐大道附属", "正佳路", "滨江西路",
         "瓷苑路", "直航路", "致远路", "长城创域路", "长虹路", "龙井路"]


def d2(x):
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


rows, bad = [], 0
for road in ROADS:
    pp = Q.parse_fei1(os.path.join(ROOT, road, road + ".xlsx"))
    g = lambda k, f="submit": Q.pick(pp["rows"], k, f)
    a = g("一") or 0
    m = (g("二") or 0) + (g("三") or 0)     # 二 单价措施 + 三 总价措施
    o = g("四") or 0
    gf, tax, total = g("五"), g("六"), g("七")
    recalc = d2((a + m + o + gf + tax) * Decimal("0.945"))
    ok = recalc == d2(total)
    if not ok:
        bad += 1
    rows.append([road, gf, tax, d2(a), d2(m), d2(o), d2(total), recalc, d2(recalc - d2(total)),
                 "闭合" if ok else "不闭合"])
    print("%-12s gf=%12s tax=%13s recalc=%14s total=%14s %s"
          % (road, gf, tax, recalc, total, "OK" if ok else "✗"))

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["road", "v1_规费", "v1_税金", "v1_分部分项", "v1_措施(二+三)", "v1_其他",
                "v1_total(库内)", "复算(Σ×0.945)", "差额", "判定", "判据", "易错点"])
    for r in rows:
        w.writerow(r + [
            "v1_total =（一 分部分项 + 二 单价措施 + 三 总价措施 + 四 其他 + 五 规费 + 六 税金）× 0.945",
            "「三 总价措施」必须单列：漏它合盛路正好差 161,701.22×0.945≈15.28 万，"
            "会被误读成「0.945 用错」；二 单价措施多数本为空，不能拿它顶三",
        ])
print("\n写出 %s（%d 本，不闭合 %d）" % (OUT, len(rows), bad))
sys.exit(0 if bad == 0 else 1)
