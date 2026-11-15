# -*- coding: utf-8 -*-
"""回读校验：用 openpyxl 打开导出的 xlsx，核对填数与数值类型。

用法（必须用带 openpyxl 的解释器：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\libreoffice\\verify_outputs.py
"""

import os
import sys

from openpyxl import load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(HERE, "out", "单位工程汇总表.xlsx")

EXPECT = {
    "B2": "江西某市政道路改造工程（PoC 合成样例）",
    "B3": "一标段",
    "D3": "市政工程",
    "B4": "2026-11-07",
    "D7": 280200.0,
    "D8": 38000.0,
    "D9": 12000.0,
    "D10": 21000.0,
    "D11": 31608.0,
    "D12": 382808.0,
}
EXPECT_DETAIL = [
    ["040101001001", 1200, 35.0, 42000.0],
    ["040202003001", 1200, 88.5, 106200.0],
    ["040203004001", 1200, 96.5, 115800.0],
    ["040204004001", 600, 12.0, 7200.0],
    ["040101002001", 500, 18.0, 9000.0],
]


def verify_pdf():
    """PDF：页数、文字是否落进页面、逐页渲染 PNG 供肉眼核对。"""
    path = os.path.join(HERE, "out", "单位工程汇总表.pdf")
    try:
        import pymupdf  # 1.24+ 新名；旧版为 fitz
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            print("PDF=skipped(pymupdf 不可用)")
            return 0
    doc = pymupdf.open(path)
    print("PDF_PAGES=%d size=%d" % (doc.page_count, os.path.getsize(path)))
    preview_dir = os.path.join(HERE, "out", "preview")
    os.makedirs(preview_dir, exist_ok=True)
    bad = 0
    for i, page in enumerate(doc):
        text = page.get_text().replace("\n", " | ")
        print("PDF_PAGE%d_TEXT=%s" % (i + 1, text[:300]))
        png = os.path.join(preview_dir, "page%d.png" % (i + 1))
        page.get_pixmap(dpi=110).save(png)
        print("PDF_PAGE%d_PNG=%s" % (i + 1, png))
        # 关键金额必须出现在文本层里
        for needle in ("280,200.00", "382,808.00"):
            if i == 0 and needle not in page.get_text():
                print("PDF_MISSING %s" % needle)
                bad += 1
    for side in ("标段", "专业", "编制日期"):
        if side not in doc[0].get_text():
            print("PDF_MISSING_LABEL %s" % side)
            bad += 1
    return bad


def main():
    wb = load_workbook(XLSX, data_only=True)
    print("SHEETS=%s" % ",".join(wb.sheetnames))
    ws = wb["汇总表"]
    bad = 0
    for addr, want in EXPECT.items():
        got = ws[addr].value
        ok = (got == want)
        if not ok:
            bad += 1
        print("CELL %-4s got=%r want=%r %s" % (addr, got, want, "PASS" if ok else "FAIL"))
    print("TITLE=%r" % (ws["A1"].value,))
    print("NOTE=%r" % (ws["A13"].value,))
    print("GENTIME=%r" % (ws["A14"].value,))

    mx = wb["清单明细"]
    print("MERGED=%s" % (sorted(str(r) for r in mx.merged_cells.ranges),))
    total = 0.0
    for i, (code, qty, price, amt) in enumerate(EXPECT_DETAIL):
        r = 4 + i
        row = [mx.cell(row=r, column=c).value for c in range(1, 8)]
        total += row[6]
        ok = (row[1] == code and row[4] == qty and row[5] == price
              and row[6] == amt)
        if not ok:
            bad += 1
        print("ROW%d %s %s" % (r, row, "PASS" if ok else "FAIL"))
    g9 = mx["G9"].value
    print("DETAIL_TOTAL=%.2f G9=%r %s"
          % (total, g9, "PASS" if abs(total - g9) < 0.005 else "FAIL"))
    if abs(total - g9) >= 0.005:
        bad += 1
    bad += verify_pdf()
    print("RESULT=%s failures=%d" % ("PASS" if bad == 0 else "FAIL", bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
