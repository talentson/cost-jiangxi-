# -*- coding: utf-8 -*-
"""P0 侦察 6：子目数据.dat / 人材机数据.dat 逐 token 标注 + int32 直方图。"""
import os, struct, collections

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def tokenize(seg, limit=140, start=0):
    i = start
    out = []
    while i < len(seg) and len(out) < limit:
        ln = seg[i]
        if 1 <= ln <= 60 and i + 1 + ln <= len(seg):
            cand = seg[i+1:i+1+ln]
            try:
                s = cand.decode("gbk")
                ok = True
                for c in s:
                    o = ord(c)
                    if o < 32:
                        ok = False; break
                if ok:
                    out.append((i, "str", ln, s))
                    i += 1 + ln
                    continue
            except Exception:
                pass
        if i + 4 <= len(seg):
            v = struct.unpack_from("<i", seg, i)[0]
            if -100000 <= v <= 100000:
                out.append((i, "i32", 4, v))
                i += 4
                continue
        out.append((i, "byte", 1, seg[i]))
        i += 1
    return out

d = open(os.path.join(BASE, "子目数据.dat"), "rb").read()
p("########## A. 子目数据.dat 前 0x400 的 token 化")
for off, k, ln, v in tokenize(d[:0x400]):
    p("  0x%04x %-4s %-4s %r" % (off, k, ln, v))

p("\n########## B. 子目数据.dat 全文件 int32 值直方图（可打印 token 之间）")
# 简单法：所有 4 字节对齐猜测，取 |v|<100000 的
cnt = collections.Counter()
for i in range(0, len(d) - 4):
    v = struct.unpack_from("<i", d, i)[0]
    if 0 <= v <= 20000:
        cnt[v] += 1
p("  i32 0..20000 频次 top25:", cnt.most_common(25))

p("\n########## C. 人材机数据.dat 前 0x300 token 化")
m = open(os.path.join(BASE, "人材机数据.dat"), "rb").read()
for off, k, ln, v in tokenize(m[:0x300]):
    p("  0x%04x %-4s %-4s %r" % (off, k, ln, v))

p("\n########## D. 记录起点扫描")
for fn, needle in [("子目数据.dat", b"10m3"), ("子目数据.dat", b"100m2"), ("子目数据.dat", b"m3")]:
    p("  %s 中 %r 出现 %d 次" % (fn, needle, d.count(needle)))
p("  子目数据 '1000' 出现 =", d.count(b"1000"), "  '2000' =", d.count(b"2000"))
p("  人材机数据 '工日' 出现 =", m.count("工日".encode("gbk")))

open(os.path.join(OUT, "recon06.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten recon06.txt")
