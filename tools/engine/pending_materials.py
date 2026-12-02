# -*- coding: utf-8 -*-
"""待询价材料清单：把价差算不出来的材料按出现频次导出，供人工询价填价。

只读分析。输出 xlsx 与 CSV，含：材料名、单位、涉及子目数、定额基准价区间、建议询价方式。
"""
from __future__ import annotations

import collections
import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
QDB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "待询价材料清单.xlsx")


def _pdt():
    sp = importlib.util.spec_from_file_location("pdt", os.path.join(HERE, "price_diff_table.py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def collect(limit_codes: int = 300) -> dict:
    pdt = _pdt()
    con = sqlite3.connect(f"file:{QDB}?mode=ro", uri=True)
    try:
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' "
            "AND 类别='2' LIMIT ?", (limit_codes,))]
    finally:
        con.close()
    r = pdt.build_diff(codes)
    agg = collections.defaultdict(lambda: {"子目": set(), "价格": [], "单位": ""})
    for x in r["明细"]:
        if x.get("价差金额") is not None:
            continue
        key = (x["材料"], x["单位"])
        agg[key]["子目"].add(x["子目编号"])
        agg[key]["价格"].append(x["定额基准价"])
        agg[key]["单位"] = x["单位"]
    rows = []
    for (name, unit), v in agg.items():
        ps = v["价格"]
        rows.append({"材料": name, "单位": unit,
                     "涉及子目数": len(v["子目"]),
                     "定额基准价低": round(min(ps), 2) if ps else 0,
                     "定额基准价高": round(max(ps), 2) if ps else 0,
                     "建议": _advice(name)})
    rows.sort(key=lambda x: (-x["涉及子目数"], x["材料"]))
    return {"抽样子目": len(codes), "待询价材料种数": len(rows), "明细": rows,
            "价差明细行": len(r["明细"]), "可调整行": r["可调整行"]}


def _advice(name: str) -> str:
    n = str(name)
    if any(k in n for k in ("其他材料费", "补差", "其他")):
        return "不单独询价（按费率或系数计）"
    if any(k in n for k in ("水", "电", "风", "气")):
        return "按当地公用事业价或信息价基础材料表"
    if any(k in n for k in ("焊条", "螺栓", "铁丝", "垫铁", "纱布", "砂纸")):
        return "辅材，可按主材价百分比或市场批量价"
    if any(k in n for k in ("砖", "瓦", "砂", "石", "水泥", "砂浆", "混凝土")):
        return "建材市场/搅拌站询价（地方信息价可能缺）"
    return "市场询价或供应商报价"


def export(result: dict, path: str = OUT) -> str:
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "待询价材料", result["明细"],
           ["材料", "单位", "涉及子目数", "定额基准价低", "定额基准价高", "建议"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


def main() -> int:
    r = collect()
    p = export(r)
    print("抽样 %d 子目｜价差明细 %d 行｜可调整 %d｜待询价材料 %d 种"
          % (r["抽样子目"], r["价差明细行"], r["可调整行"], r["待询价材料种数"]))
    for x in r["明细"][:12]:
        print("   %-20s %-5s 子目%3d  基准 %8.2f~%-8.2f %s"
              % (str(x["材料"])[:18], x["单位"], x["涉及子目数"],
                 x["定额基准价低"], x["定额基准价高"], x["建议"][:22]))
    print("   →", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
