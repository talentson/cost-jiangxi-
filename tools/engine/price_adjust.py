# -*- coding: utf-8 -*-
"""信息价调价：工程人材机 ↔ 指定期数信息价，出调价建议表（只读建议，不回写定额库）。

红线：
- 只取 usable=1 的信息价；未匹配的写「未匹配·待询价」，不进差额合计；
- 价格差异仅作建议，落地需人工确认（沿用材料价口径：无价不进合计）。
"""
from __future__ import annotations

import datetime
import os

from tools.engine import info_price as ip

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))


def plan(resources: list[dict], *, period: str = "", city: str = "", limit: int = 300) -> dict:
    rows, matched, delta = [], 0, 0.0
    for it in resources[:limit]:
        name = it.get("name") or ""
        hit = ip.latest(name, it.get("spec", "") or "", it.get("unit", "") or "", city)
        if period:
            alt = ip.search(name, it.get("spec", "") or "", city, period, limit=1)
            if alt.get("items"):
                hit = alt["items"][0]
        if not hit:
            rows.append({"name": name, "unit": it.get("unit"), "qty": it.get("qty"),
                         "old": it.get("price"), "new": None, "diff": None,
                         "period": "", "city": "", "note": "未匹配·待询价"})
            continue
        matched += 1
        try:
            old = float(it.get("price") or 0)
            new = float(hit.get("price") or 0)
            d = round((new - old) * float(it.get("qty") or 0), 2)
            delta += d
            rows.append({"name": name, "unit": it.get("unit"), "qty": it.get("qty"),
                         "old": old, "new": new, "diff": d,
                         "period": hit.get("period"), "city": hit.get("city"), "note": "已匹配"})
        except (TypeError, ValueError):
            rows.append({"name": name, "unit": it.get("unit"), "qty": it.get("qty"),
                         "old": it.get("price"), "new": hit.get("price"), "diff": None,
                         "period": hit.get("period"), "city": hit.get("city"), "note": "数值异常"})
    return {"rows": rows, "matched": matched, "total": len(rows),
            "delta_amount": round(delta, 2),
            "note": "差额=Σ(信息价−原价)×数量；未匹配行不进合计"}


def write_xlsx(pid: str, rows: list[dict], out_path: str, *, title_note: str = "") -> str:
    from openpyxl import Workbook
    from tools.reports.layout import apply_sheet_layout
    wb = Workbook()
    ws = wb.active
    ws.title = "调价建议表"
    ws.append(["材料价调价建议表"])
    ws.append(["名称", "单位", "数量", "原单价", "信息价", "差额", "期数", "城市", "判定"])
    for r in rows:
        ws.append([r["name"], r["unit"] or "", r.get("qty") or "", r.get("old") or "",
                   r.get("new") if r.get("new") is not None else "",
                   r.get("diff") if r.get("diff") is not None else "",
                   r.get("period") or "", r.get("city") or "", r.get("note") or ""])
    apply_sheet_layout(ws, title="材料价调价建议表", header_row=2,
                       footer=title_note or pid, landscape=True)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    wb.save(out_path)
    return out_path
