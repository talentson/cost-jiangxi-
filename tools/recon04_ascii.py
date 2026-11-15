# -*- coding: utf-8 -*-
"""P0 侦察 4：ASCII 数字丛提取 + ZIP 内部 + GSP 明文判定。"""
import os, sys, struct, re, io, zipfile, collections

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def ascii_runs(d, minlen=1):
    out = []
    for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minlen, d):
        out.append((m.start(), m.group().decode("ascii")))
    return out

p("########## A. 子目数据.dat 前 2000 字节的 ASCII 丛")
d = open(os.path.join(BASE, "子目数据.dat"), "rb").read()
for off, s in ascii_runs(d[:2000], 1):
    p("  0x%05x  %r" % (off, s))

p("\n########## B. 全文件 ASCII 数字丛统计")
num_re = re.compile(rb"(?<![\x30-\x39.])-?\d+(?:\.\d+)?(?![\x30-\x39.])")
nums = [m.group().decode() for m in num_re.finditer(d)]
p("  数字丛总数 =", len(nums))
p("  样本(前30):", nums[:30])
p("  含小数点数 =", sum(1 for x in nums if "." in x))
p("  长度分布:", collections.Counter(len(x) for x in nums).most_common(8))

p("\n########## C. 人材机数据.dat 前 1200 字节 ASCII 丛")
m1 = open(os.path.join(BASE, "人材机数据.dat"), "rb").read()
for off, s in ascii_runs(m1[:1200], 1):
    p("  0x%05x  %r" % (off, s))

p("\n########## D. .IndexEx / .datEx 的 ZIP 内容")
for fn in ["子目索引.IndexEx", "子目数据.datEx"]:
    fp = os.path.join(BASE, fn)
    z = zipfile.ZipFile(fp)
    for n in z.namelist():
        i = z.getinfo(n)
        p("  %-20s entry=%r usize=%d csize=%d method=%d" % (fn, n, i.file_size, i.compress_size, i.compress_type))
        data = z.read(n)
        p("     head=%s" % data[:80].hex(" "))
        if n.endswith(b".Index") or n.endswith(".Index"):
            p("     ascii0=%r" % data[:64])
        p("     md5len=%d" % len(data))

p("\n########## E. GSP 是否全加密：逐文件头部判定")
import glob
for fp in sorted(glob.glob(os.path.join(BASE, "*.GSP")) + glob.glob(os.path.join(BASE, "*.TBL"))):
    b = open(fp, "rb").read()
    head = b[:8]
    tag = ""
    if b[:4] == b"\x00\x00\x00\x01":
        tag = "GSP-magic payload_entropy_hint hex=%s" % b[4:12].hex()
    elif b[:5] == b"<?xml":
        tag = "XML-PLAINTEXT"
    elif b[:2] == b"PK":
        tag = "ZIP"
    else:
        tag = "other"
    p("  %-26s %7d  %-18s %s" % (os.path.basename(fp), len(b), b[:6].hex(" "), tag))

open(os.path.join(OUT, "recon04.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten recon04.txt")
