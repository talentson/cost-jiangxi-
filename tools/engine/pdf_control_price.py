# -*- coding: utf-8 -*-
"""从控制价 PDF 抽取结构化表格：招标控制价汇总表 / 分部分项工程量清单 / 综合单价分析。

对扫描件（无文本层）自动标记 needs_ocr；对文本层 PDF 用 find_tables + 文本规则双通道。
产出：<工程名>_控制价解析.xlsx（多 sheet）。
"""
from __future__ import annotations

import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
OUTDIR = os.path.join(ROOT, "造价资料采集-江西", "03_解析")

KIND_RULES = [
    ("招标控制价汇总", ("汇总表", "分部分项工程量清单计价合计")),
    ("分部分项清单", ("项目编码", "项目名称", "工程量")),
    ("综合单价分析", ("定额编号", "单价", "合价")),
    ("人材机价差", ("人材机", "价差")),
]


def classify(header_text: str) -> str:
    for name, kws in KIND_RULES:
        if all(k in header_text for k in kws[:1]) and sum(k in header_text for k in kws) >= 1:
            return name
    return "其他表"


def extract(path: str) -> dict:
    doc = pymupdf.open(path)
    text = "\n".join(p.get_text() for p in doc)
    has_text = len(text.strip()) > 200
    out = {"file": os.path.basename(path), "pages": doc.page_count, "needs_ocr": not has_text,
           "total": None, "tables": []}
    m = re.search(r"招标控制价[\s\S]{0,40}?小写[\s\S]{0,12}?([\d,]+\.\d{2})", text)
    if not m:
        m = re.search(r"招标控制价[\s\S]{0,20}?[:：]\s*([\d,]+\.\d{2})", text)
    if m:
        out["total"] = float(m.group(1).replace(",", ""))
    if not has_text:
        doc.close()
        return out
    for page in doc:
        try:
            tabs = page.find_tables().tables
        except Exception:
            continue
        for tb in tabs:
            rows = tb.extract()
            if not rows or len(rows) < 2:
                continue
            header = " ".join(str(c) for c in rows[0] if c)
            out["tables"].append({"page": page.number + 1, "kind": classify(header),
                                  "rows": rows[:400]})
    doc.close()
    # 表格内金额：按行标签抓（清单类 PDF 金额只在单元格里）
    comp = {}
    LABELS = {"分部分项工程费合计": "分部分项", "措施项目费": "措施项目",
              "其他项目费": "其他项目", "规费": "规费", "税金": "税金", "合计": "合计",
              "分部分项工程量清单计价合计": "分部分项"}
    for t in out["tables"]:
        for r in t["rows"]:
            cells = [str(c or "").strip() for c in r]
            joined = " ".join(cells)
            for lab, key in LABELS.items():
                if lab in joined and key not in comp:
                    for c in cells:
                        m3 = re.match(r"^([\d,]+\.\d{2})$", c)
                        if m3:
                            comp[key] = float(m3.group(1).replace(",", ""))
                            break
    out["components"] = comp
    if not out["total"] and comp.get("合计"):
        out["total"] = comp["合计"]
    if not out["total"]:
        # 从表格里找「合计」或汇总表的最后金额
        for t in out["tables"]:
            for r in t["rows"]:
                cells = [str(c or "") for c in r]
                joined = " ".join(cells)
                if "合计" in joined or "总造价" in joined:
                    for c in cells:
                        m2 = re.match(r"^\s*([\d,]+\.\d{2})\s*$", c)
                        if m2:
                            v = float(m2.group(1).replace(",", ""))
                            out["total"] = max(out["total"] or 0, v)
    return out


def to_xlsx(info: dict, path: str) -> str:
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    meta = [{"文件": info["file"], "页数": info["pages"],
             "文本层": "无（需 OCR）" if info["needs_ocr"] else "有",
             "控制价(元)": info["total"], "识别表格数": len(info["tables"])}]
    _sheet(wb, "解析概况", meta, ["文件", "页数", "文本层", "控制价(元)", "识别表格数"])
    by_kind: dict[str, list] = {}
    for t in info["tables"]:
        by_kind.setdefault(t["kind"], []).append(t)
    for kind, tabs in by_kind.items():
        ws = wb.create_sheet(kind[:31])
        ws.append([kind])
        for t in tabs:
            ws.append(["第%d页" % t["page"]])
            for r in t["rows"]:
                ws.append([("" if c is None else str(c).strip()) for c in r])
        from openpyxl.styles import Alignment, Font
        for c in ws[1]:
            c.font = Font(name="宋体", size=12, bold=True)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.font = Font(name="宋体", size=9)
                c.alignment = Alignment(vertical="center", wrap_text=True)
    os.makedirs(OUTDIR, exist_ok=True)
    out = os.path.join(OUTDIR, os.path.splitext(info["file"])[0] + "_解析.xlsx")
    wb.save(out)
    return out


def main() -> int:
    root = os.path.join(ROOT, "造价资料采集-江西", "01_原始")
    files = []
    for base, _dirs, names in os.walk(root):
        for n in names:
            if n.lower().endswith(".pdf"):
                files.append(os.path.join(base, n))
    if not files:
        print("没有 PDF，先跑 fetch_attachments.py")
        return 1
    for f in files:
        info = extract(f)
        out = to_xlsx(info, f)
        print("%-52s 页%2d 表格%2d 控制价%-12s %s"
              % (info["file"][:50], info["pages"], len(info["tables"]),
                 info["total"] if info["total"] else "-",
                 "需OCR" if info["needs_ocr"] else "已解析 → " + os.path.basename(out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
