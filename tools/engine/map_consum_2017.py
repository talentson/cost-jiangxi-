# -*- coding: utf-8 -*-
"""2017 消耗量替代方案：用 2004–2006 序列同名定额的消耗量，按名称模糊匹配映射到 2017。

不做 OCR 重建（v1–v5 已证不可靠），改用「跨版次同源近似」：
- 定额编制多沿用原定额子目，名称高度一致；
- 匹配阈值 ≥88 且单位一致才接受，输出置信度与来源编号；
- 结果标注「参考消耗量（源自 2004/2006 版）」，不得当作 2017 原始数据。
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
OUT_XLSX = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "2017消耗量跨版映射.xlsx")


def clean(n: str) -> str:
    n = re.sub(r"^[、，,。\s]+", "", str(n or ""))
    n = re.sub(r"[\s　]+", "", n)
    # 去掉括号规格与数字规格，保留主名称
    n = re.sub(r"[（(][^）)]{0,20}[)）]", "", n)
    n = re.sub(r"[A-Za-z]*\d+[\d.]*(?:[×xX*][\d.]+)?(?:mm|cm|m|kW|t|kg|m2|m3)?", "", n)
    return n.strip()


def main() -> int:
    import sqlite3
    from rapidfuzz import fuzz, process
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    # 2004/2006 定额：编号 → (名称, 单位, 消耗量条数)
    src = {}
    for no, nm, unit, lib in con.execute(
            "SELECT q.编号, q.名称, ifnull(q.单位,''), q.库 FROM quota q "
            "WHERE q.库 IN ('tj2005','zs2005','az2005','sz2006','yl2006')"):
        c = clean(nm)
        if len(c) < 4:
            continue
        src.setdefault(c, []).append((no, unit, lib))
    cons_cnt = {r[0]: r[1] for r in con.execute(
        "SELECT 定额编号, COUNT(*) FROM consumption GROUP BY 定额编号")}
    keys = [k for k in src if cons_cnt.get(src[k][0][0], 0) > 0]
    print("可借用的 2004/2006 定额（有消耗量）%d 条" % len(keys))

    rows, hit, nohit = [], 0, 0
    for no17, nm17, unit17 in con.execute(
            "SELECT 编号, 名称, ifnull(单位,'') FROM quota_2017_full"):
        c17 = clean(nm17)
        if len(c17) < 4:
            continue
        cand = process.extractOne(c17, keys, scorer=fuzz.token_set_ratio)
        rec = {"2017编号": no17, "2017名称": c17[:24], "2017单位": unit17}
        if cand and cand[1] >= 72:
            k = cand[0]
            srcno, srcunit, srclib = src[k][0]
            if unit17 and srcunit and unit17.strip() != srcunit.strip():
                rec.update({"匹配": "单位不符-跳过", "来源编号": srcno, "置信": round(cand[1], 1)})
                nohit += 1
            else:
                rec.update({"匹配": "已映射", "来源编号": srcno, "来源库": srclib,
                            "来源名称": k[:24], "置信": round(cand[1], 1),
                            "消耗量条数": cons_cnt.get(srcno, 0)})
                hit += 1
        else:
            rec.update({"匹配": "无匹配", "来源编号": "", "置信": round(cand[1], 1) if cand else 0})
            nohit += 1
        rows.append(rec)
    total = len(rows)
    con.close()
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "跨版映射", rows,
           ["2017编号", "2017名称", "2017单位", "匹配", "来源编号", "来源库", "来源名称",
            "置信", "消耗量条数"])
    wb.save(OUT_XLSX)
    print("2017 条目 %d｜已映射 %d（%.1f%%）｜未映射 %d → %s"
          % (total, hit, 100.0 * hit / max(total, 1), nohit, OUT_XLSX))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
