# -*- coding: utf-8 -*-
"""P0 侦察 3：容器判定 + 索引导航 + 编码串统计 + 明文 double 扫描。"""
import os, sys, struct, base64, zipfile, io, collections, math

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
OUT = r"D:\dsh\计价软件\_recon"
L = []
def p(*a):
    s = " ".join(str(x) for x in a)
    L.append(s)
    print(s)

# ---------- A. ZIP / 容器判定 ----------
p("########## A. 容器判定")
cands = ["子目索引.IndexEx", "子目数据.datEx", "子目基本数据.GSP", "人材机基本数据.GSP",
         "ConcreteNormLink.GSP", "NormItemLink.GSP", "NormItemRelation.TBL",
         "StandardConv.GSP", "反查子目.GSP", "费率信息.GSP", "子目模板.GSP", "批量换算.GSP"]
for fn in cands:
    fp = os.path.join(BASE, fn)
    if not os.path.exists(fp):
        p(fn, "MISSING"); continue
    d = open(fp, "rb").read()
    hdr = d[:32].hex(" ")
    info = "size=%d" % len(d)
    if d[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(d))
            info += " ZIP entries=%r" % (z.namelist(),)
            for n in z.namelist():
                info += " [%s raw=%d comp=%d]" % (n, z.getinfo(n).file_size, z.getinfo(n).compress_size)
        except Exception as e:
            info += " ZIP-ERR %s" % e
    else:
        # 熵
        cnt = collections.Counter(d[20:] if d[:4] == b"\x00\x00\x00\x01" else d)
        ent = -sum((c / max(1, sum(cnt.values()))) * math.log2(c / max(1, sum(cnt.values()))) for c in cnt.values())
        info += " entropy=%.3f b/byte" % ent
        if d[:4] == b"\x00\x00\x00\x01":
            info += " GSP-magic, sig16=%s" % d[4:20].hex()
            info += " payloadlen=%d mod16=%d mod8=%d" % (len(d) - 20, (len(d) - 20) % 16, (len(d) - 20) % 8)
    p("%-24s %s" % (fn, hdr))
    p("      ", info)

# ---------- B. 子目索引 结构 ----------
p("\n########## B. 子目索引.Index 解析")
idx = open(os.path.join(BASE, "子目索引.Index"), "rb").read()
p("size", len(idx))
pos = 0
recs = []
tail4 = collections.Counter()
while pos + 4 <= len(idx):
    rid = struct.unpack_from("<I", idx, pos)[0]
    q = pos + 4
    if q >= len(idx): break
    n1 = idx[q]; q += 1
    code = idx[q:q + n1].decode("gbk", "replace"); q += n1
    if q >= len(idx): break
    n2 = idx[q]; q += 1
    name = idx[q:q + n2].decode("gbk", "replace"); q += n2
    if q + 5 > len(idx): break
    t = idx[q:q + 4]; q += 4
    n3 = idx[q]; q += 1
    val = idx[q:q + n3].decode("ascii", "replace"); q += n3
    recs.append((rid, code, name, t, val))
    tail4[t] += 1
    pos = q
p("parsed recs =", len(recs), " consumed =", pos, " of", len(idx))
for r in recs[:6]:
    p("  id=%-4d code=%-8s name=%-38s tail4=%s val=%r" % (r[0], r[1], r[2], r[3].hex(), r[4]))
p("  tail4 分布 top10:", tail4.most_common(10))
p("  id 递增?", all(recs[i][0] == i + 2 for i in range(len(recs))))

# ---------- C. 编码串统计 ----------
p("\n########## C. 编码串 base64 解码")
vals = [r[4] for r in recs]
p("  unique vals:", len(set(vals)), " 长度分布:", collections.Counter(len(v) for v in vals))
def dec(s):
    s2 = s + "=" * ((4 - len(s) % 4) % 4)
    return base64.b64decode(s2)
samples = []
seen = set()
for v in vals:
    if v not in seen:
        seen.add(v); samples.append(v)
    if len(samples) >= 8: break
for v in samples:
    b = dec(v)
    p("  %-14s raw=%s len=%d" % (v, b.hex(" "), len(b)))
    if len(b) == 8:
        p("      LE-double=%-22r  BE-double=%-22r" % (struct.unpack("<d", b)[0], struct.unpack(">d", b)[0]))
        p("      LE-u64=%d  int32pair=%s" % (struct.unpack("<Q", b)[0], struct.unpack("<ii", b)))

# ---------- D. 明文 double 扫描 ----------
p("\n########## D. 子目数据.dat 明文 double 扫描")
dat = open(os.path.join(BASE, "子目数据.dat"), "rb").read()
hits = 0; offs = []
for i in range(0, len(dat) - 8, 4):
    v = struct.unpack_from("<d", dat, i)[0]
    if v != v or v in (0.0,):
        continue
    if 1e-6 <= abs(v) <= 1e7:
        # 只接受“短尾”表示：小数位<=6 且 有效数字<=10
        s = repr(v)
        if len(s) <= 12:
            hits += 1
            if len(offs) < 10:
                offs.append((i, v, dat[i:i+8].hex()))
p("  plausible doubles (stride4, tight repr):", hits)
for o in offs:
    p("   off=0x%x val=%r bytes=%s" % o)

# ---------- E. 工作内容 / 附注 全量 ----------
p("\n########## E. 文本表全量校验")
def parse_pairidx(path, datpath):
    ix = open(path, "rb").read()
    dd = open(datpath, "rb").read()
    n = len(ix) // 8
    pairs = [struct.unpack_from("<II", ix, i * 8) for i in range(n)]
    ok = 0; bad = []
    out = []
    for rid, off in pairs:
        if off + 4 <= len(dd):
            ln = struct.unpack_from("<I", dd, off)[0]
            if off + 4 + ln <= len(dd):
                out.append((rid, off, dd[off+4:off+4+ln].decode("gbk", "replace")))
                ok += 1
                continue
        bad.append((rid, off))
    return out, bad
for name, a, b in [("工作内容", "工作内容.Index", "工作内容.dat"), ("附注信息", "附注信息.Index", "附注信息.dat")]:
    out, bad = parse_pairidx(os.path.join(BASE, a), os.path.join(BASE, b))
    p("  %s: index entries=%d parsed=%d bad=%d" % (name, len(out), len(out) - 0, len(bad)))
    p("     首条 id=%d off=%d txt=%r" % (out[0][0], out[0][1], out[0][2][:40]))
    p("     末条 id=%d off=%d txt=%r" % (out[-1][0], out[-1][1], out[-1][2][:40]))
    # 连续偏移校验
    cont = 0
    for i in range(len(out) - 1):
        ln = struct.unpack_from("<I", open(os.path.join(BASE, b), "rb").read(), out[i][1])[0]
        if out[i][1] + 4 + ln == out[i+1][1]:
            cont += 1
    p("     连续偏移 %d/%d" % (cont, len(out) - 1))

open(os.path.join(OUT, "recon03.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten", os.path.join(OUT, "recon03.txt"))
