# -*- coding: utf-8 -*-
"""单方造价指标：从台账/主表提取建筑面积或长度，算 元/㎡、万元/km。

数据来源：备注、资料类型、项目名称里的「xxxxx㎡ / xxxm / xxx公里」。
口径：只在面积/长度可信（>=50㎡ 或 >=0.1km）且金额 >= 10 万时计算，避免噪声。
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
DATA = os.path.join(BASE, "data.jsonl")
ENR = os.path.join(BASE, "02_官方抓取", "enriched.jsonl")
OUT = os.path.join(BASE, "00_清单", "单方造价指标.xlsx")

AREA = re.compile(r"(\d[\d,\.]*)\s*(?:㎡|m2|平方米)")
LEN_M = re.compile(r"(\d[\d,\.]*)\s*(?:米|m)(?!\d)")
LEN_KM = re.compile(r"(\d[\d,\.]*)\s*(?:公里|km)")


def _num(s: str) -> float:
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return 0.0


def extract(text: str) -> tuple[float, float]:
    area = length = 0.0
    m = AREA.search(text or "")
    if m:
        area = _num(m.group(1))
    m = LEN_KM.search(text or "")
    if m:
        length = _num(m.group(1)) * 1000
    else:
        for m in LEN_M.finditer(text or ""):
            v = _num(m.group(1))
            if v > length and 50 <= v <= 200000:
                length = v
    return area, length


def main() -> int:
    rows = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    extra = {}
    if os.path.isfile(ENR):
        for l in open(ENR, encoding="utf-8"):
            try:
                r = json.loads(l)
            except json.JSONDecodeError:
                continue
            extra[r.get("链接")] = r
    out = []
    for r in rows:
        e = extra.get(r.get("链接"), {})
        text = " ".join(str(x or "") for x in (r.get("项目名称"), r.get("备注"),
                                               r.get("资料类型"), e.get("工程地址")))
        area, length = extract(text)
        # 优先用官方正文里解析出的面积/长度
        try:
            area = float(e.get("建筑面积") or 0) or area
            length = float(e.get("长度米") or 0) or length
        except (TypeError, ValueError):
            pass
        ctrl = _num(e.get("招标控制价") or r.get("招标控制价(元)"))
        win = _num(e.get("中标价") or r.get("中标价(元)"))
        amt = win or ctrl
        if not amt or amt < 100000:
            continue
        if area >= 50:
            out.append({"项目名称": r.get("项目名称"), "地区": r.get("地区"), "年份": r.get("年份"),
                        "类型": r.get("项目类型"), "指标类型": "元/㎡",
                        "规模": round(area, 2), "金额": round(amt, 2),
                        "指标值": round(amt / area, 2)})
        elif length >= 100:
            out.append({"项目名称": r.get("项目名称"), "地区": r.get("地区"), "年份": r.get("年份"),
                        "类型": r.get("项目类型"), "指标类型": "万元/km",
                        "规模": round(length, 1), "金额": round(amt, 2),
                        "指标值": round(amt / length * 1000 / 10000, 2)})
    # 汇总：按类型 × 指标类型
    import statistics as _st
    groups: dict[tuple, list] = {}
    for x in out:
        groups.setdefault((x["类型"], x["指标类型"]), []).append(x["指标值"])
    summary = [{"类型": k[0], "指标类型": k[1], "样本数": len(v),
                "最小": min(v), "中位": round(_st.median(v), 2), "最大": max(v)}
               for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "单方指标汇总", summary, ["类型", "指标类型", "样本数", "最小", "中位", "最大"])
    out.sort(key=lambda x: (x["指标类型"], -x["指标值"]))
    _sheet(wb, "单方指标明细", out,
           ["项目名称", "地区", "年份", "类型", "指标类型", "规模", "金额", "指标值"])
    wb.save(OUT)
    print("明细 %d 条，汇总 %d 组 → %s" % (len(out), len(summary), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
