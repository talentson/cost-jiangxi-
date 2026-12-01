# -*- coding: utf-8 -*-
"""校验 2017 消耗量重建质量：Σ(数量×单价) 与三费表的材料费/机械费对账。"""
from __future__ import annotations

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "2017消耗量重建校验.xlsx")


def main() -> int:
    import sqlite3
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    # 按单位分工：工日→人工费；台班→机械费；其余→材料费
    rows = con.execute("""
        SELECT c.定额编号, f.基价, f.人工费, f.材料费, f.机械费,
               SUM(CASE WHEN c.单位='工日' THEN c.数量*ifnull(c.单价,0) ELSE 0 END) AS calc_l,
               SUM(CASE WHEN c.单位='台班' THEN c.数量*ifnull(c.单价,0) ELSE 0 END) AS calc_m,
               SUM(CASE WHEN c.单位 NOT IN ('工日','台班') THEN c.数量*ifnull(c.单价,0) ELSE 0 END) AS calc_c
        FROM quota_consum_2017 c
        JOIN quota_2017_full f ON f.编号 = c.定额编号
        WHERE f.基价 > 0
        GROUP BY c.定额编号
    """).fetchall()
    detail, ok, bad = [], 0, 0
    for code, base, labor, mat, mech, cl, cm, cc in rows:
        if not base:
            continue
        d_l = round((cl or 0) - (labor or 0), 2)
        d_m = round((cm or 0) - (mech or 0), 2)
        d_c = round((cc or 0) - (mat or 0), 2)
        worst = max(abs(d_l), abs(d_m), abs(d_c))
        rel = worst / base if base else 0
        status = "一致" if rel <= 0.05 else ("偏差>5%" if rel <= 0.2 else "偏差>20%")
        ok += 1 if status == "一致" else 0
        bad += 1 if status != "一致" else 0
        detail.append({"定额编号": code, "基价": base, "人工费": labor, "重建人工": round(cl or 0, 2),
                       "材料费": mat, "重建材料": round(cc or 0, 2), "机械费": mech,
                       "重建机械": round(cm or 0, 2), "最大差额": worst,
                       "相对偏差%": round(rel * 100, 2), "判定": status})
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "逐条对账", detail,
           ["定额编号", "基价", "人工费", "重建人工", "材料费", "重建材料", "机械费",
            "重建机械", "最大差额", "相对偏差%", "判定"])
    wb.save(OUT)
    total = len(detail)
    print("可对账定额 %d 条｜一致 %d（%.0f%%）｜偏差>5%% %d → %s"
          % (total, ok, 100.0 * ok / max(total, 1), bad, OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
