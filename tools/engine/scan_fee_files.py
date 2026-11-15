# -*- coding: utf-8 -*-
"""扫描 Glodon 江西2017 序列定额里「费用文件/单价构成/措施模板」下各专业文件，
判定明文 XML / 加密，把明文转存 UTF-8 到 out\fee_plain2。"""
import os

SRC = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额"
OUT = r"D:\dsh\计价软件\out\fee_plain2"
ROOTS = [
    r"定额计价工料法\费用文件",
    r"清单计价\费用文件",
    r"清单计价\措施项目模板",
]

rows = []


def walk(rel):
    full = os.path.join(SRC, rel)
    if os.path.isdir(full):
        for n in sorted(os.listdir(full)):
            walk(os.path.join(rel, n))
        return
    if not os.path.isfile(full):
        return
    raw = open(full, "rb").read()
    if raw[:1] == b"<" or raw[:5] == b"<?xml":
        enc = "utf-8"
        m = raw[:120].decode("latin-1")
        if "gb" in m.lower():
            enc = "gb18030"
        try:
            text = raw.decode(enc)
        except Exception:
            text = raw.decode("gb18030", "replace")
        dst = os.path.join(OUT, rel.replace("\\", "__"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "w", encoding="utf-8").write(text)
        rows.append((rel, "PLAIN", len(raw)))
    elif raw[:4] == b"\x00\x00\x00\x01" or raw[:5] == b"7zip":
        rows.append((rel, "ENCRYPTED", len(raw)))
    else:
        rows.append((rel, "OTHER head=%r" % raw[:6], len(raw)))


for r in ROOTS:
    walk(r)
for rel, kind, size in rows:
    print("%-9s %7d  %s" % (kind, size, rel))
print("TOTAL=%d PLAIN=%d" % (len(rows), sum(1 for _, k, _ in rows if k == "PLAIN")))
