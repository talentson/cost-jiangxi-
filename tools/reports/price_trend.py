# -*- coding: utf-8 -*-
"""材料价格走势报表：单材料时序（含指数）+ 城市涨跌幅榜，A4 排版。

数据源：out/信息价/info_price.sqlite（OCR，仅 usable=1）。
"""
from __future__ import annotations

import datetime
import os

from openpyxl import Workbook

from tools.engine import info_price as ip
from tools.reports.layout import apply_sheet_layout


def build(out_path: str, *, name: str, spec: str = "", unit: str = "", city: str = "",
          movers_city: str = "", movers_limit: int = 20) -> str:
    wb = Workbook()
    s = ip.series(name, spec, unit, city, limit=120)
    ws = wb.active
    ws.title = "价格走势"
    ws.append(["材料价格走势表"])
    ws.append(["期数", "城市", "名称", "规格", "单位", "价格", "指数(首期=100)", "环比%"])
    for r in s["items"]:
        ws.append([r["period"], r["city"], r["name"], r.get("spec") or "", r.get("unit") or "",
                   r["price"], r.get("index"), r.get("mom_pct")])
    apply_sheet_layout(ws, title="材料价格走势表", header_row=2, landscape=True,
                       footer="%s %s 累计 %.2f%%" % (name, city or "全省", s.get("total_pct") or 0))

    m = ip.movers(movers_city or city, limit=movers_limit)
    ws2 = wb.create_sheet("涨跌幅榜")
    ws2.append(["材料价格涨跌幅榜"])
    ws2.append(["名称", "规格", "单位", "城市", "首期", "首期价", "末期", "末期价", "涨跌幅%", "样本数"])
    for r in m["up"]:
        ws2.append([r["name"], r["spec"], r["unit"], r["city"], r["from_period"], r["from_price"],
                    r["to_period"], r["to_price"], r["pct"], r["samples"]])
    apply_sheet_layout(ws2, title="材料价格涨跌幅榜", header_row=2, landscape=True,
                       footer="%s 共 %d 种可比材料" % (movers_city or city or "全省", m["total"]))

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    wb.save(out_path)
    return out_path
