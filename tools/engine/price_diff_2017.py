# -*- coding: utf-8 -*-
"""用 2017 消耗量 × 省信息价做材料价差实测：定额单价 vs 信息价，算价差幅度。"""
from __future__ import annotations

import glob
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
spec = importlib.util.spec_from_file_location("ip", os.path.join(HERE, "info_price.py"))
ip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ip)

ROOT = ip.ROOT
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "2017材料价差实测.xlsx")


def _fuzzy_index():
    """信息价全量名称索引（用于模糊匹配）。"""
    import sqlite3 as _sq
    sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
    from rapidfuzz import process, fuzz
    names, price = [], {}
    if not os.path.isfile(ip.DB):
        return None, None, None
    con = _sq.connect(f"file:{ip.DB}?mode=ro", uri=True)
    for nm, unit, pr, period in con.execute(
            "SELECT name, ifnull(unit,''), price, period FROM info_price "
            "WHERE ifnull(usable,0)=1 AND price>0 GROUP BY name, unit"):
        names.append(nm)
        price[(nm, unit)] = (pr, period)
    con.close()
    return names, price, (process, fuzz)


def main(limit: int = 400) -> int:
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT 子目编号, 子目名称, 人材机名称, 人材机单位, 单价, SUM(消耗量)
        FROM quota_consum_full
        WHERE 册 LIKE '%2017%' AND 类别='2' AND 单价 > 0
        GROUP BY 人材机名称, 人材机单位, 单价
        ORDER BY SUM(消耗量) DESC LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    names, price_idx, fz = _fuzzy_index()
    out, hit = [], 0
    for code, sname, mname, unit, price, qty in rows:
        h = ip.latest(mname, unit=unit or "")
        if not h and names:
            process, fuzz = fz
            cand = process.extractOne(mname, names, scorer=fuzz.token_set_ratio)
            if cand and cand[1] >= 80:
                v = price_idx.get((cand[0], unit or "")) or next(
                    (x for (n2, _u), x in price_idx.items() if n2 == cand[0]), None)
                if v:
                    h = {"price": v[0], "period": v[1], "unit": unit}
        if not h:
            out.append({"材料": mname, "单位": unit, "定额单价": price, "信息价": None,
                        "价差%": None, "累计用量": round(qty or 0, 3), "期数": "", "备注": "未匹配"})
            continue
        hit += 1
        ip_price = float(h["price"])
        iu = str(h.get("unit") or "").strip().lower()
        ru = str(unit or "").strip().lower()
        # 单位归一；无法换算的直接判「单位不符」，不参与价差
        if iu == ru or not iu or not ru:
            pass
        elif iu in ("t", "吨") and ru in ("kg", "千克"):
            ip_price /= 1000
        elif iu in ("kg", "千克") and ru in ("t", "吨"):
            ip_price *= 1000
        elif iu in ("m3", "m³") and ru in ("m3", "m³"):
            pass
        else:
            out.append({"材料": mname, "单位": unit, "定额单价": price,
                        "信息价": round(ip_price, 4), "价差%": None,
                        "累计用量": round(qty or 0, 3), "期数": h.get("period", ""),
                        "备注": "单位不符(%s≠%s)" % (ru, iu)})
            continue
        diff = round((ip_price - price) / price * 100, 2) if price else None
        if diff is not None and abs(diff) > 300:
            diff = None      # 超过 3 倍视为口径异常，不参与统计
            note = "价差异常(>300%)，疑单位/规格错配"
        else:
            note = "已匹配"
        out.append({"材料": mname, "单位": unit, "定额单价": price, "信息价": round(ip_price, 4),
                    "价差%": diff, "累计用量": round(qty or 0, 3), "期数": h.get("period", ""),
                    "备注": note})
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "2017材料价差", out,
           ["材料", "单位", "定额单价", "信息价", "价差%", "累计用量", "期数", "备注"])
    wb.save(OUT)
    print("材料 %d 种｜匹配信息价 %d（%.0f%%）→ %s"
          % (len(out), hit, 100.0 * hit / max(len(out), 1), OUT))
    big = [x for x in out if x["价差%"] is not None and abs(x["价差%"]) > 20]
    print("价差超 20%% 的材料 %d 种，前 5：" % len(big))
    for x in sorted(big, key=lambda y: -abs(y["价差%"]))[:5]:
        print("   %-18s 定额 %8.2f → 信息价 %8.2f（%+.1f%%）"
              % (x["材料"][:16], x["定额单价"], x["信息价"], x["价差%"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
