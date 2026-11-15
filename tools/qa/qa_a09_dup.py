# -*- coding: utf-8 -*-
"""A09 弱版：单文件内的「重复计取」分级机检（计价测试 2026-11-11）。

三级判据（只看一本书内部，不需要多份文件）
------------------------------------------
  L1 强（判 FAIL）：同一编码在同一本里出现多次 → 真重复行
  L2 中（判 FAIL）：名称＋单位＋单价＋**特征**＋**数量** 全同，仅编码不同
                    → 疑似同一部位被计两次（重复计取的核心特征）
  L3 弱（只统计，不判）：名称＋单位＋单价＋特征 同，但**数量不同**
                    → 多为按部位/桩号分段列项，属正常；不替人定性

用法：python tools\\qa\\qa_a09_dup.py
退出码：0 = 无 L1/L2；1 = 有 L1 或 L2；2 = 无工程库
"""

import os
import re
import sqlite3
import sys
from collections import defaultdict
from decimal import Decimal

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL = os.path.join(WS, "out", "projects", "real")
SUPP = re.compile(r"^\d{2}B\d{3}$")


def nn(s):
    return re.sub(r"\s+", "", str(s or ""))


def p2(v):
    return None if v is None else str(Decimal(str(v)).quantize(Decimal("0.01")))


def q3(v):
    return None if v is None else str(Decimal(str(v)).quantize(Decimal("0.001")))


def main():
    if not os.path.isdir(REAL):
        print("A09_RESULT=UNVERIFIED reason=无工程库目录")
        return 2
    tot = {"L1": 0, "L2": 0, "L3": 0, "supp": 0}
    for name in sorted(os.listdir(REAL)):
        db = os.path.join(REAL, name, "project.db")
        if not name.startswith("白改黑-") or not os.path.exists(db):
            continue
        road = name.split("-", 1)[1]
        c = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
        rows = c.execute("select code,name,unit,ref_price,feature,qty from boq_item").fetchall()
        c.close()

        cnt = defaultdict(int)
        for r in rows:
            cnt[r[0]] += 1
        L1 = [k for k, v in cnt.items() if v > 1]

        g2, g3 = defaultdict(list), defaultdict(list)
        for code, nm, unit, pr, ft, qty in rows:
            if pr is None:
                continue
            key3 = (nn(nm), str(unit or "").strip(), p2(pr), nn(ft))
            g3[key3].append((code, qty))
            if qty is not None:
                g2[key3 + (q3(qty),)].append(code)
        L2 = [(k, v) for k, v in g2.items() if len(v) > 1]
        L3 = [(k, v) for k, v in g3.items()
              if len({x[0] for x in v}) > 1 and len({q3(x[1]) for x in v}) > 1]
        supp = [k for k, v in L3 if any(SUPP.match(x[0]) for x in v)]

        tot["L1"] += len(L1)
        tot["L2"] += len(L2)
        tot["L3"] += len(L3)
        tot["supp"] += len(supp)
        flag = "FAIL" if (L1 or L2) else "PASS"
        print("%-12s 清单%3d  L1 %d / L2 %d / L3 %d（含补充码 %d）  %s"
              % (road, len(rows), len(L1), len(L2), len(L3), len(supp), flag))
        for k, v in L2[:3]:
            print("    ✗ L2 同特征同价同量仅编码不同：%s 量%s → %s" % (k[0][:16], k[4], v))
        for code in L1[:2]:
            print("    ✗ L1 编码重复：%s ×%d" % (code, cnt[code]))
        for k, v in L3[:2]:
            print("    · L3 同特征同价不同量（多为分段列项）：%s → %s"
                  % (k[0][:16], [x[0] for x in v]))

    print("\n合计 L1(同编码重复) %d；L2(同特征同价同量) %d；L3(同特征同价不同量) %d；L3 含补充码 %d"
          % (tot["L1"], tot["L2"], tot["L3"], tot["supp"]))
    print("A09_RESULT=%s" % ("FAIL" if (tot["L1"] or tot["L2"]) else "PASS"))
    print("说明：L3 不判 —— 同一特征同价但工程量不同，通常是按部位/桩号分段列项；"
          "真正的重复计取须跨合同清单/变更/签证/结算多份文件，属强版，本期不可判。")
    return 1 if (tot["L1"] or tot["L2"]) else 0


if __name__ == "__main__":
    sys.exit(main())
