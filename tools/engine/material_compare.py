# -*- coding: utf-8 -*-
"""材料三方对比：控制价里的「定额价 vs 市场价」× 省信息价库最新价。

数据源：00_清单/分部分项清单明细.xlsx 的两张分析表 + out/信息价/info_price.sqlite
"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
SRC = os.path.join(BASE, "00_清单", "分部分项清单明细.xlsx")
OUT = os.path.join(BASE, "00_清单", "材料价格三方对比.xlsx")


def main() -> int:
    import importlib.util
    import openpyxl
    spec = importlib.util.spec_from_file_location(
        "ip", os.path.join(os.path.dirname(os.path.abspath(__file__)), "info_price.py"))
    ip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ip)

    wb = openpyxl.load_workbook(SRC, read_only=True)
    rows = []
    for name in ("综合单价分析", "文本流单价分析"):
        if name not in wb.sheetnames:
            continue
        data = list(wb[name].iter_rows(values_only=True))
        hdr = [str(c or "") for c in data[1]] if len(data) > 1 else []
        for r in data[2:]:
            d = dict(zip(hdr, r))
            nm = str(d.get("名称") or "").strip()
            if not nm or len(nm) < 2:
                continue
            rows.append({"工程": d.get("工程"), "名称": nm[:20], "单位": d.get("单位"),
                         "数量": d.get("数量"), "定额价": d.get("定额价"),
                         "市场价": d.get("市场价")})
    wb.close()

    # 信息价全量名称（用于模糊匹配，提升命中率）
    import sqlite3 as _sq
    sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
    try:
        from rapidfuzz import fuzz, process
    except Exception:
        fuzz = None
    price_names, price_rows = [], {}
    ipdb = ip.DB
    if os.path.isfile(ipdb):
        con = _sq.connect(f"file:{ipdb}?mode=ro", uri=True)
        for nm, unit, price, period, city in con.execute(
                "SELECT name, ifnull(unit,''), price, period, city FROM info_price "
                "WHERE ifnull(usable,0)=1 AND price>0 GROUP BY name, unit"):
            price_names.append(nm)
            price_rows[(nm, unit)] = (price, period, city)
        con.close()

    out, matched = [], 0
    seen = set()
    for r in rows:
        key = (r["名称"], r["单位"])
        if key in seen:
            continue
        seen.add(key)
        hit = ip.latest(r["名称"], unit=(r["单位"] or ""))
        if not hit and fuzz and price_names:
            cand = process.extractOne(r["名称"], price_names, scorer=fuzz.token_set_ratio)
            if cand and cand[1] >= 80:
                nm2 = cand[0]
                pick = (nm2, r["单位"] or "")
                unit2 = r["单位"] or ""
                v = price_rows.get(pick)
                if not v:
                    for (n2, u2), x in price_rows.items():
                        if n2 == nm2:
                            v, unit2 = x, u2
                            break
                if v:
                    hit = {"price": v[0], "period": v[1], "city": v[2],
                           "name": nm2, "unit": unit2, "fuzzy": True}
        info_price = hit["price"] if hit else None
        # 单位归一：t↔kg、m3↔L 等常见错配按量纲换算
        if info_price and hit:
            iu = str(hit.get("unit") or "").strip().lower()
            ru = str(r.get("单位") or "").strip().lower()
            if iu in ("t", "吨") and ru in ("kg", "千克"):
                info_price = round(float(info_price) / 1000, 4)
            elif iu in ("kg", "千克") and ru in ("t", "吨"):
                info_price = round(float(info_price) * 1000, 2)
        if info_price:
            matched += 1
        out.append({**r, "信息价": info_price,
                    "信息价期数": hit["period"] if hit else "",
                    "信息价城市": hit["city"] if hit else "",
                    "市场价vs信息价%": (round((float(r["市场价"]) - float(info_price))
                                              / float(info_price) * 100, 2)
                                        if (info_price and r["市场价"]) else None),
                    "定额价vs信息价%": (round((float(r["定额价"]) - float(info_price))
                                              / float(info_price) * 100, 2)
                                        if (info_price and r["定额价"]) else None)})
    out.sort(key=lambda x: -(abs(x["市场价vs信息价%"] or 0)))
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb2 = Workbook()
    wb2.remove(wb2.active)
    _sheet(wb2, "材料三方对比", out,
           ["工程", "名称", "单位", "数量", "定额价", "市场价", "信息价", "信息价期数",
            "信息价城市", "市场价vs信息价%", "定额价vs信息价%"])
    wb2.save(OUT)
    print("材料 %d 种｜匹配信息价 %d（%.0f%%）→ %s"
          % (len(out), matched, 100.0 * matched / max(len(out), 1), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
