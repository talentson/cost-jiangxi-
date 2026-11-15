# -*- coding: utf-8 -*-
"""双口径报表「版式可见性」门禁：ODS 里写着的每段文字，必须完整出现在导出的 PDF 里。

为什么需要它：`verify_caliber.py` 的表头与金额断言是从 ODS 源里读的，
单元格被列宽截断时 ODS 文本完整、PDF 只剩半句，判据照样 PASS。
实测：`表-11_2024.pdf` 的合计标签「总价措施费合计（2024 四项口径·待核实）」
在 PDF 里只剩到「…待核实」，末尾「）」被裁掉——属版式缺陷，不是数字错。

做法（件对件，不重跑生成）：读 ODS 的 content.xml 取每个文本单元格的原文，
逐段去 PDF 正文里找（去所有空白，中文无空格可直接合并）；找不到即「被裁剪」。
数值单元格不判（有千分位与舍入，与源值字符串不同）。

边界（如实标注）：这是**文字可见性**判据，不是像素级排版比对；
抓得到截断/丢字，抓不到列宽不匀、字号不统一、跨页断表这类观感问题。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\verify_layout.py
退出码 0=PASS 1=FAIL 2=缺文件
"""

import html
import io
import json
import os
import re
import sys
import zipfile

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import caliber_profile as CP  # noqa: E402  纯数据模块，不依赖 UNO

ROOT = os.path.join(WS, "out", "reports", "caliber")
OUT = os.path.join(WS, "out", "reports", "版式可见性门禁.json")
OK, BAD, DETAIL = [], [], []

CELL_RE = re.compile(r"<table:table-cell\b([^>]*)>(.*?)</table:table-cell>", re.S)
P_RE = re.compile(r"<text:p\b[^>]*>(.*?)</text:p>", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-58s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def flat(text):
    return re.sub(r"\s+", "", text)


def ods_text_cells(path):
    """返回 ODS 里所有**文本**单元格的原文（跳过数值/金额/百分比单元格）。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "replace")
    out = []
    for attrs, body in CELL_RE.findall(xml):
        if 'office:value-type="float"' in attrs or 'office:value-type="currency"' in attrs \
                or 'office:value-type="percentage"' in attrs or "office:value=" in attrs:
            continue
        txt = "".join(P_RE.findall(body))
        txt = html.unescape(TAG_RE.sub("", txt)).strip()
        if txt and not txt.isdigit():
            out.append(txt)
    return out


def main():
    if not os.path.isdir(ROOT):
        print("MISSING %s" % ROOT)
        return 2
    tables = 0
    texts = 0
    for cal in ("2013", "2024"):
        for key, _n, _s, _ls in CP.TABLES:
            ods = os.path.join(ROOT, cal, "%s_%s.ods" % (key, cal))
            pdf = os.path.join(ROOT, cal, "%s_%s.pdf" % (key, cal))
            if not (os.path.exists(ods) and os.path.exists(pdf)):
                chk("%s %-5s ODS/PDF 成对存在" % (cal, key), False, "%s | %s" % (ods, pdf))
                continue
            tables += 1
            doc = pymupdf.open(pdf)
            text = flat("".join(p.get_text() for p in doc))
            doc.close()
            cells = ods_text_cells(ods)
            texts += len(cells)
            miss = [c for c in cells if flat(c) not in text]
            chk("%s %-5s 文本单元格 %3d 处全可见" % (cal, key, len(cells)),
                not miss, "被裁=%s" % [m[:26] for m in miss[:4]])
            for m in miss:
                DETAIL.append({"caliber": cal, "table": key, "text": m})
    res = {"tables": tables, "texts": texts, "pass": len(OK), "fail": len(BAD),
           "results": "PASS" if not BAD else "FAIL", "truncated": DETAIL,
           "边界": "文字可见性判据，非像素级排版比对；不判列宽匀齐、字号、跨页断表",
           "复现": "python tools\\reports\\verify_layout.py"}
    io.open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
    print("LAYOUT_VERIFY_RESULT=%s 表 %d 份 / 文本单元格 %d 处 / 失败 %d 处"
          % (res["results"], tables, texts, len(BAD)))
    print("落盘：%s" % OUT)
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
