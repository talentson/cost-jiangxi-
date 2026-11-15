# -*- coding: utf-8 -*-
"""GBQ7 内层：定位 zlib 流并整体解压，验证是否得到 XML/CSV 明文。"""
import os, struct, zlib, re, collections

OUT = r"D:\dsh\计价软件\_recon"
OUTD = os.path.join(OUT, "gbq7_decomp")
G = os.path.join(OUT, "gbq7", "模板工程_一般计税")
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

os.makedirs(OUTD, exist_ok=True)

def scan_zlib(d, label):
    """扫描所有 78 9c / 78 01 / 78 da 起点的 zlib 流，返回 (off, uncompressed, consumed)"""
    res = []
    for m in re.finditer(rb"\x78[\x01\x9c\xda]", d):
        off = m.start()
        try:
            o = zlib.decompressobj(15)
            out = o.decompress(d[off:])
            out += o.flush()
            if len(out) > 8 and o.eof:
                res.append((off, out, len(d) - off - len(o.unused_data)))
        except Exception:
            continue
    return res

for fn in ["GSPFiles_Bid.GSP", "GSPFiles_BidEditorGBQ.GSP", "GSPFiles_GBQ_4.GSP", "GSPFiles_FuncData.GSP"]:
    fp = os.path.join(G, fn)
    if not os.path.exists(fp):
        continue
    d = open(fp, "rb").read()
    p("")
    p("=== %s  size=%d" % (fn, len(d)))
    res = scan_zlib(d, fn)
    p("  zlib 流命中 = %d" % len(res))
    for off, out, consumed in res[:12]:
        p("    @0x%-7x 压缩段约 %-8d 解出 %-8d 头=%r" % (off, consumed, len(out), out[:70]))
    if not res:
        continue
    # 全部拼起来看能不能拼成完整文档
    allout = b"".join(o for _, o, _ in res)
    p("  拼接总解压 = %d 字节" % len(allout))
    txt = allout.decode("utf-8", "replace")
    # 判断形态
    head = allout[:120]
    p("  拼接头 = %r" % head)
    # 保存
    base = fn.replace(".GSP", "")
    with open(os.path.join(OUTD, base + ".zlib.bin"), "wb") as f:
        f.write(allout)
    # 统计 XML 样式
    tags = collections.Counter(re.findall(r"<([A-Za-z_:][\w.:-]*)", txt))
    p("  标签 top10 = %s" % tags.most_common(10))
    # 是否是 CSV/记录：找 逗号+引号模式
    recs = re.findall(r"<o:Record>[^<]{0,120}", txt)
    p("  <o:Record> 命中 = %d, 例=%r" % (len(recs), recs[:2]))
    # 是否出现中文
    cn = re.findall(r"[\u4e00-\u9fff]{2,}", txt)
    p("  中文串 = %d, 例=%s" % (len(cn), cn[:8]))

open(os.path.join(OUT, "gbq7_zlib.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_zlib.txt")
