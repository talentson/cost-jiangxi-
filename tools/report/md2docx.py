# -*- coding: utf-8 -*-
"""把交付用 Markdown 转成 docx（宋体 10.5pt，表格 Table Grid）。

用法：
    python tools\\report\\md2docx.py <src.md> <dst.docx>

说明：原 `_tmp\\md2docx.py` 是硬编码单文件的一次性脚本，这里改成通用版，
保留同样的排版权（# 居中 16pt、## 12pt 加粗、表格 Table Grid、金额列右对齐）。
"""
import os
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt


def _is_numberish(v):
    t = v.replace(",", "").replace(".", "").replace("-", "").replace("%", "").replace("+", "")
    return t.isdigit()


def convert(src, dst):
    lines = open(src, encoding="utf-8").read().splitlines()
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "宋体"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    state = {"rows": [], "in_table": False}

    def flush_table():
        rows, state["rows"], state["in_table"] = state["rows"], [], False
        if not rows:
            return
        header, body = rows[0], rows[1:]
        ncol = len(header)
        t = doc.add_table(rows=1, cols=ncol)
        t.style = "Table Grid"
        for i, c in enumerate(header):
            cell = t.rows[0].cells[i]
            cell.text = ""
            r = cell.paragraphs[0].add_run(c)
            r.bold = True
            r.font.size = Pt(9)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for row in body:
            cells = t.add_row().cells
            for i in range(ncol):
                v = row[i] if i < len(row) else ""
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run(v)
                run.font.size = Pt(9)
                if _is_numberish(v):
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph()

    for ln in lines:
        s = ln.rstrip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            state["rows"].append(cells)
            state["in_table"] = True
            continue
        if state["in_table"]:
            flush_table()
        if not s.strip():
            continue
        if s.startswith("# "):
            p = doc.add_paragraph()
            r = p.add_run(s[2:])
            r.bold = True
            r.font.size = Pt(16)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif s.startswith("## "):
            p = doc.add_paragraph()
            r = p.add_run(s[3:])
            r.bold = True
            r.font.size = Pt(12)
        elif s.startswith("### "):
            p = doc.add_paragraph()
            r = p.add_run(s[4:])
            r.bold = True
            r.font.size = Pt(11)
        elif s.startswith(">"):
            content = s.lstrip(">").strip()
            if not content:
                continue
            if content.startswith("#"):
                lvl = len(content) - len(content.lstrip("#"))
                p = doc.add_paragraph()
                r = p.add_run(content[lvl:].strip())
                r.bold = True
                r.font.size = Pt(16 if lvl == 1 else (12 if lvl == 2 else 11))
            else:
                p = doc.add_paragraph()
                r = p.add_run(content.replace("**", ""))
                r.italic = True
                r.font.size = Pt(10.5)
        elif s.startswith("- "):
            p = doc.add_paragraph(s[2:].replace("**", ""), style="List Bullet")
            for run in p.runs:
                run.font.size = Pt(10.5)
        else:
            p = doc.add_paragraph(s.replace("**", ""))
            for run in p.runs:
                run.font.size = Pt(10.5)
    if state["in_table"]:
        flush_table()
    doc.save(dst)
    return os.path.getsize(dst)


def main(argv):
    if len(argv) < 3:
        print("用法: python tools\\report\\md2docx.py <src.md> <dst.docx>")
        return 2
    src, dst = argv[1], argv[2]
    if not os.path.isfile(src):
        print("源文件不存在: %s" % src)
        return 2
    size = convert(src, dst)
    print("落盘: %s (%d B)" % (dst, size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
