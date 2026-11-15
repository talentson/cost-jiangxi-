# -*- coding: utf-8 -*-
"""把 CHM 解包出来的 GB2312/GBK HTML 转成可读 UTF-8 文本（保留表格行列结构）。

输入：D:\\dsh\\计价软件\\standards\\chm_qd\\*.htm(l) 以及 chm17 下的说明文件
输出：out\\standards_txt\\<同名>.txt

表格行用「 | 」分隔单元，跨行单元格会重复出现在其所在行，便于肉眼对齐。
"""
import os
import re
import sys
from html.parser import HTMLParser

SRC_DIRS = [
    r"D:\dsh\计价软件\standards\chm_qd",
    r"D:\dsh\计价软件\standards\chm17",
]
OUT = r"D:\dsh\计价软件\out\standards_txt"

BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "table"}


class TableText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.cell = None
        self.row = []
        self.in_td = False

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.in_td = True
            self.cell = []
        elif tag == "tr":
            self.row = []
        elif tag in BLOCK and self.out and not self.out[-1].endswith("\n"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.in_td = False
            text = re.sub(r"\s+", " ", "".join(self.cell or [])).strip()
            self.row.append(text)
        elif tag == "tr":
            if self.row:
                self.out.append(" | ".join(self.row) + "\n")
            self.row = []
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_td:
            self.cell.append(data)
        else:
            t = re.sub(r"\s+", " ", data)
            if t.strip():
                self.out.append(t)

    def text(self):
        s = "".join(self.out)
        s = re.sub(r"[ \t]+\n", "\n", s)
        s = re.sub(r"\n{3,}", "\n\n", s)
        return s.strip()


def decode(raw):
    for enc in ("gb18030", "utf-8", "utf-16"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("gb18030", "replace")


def conv(path, rel):
    raw = open(path, "rb").read()
    html = decode(raw)
    html = re.sub(r"(?is)<(script|style).*?</\1>", "", html)
    p = TableText()
    p.feed(html)
    text = p.text()
    dst = os.path.join(OUT, rel.replace("\\", "__") + ".txt")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "w", encoding="utf-8").write(text)
    return dst, len(text)


def main():
    os.makedirs(OUT, exist_ok=True)
    n = 0
    for src in SRC_DIRS:
        if not os.path.isdir(src):
            continue
        for root, _dirs, files in os.walk(src):
            for name in files:
                if not name.lower().endswith((".htm", ".html")):
                    continue
                path = os.path.join(root, name)
                rel = os.path.relpath(path, src)
                dst, size = conv(path, rel)
                print("OK %7d  %s -> %s" % (size, os.path.basename(path), dst))
                n += 1
    print("CONVERTED=%d OUT=%s" % (n, OUT))


if __name__ == "__main__":
    sys.exit(main())
