# -*- coding: utf-8 -*-
"""扫描全部 .gcs 的容器头：YS95 族（0x14 + 'SJMS-YS95-2010.'）结构与偏移表。"""
import os
import re

SJMS = r"D:\工作\sjms2010"
OUT = r"D:\dsh\计价软件\out\real_xingfeng"

files = []
for dp, dns, fns in os.walk(SJMS):
    for f in fns:
        if f.lower().endswith(".gcs"):
            files.append(os.path.join(dp, f))
print("gcs 总数:", len(files))

print("")
print("== 每个文件前 64 字节")
for p in sorted(files):
    b = open(p, "rb").read(64)
    asc = "".join(chr(c) if 32 <= c < 127 else "." for c in b)
    print("%-58s %8d B" % (os.path.relpath(p, SJMS), os.path.getsize(p)))
    print("    hex: %s" % b[:40].hex(" "))
    print("    asc: %s" % asc[:60])

print("")
print("== 全文件扫 'SJMS' 出现位置（前 5 个/文件）")
for p in sorted(files)[:4]:
    data = open(p, "rb").read()
    offs = [m.start() for m in re.finditer(b"SJMS", data)][:5]
    print("   %-50s %s" % (os.path.basename(p), [hex(o) for o in offs]))
    for o in offs[:2]:
        print("      @%s 次 40 字节: %s" % (hex(o), data[o:o + 40].hex(" ")))
        print("      asc: %s" % "".join(chr(c) if 32 <= c < 127 else "." for c in data[o:o + 40]))

print("")
print("== 头部之后 32 字节（是否为偏移表/长度）")
p = sorted(files)[0]
b = open(p, "rb").read(160)
print("   ", os.path.basename(p))
for i in range(0, 160, 16):
    chunk = b[i:i + 16]
    print("   %04x  %-47s  %s" % (i, chunk.hex(" "),
          "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)))
