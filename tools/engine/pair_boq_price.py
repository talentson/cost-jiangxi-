# -*- coding: utf-8 -*-
"""清单-单价配对：同一工程里，用有价的行去补无价的行（按项目编码），产出对照表。"""
from __future__ import annotations

import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
SRC = os.path.join(BASE, "00_清单", "分部分项清单明细.xlsx")
OUT = os.path.join(BASE, "00_清单", "清单单价对照表.xlsx")


def proj_key(name: str) -> str:
    n = re.sub(r"[\s（）()_\-—、，,。·]", "", str(name or ""))
    return n[:10]


def main() -> int:
    import openpyxl
    wb = openpyxl.load_workbook(SRC, read_only=True)
    rows = list(wb["全部清单明细"].iter_rows(values_only=True))
    # 并入文本流清单（列结构不同，先补齐到统一表头）
    if "文本流清单" in wb.sheetnames:
        base_header = [str(c or "") for c in rows[1]]
        extra = []
        for r in list(wb["文本流清单"].iter_rows(values_only=True))[2:]:
            d = dict(zip([str(c or "") for c in rows[1]], [""] * len(base_header)))
            r = list(r) + [None] * (6 - len(r))
            d.update({"工程": r[0], "页": r[1], "项目编码": r[2], "项目名称": r[3],
                      "单位": r[4], "工程量": r[5], "综合单价": None, "合价": None})
            extra.append([d.get(h, "") for h in base_header])
        rows = rows[:2] + rows[2:] + extra
    wb.close()
    if len(rows) < 3:
        print("清单明细为空，先跑 boq_detail.py")
        return 1
    header = [str(c or "") for c in rows[1]]
    idx = {h: i for i, h in enumerate(header)}
    data = [dict(zip(header, r)) for r in rows[2:] if r and r[idx["项目编码"]]]

    # 有价索引：编码 → 综合单价（取同工程优先，其次全局众数）
    price_by_code: dict[str, float] = {}
    global_price: dict[str, list] = {}
    for r in data:
        p = r.get("综合单价")
        code = str(r.get("项目编码"))
        if p:
            price_by_code.setdefault("%s|%s" % (proj_key(r.get("工程")), code), float(p))
            global_price.setdefault(code, []).append(float(p))
    import statistics as st
    global_med = {k: st.median(v) for k, v in global_price.items()}

    filled = 0
    out = []
    for r in data:
        rec = dict(r)
        if not rec.get("综合单价"):
            k = "%s|%s" % (proj_key(rec.get("工程")), str(rec.get("项目编码")))
            if k in price_by_code:
                rec["综合单价"] = price_by_code[k]
                rec["补价来源"] = "同工程同编码"
                filled += 1
            elif str(rec.get("项目编码")) in global_med:
                rec["综合单价"] = round(global_med[str(rec.get("项目编码"))], 2)
                rec["补价来源"] = "同编码中位数（跨工程）"
                filled += 1
            else:
                rec["补价来源"] = "无价"
        try:
            if rec.get("综合单价") and rec.get("工程量"):
                rec["合价"] = round(float(rec["综合单价"]) * float(rec["工程量"]), 2)
        except (TypeError, ValueError):
            pass
        out.append(rec)

    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    cols = ["工程", "页", "项目编码", "项目名称", "项目特征", "单位", "工程量",
            "综合单价", "合价", "补价来源"]
    wb2 = Workbook()
    wb2.remove(wb2.active)
    _sheet(wb2, "清单单价对照", out, cols)
    wb2.save(OUT)
    priced = sum(1 for r in out if r.get("综合单价"))
    print("清单 %d 行｜有价 %d（新增补价 %d）→ %s" % (len(out), priced, filled, OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
