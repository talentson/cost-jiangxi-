# -*- coding: utf-8 -*-
"""已获原件的控制价构成横向对比：合计 / 分部分项 / 措施 / 规费 / 税金 及占比。"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
OUT = os.path.join(BASE, "00_清单", "已获原件控制价对比.xlsx")

PAT = {"分部分项": r"分部分项工程量清单计价合计[^\d]{0,8}([\d,]+\.\d{2})",
       "措施项目": r"总价措施项目清单计价合计[^\d]{0,8}([\d,]+\.\d{2})",
       "规费": r"规费[^\d]{0,8}([\d,]+\.\d{2})",
       "税金": r"(?:增值税|税金)[^\d]{0,8}([\d,]+\.\d{2})",
       "人工费": r"定额人工费[^\d]{0,8}([\d,]+\.\d{2})",
       "机械费": r"定额机械费[^\d]{0,8}([\d,]+\.\d{2})",
       "合计": r"招标控制价[^\d]{0,20}([\d,]+\.?\d*)"}


def collect() -> list[dict]:
    rows = []
    # 1) OCR 后的 JSON
    for f in glob.glob(os.path.join(BASE, "03_解析", "*_OCR.json")):
        d = json.load(open(f, encoding="utf-8"))
        text = " ".join(" ".join(r) for p in d.get("pages", []) for r in p.get("rows", []))
        rec = {"工程": d.get("file", "")}
        for k, p in PAT.items():
            m = re.search(p, text)
            rec[k] = float(m.group(1).replace(",", "")) if m else None
        rec["来源"] = "扫描件 OCR"
        rows.append(rec)
    # 2) 文本层 PDF 的解析 xlsx（从 sheet 里抓合计行）
    for f in glob.glob(os.path.join(BASE, "03_解析", "*_解析.xlsx")):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(f, read_only=True)
            text = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    text.append(" ".join(str(c) for c in row if c is not None))
            wb.close()
            joined = " ".join(text)
        except Exception:
            continue
        rec = {"工程": os.path.basename(f).replace("_解析.xlsx", "")}
        for k, p in PAT.items():
            m = re.search(p, joined)
            val = float(m.group(1).replace(",", "")) if m else None
            if k == "合计" and val is not None and val < 1000:
                val = None          # 「合计 10.0」这类误命中
            rec[k] = val
        rec["来源"] = "文本层解析"
        rows.append(rec)
    # 优先用解析 xlsx 的「解析概况」里的控制价
    import glob as _g
    for x in _g.glob(os.path.join(BASE, "03_解析", "*_解析.xlsx")):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(x, read_only=True)
            if "解析概况" not in wb.sheetnames:
                wb.close()
                continue
            ws = wb["解析概况"]
            vals = list(ws.iter_rows(values_only=True))
            if len(vals) >= 3 and vals[2][3]:
                name = os.path.basename(x).replace("_解析.xlsx", "")
                for r in rows:
                    if r["工程"][:16] == name[:16] and not r.get("合计"):
                        r["合计"] = float(vals[2][3])
            wb.close()
        except Exception:
            continue
    rows = [r for r in rows if r.get("合计")]      # 丢弃无合计（空表）的记录
    # 同一工程只留信息最全的一条
    best: dict[str, dict] = {}
    for r in rows:
        k = str(r["工程"])[:14]
        cur = best.get(k)
        score = sum(1 for f in ("分部分项", "措施项目", "规费", "税金", "人工费") if r.get(f))
        if cur is None or score > sum(1 for f in ("分部分项", "措施项目", "规费", "税金", "人工费")
                                      if cur.get(f)):
            best[k] = r
    rows = list(best.values())
    for r in rows:
        tot = r.get("合计")
        if tot:
            for k in ("分部分项", "措施项目", "规费", "税金"):
                if r.get(k):
                    r[k + "占比%"] = round(r[k] / tot * 100, 2)
    return rows


def main() -> int:
    rows = collect()
    cols = ["工程", "合计", "分部分项", "分部分项占比%", "措施项目", "措施项目占比%",
            "规费", "规费占比%", "税金", "税金占比%", "人工费", "机械费", "来源"]
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "控制价构成对比", rows, cols)
    wb.save(OUT)
    print("对比 %d 份原件 → %s" % (len(rows), OUT))
    for r in rows:
        print("  %-28s 合计 %-12s 分部分项 %-11s 税金 %s"
              % (str(r["工程"])[:26], r.get("合计"), r.get("分部分项"), r.get("税金")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
