# -*- coding: utf-8 -*-
"""P0 任务2 收尾：GBQ7 明文 ini + Config.GSP(zipfilestream) + Bid.GSP 头。"""
import os, struct, base64, zlib, re, collections, math

G = r"D:\dsh\计价软件\_recon\gbq7\模板工程_一般计税"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def entropy(b):
    if not b: return 0
    c = collections.Counter(b); n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())

p("########## A. GBQ7 明文件")
for fn in ["GSPFiles_Config.ini", "Overview.ini", "GSPFiles_Comment.json", "HistorySpecData.GSP"]:
    fp = os.path.join(G, fn)
    d = open(fp, "rb").read()
    p("")
    p("=== %s (%d bytes) 熵=%.2f" % (fn, len(d), entropy(d)))
    try:
        p(d.decode("utf-8"))
    except Exception:
        try:
            p(d.decode("gbk"))
        except Exception:
            p(d[:400].hex(" "))

p("")
p("########## B. Config.GSP = 'zipfilestream' 容器")
fp = os.path.join(G, "GSPFiles_Config.GSP")
d = open(fp, "rb").read()
p("  size=%d 熵=%.3f" % (len(d), entropy(d)))
p("  head 40B = %s" % d[:40].hex(" "))
p("  head ascii = %r" % d[:40].decode("latin1"))
magic = b"zipfilestream"
i = d.find(magic)
p("  magic 'zipfilestream' @0x%x" % i)
rest = d[i + len(magic):]
p("  magic 后 16B = %s" % rest[:16].hex(" "))
# 试 base64 段
m = re.search(rb"[A-Za-z0-9+/]{100,}={0,2}", rest)
if m:
    p("  base64 段 @0x%x 长=%d" % (m.start(), len(m.group())))
    try:
        raw = base64.b64decode(m.group() + b"=" * ((-len(m.group())) % 4))
        p("  解码 %d 字节 head=%s" % (len(raw), raw[:40].hex(" ")))
        for wb in (15, -15, 31):
            try:
                o = zlib.decompress(raw, wb)
                p("  ★ zlib wbits=%d -> %d 字节 %r" % (wb, len(o), o[:80])); break
            except Exception:
                pass
        if raw[:2] == b"PK":
            p("  ★ 解码后是 ZIP")
    except Exception as e:
        p("  base64 解码失败 %s" % e)
# 全文件范围 zlib 尝试
for off in range(0, min(4096, len(d))):
    try:
        o = zlib.decompressobj(15).decompress(d[off:])
        if len(o) > 100:
            p("  ★ 自偏移 0x%x zlib 成功 %d 字节 %r" % (off, len(o), o[:60])); break
    except Exception:
        continue

p("")
p("########## C. Bid.GSP / BidEditorGBQ.GSP 头")
for fn in ["GSPFiles_Bid.GSP", "GSPFiles_BidEditorGBQ.GSP", "GSPFiles_FuncData.GSP"]:
    fp = os.path.join(G, fn)
    d = open(fp, "rb").read()
    p("  %-26s size=%-7d 熵=%.3f head=%s" % (fn, len(d), entropy(d), d[:40].hex(" ")))
    p("     head ascii=%r" % d[:40].decode("latin1"))

p("")
p("########## D. GBQ7 ZIP 目录结构说明")
p("  格式：标准 ZIP（PK\\x03\\x04），全部条目 flag_bits&1=0 → 未加密，可直接解压")
p("  条目 10 个：GSPFiles/{Bid.GSP,BidEditorGBQ.GSP,Config.GSP,Config.ini,FuncData.GSP,GBQ_4.GSP,Comment.json}")
p("             + HistorySpecData.GSP + Overview.ini（目录项 1 个）")

open(os.path.join(OUT, "gbq7_final.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_final.txt")
