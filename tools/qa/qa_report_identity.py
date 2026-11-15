# -*- coding: utf-8 -*-
"""独立核 `真实审核报告_汇总.json` 的三条恒等式（Chief 要的「22.99 可机检」）。

判据（逐路）：
  ① 明细审减合计 − 分部分项审减 == 其中_单价措施审减
  ② 总造价审减 − 明细审减合计 == 措施规费税金差额
  ③ 有审减条数 + 零差异条数 == 源表清单条数
"""
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

P = os.path.join(r"D:\dsh\计价软件\out\reports\real_audit", "真实审核报告_汇总.json")
D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

d = json.load(open(P, encoding="utf-8"))
print("汇总 %d 条，生成时间 %s" % (len(d), os.path.getmtime(P)))
bad = 0
print("%-12s %10s %14s %14s %8s  %s" % ("road", "单价措施", "明细审减合计", "分部分项审减", "恒①", "恒②/③"))
for x in d:
    road = (x.get("road") or x.get("工程") or "?")
    a = x.get("其中_单价措施审减")
    b = x.get("明细审减合计")
    c = x.get("分部分项审减")
    t1 = x.get("总造价审减")
    t2 = x.get("措施规费税金差额")
    n1, n0, ns = x.get("有审减条数"), x.get("零差异条数"), x.get("源表清单条数")
    ok1 = (a is not None and b is not None and c is not None
           and D(Decimal(str(b)) - Decimal(str(c))) == D(a))
    ok2 = (t1 is not None and b is not None and t2 is not None
           and D(Decimal(str(t1)) - Decimal(str(b))) == D(t2))
    ok3 = (n1 is not None and n0 is not None and ns is not None and n1 + n0 == ns)
    if not (ok1 and ok2 and ok3):
        bad += 1
    print("%-12s %10s %14s %14s %8s  %s" % (road, a, b, c, "OK" if ok1 else "✗",
                                            "%s/%s" % ("OK" if ok2 else "✗", "OK" if ok3 else "✗")))
print("\n不符 %d/%d" % (bad, len(d)))
print("REPORT_IDENTITY=%s" % ("PASS" if bad == 0 else "FAIL"))
sys.exit(0 if bad == 0 else 1)
