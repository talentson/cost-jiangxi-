# -*- coding: utf-8 -*-
"""把 Glodon 江西2017序列定额 目录里的明文费用文件转成 UTF-8 副本，供阅读与入库。

只读源目录；输出到 workspace\out\fee_plain\。
"""
import os
import re
import shutil

SRC = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额"
OUT = r"D:\dsh\计价软件\out\fee_plain"

TARGETS = [
    r"清单计价\费用文件\费用项字典.GSP",
    r"清单计价\费用文件\费用项字典-24清单.GSP",
    r"定额计价工料法\费用文件\费用项字典.GSP",
    r"清单计价\单价构成\增值税" ,
    r"清单计价\单价构成\增值税(简易计税)",
    r"定额计价工料法\单价构成\一般计税",
    r"定额计价工料法\单价构成\简易计税",
    r"清单计价\措施项目模板\一般计税",
    r"清单计价\其他项目模板",
    r"序列选项",
]


def decode(raw):
    m = re.match(rb'<\?xml[^>]*encoding="([^"]+)"', raw[:120])
    enc = m.group(1).decode("ascii", "replace") if m else "utf-8"
    if enc.lower() in ("gb2312", "gbk", "gb18030"):
        enc = "gb18030"
    return raw.decode(enc, "replace"), enc


def walk(path, rel, out_root, report):
    full = os.path.join(path, rel.replace("\\", os.sep))
    if os.path.isdir(full):
        for name in sorted(os.listdir(full)):
            walk(path, os.path.join(rel, name), out_root, report)
        return
    if not os.path.isfile(full):
        return
    raw = open(full, "rb").read()
    head = raw[:4]
    if head.startswith(b"\x00\x00\x00\x01") or head.startswith(b"7zip"):
        report.append((os.path.join(rel), "ENCRYPTED", len(raw)))
        return
    if raw[:5] == b"<?xml" or raw[:1] == b"<":
        text, enc = decode(raw)
        dst = os.path.join(out_root, rel.replace("\\", "__"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        report.append((rel, "XML(%s) -> %s" % (enc, dst), len(raw)))
    else:
        report.append((rel, "BIN/UNKNOWN head=%r" % raw[:8], len(raw)))


def main():
    os.makedirs(OUT, exist_ok=True)
    report = []
    for t in TARGETS:
        walk(SRC, t, OUT, report)
    for rel, status, size in report:
        print("%-8d %-60s %s" % (size, rel, status))
    print("TOTAL=%d" % len(report))


if __name__ == "__main__":
    main()
