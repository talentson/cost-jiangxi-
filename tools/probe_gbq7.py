# -*- coding: utf-8 -*-
"""P0 任务2：GBQ7 内层 GSP 解包 + XML 型 GSP 归集。"""
import os, struct, zipfile, math, collections, glob, re, shutil

OUT = r"D:\dsh\计价软件\_recon\gbq7"
OUTX = r"D:\dsh\计价软件\out\xml"
DB = r"D:\Program Files\Glodon\数据库30.0\江西"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def entropy(b):
    if not b: return 0.0
    c = collections.Counter(b); n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())

def classify(d):
    if d[:5] == b"<?xml":
        return "XML明文"
    if d[:4] == b"\x00\x00\x00\x01":
        return "GSP容器(00000001+16B标识+载荷)"
    if d[:4] == b"<GSP" or d[:5] == b"<GSP " or d[:4] == b"\rGSP" or d[:4] == b"<GSP":
        return "GSP文本"
    if d[:2] == b"PK":
        return "ZIP"
    if d[:1] in (b"{", b"["):
        return "JSON"
    return "其他"

p("########## A. GBQ7 逐条解包")
gbqs = sorted(glob.glob(r"D:\Program Files\Glodon\GCCP\7.0-X64\Construction\Regions\JiangXi\GYS\*.GBQ7"))
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
for fp in gbqs:
    name = os.path.splitext(os.path.basename(fp))[0]
    tgt = os.path.join(OUT, name)
    os.makedirs(tgt, exist_ok=True)
    z = zipfile.ZipFile(fp)
    p("")
    p("=== %s (%d bytes)" % (os.path.basename(fp), os.path.getsize(fp)))
    for i in z.infolist():
        try:
            fn = i.filename.encode("cp437").decode("gbk")
        except Exception:
            fn = i.filename
        if i.file_size == 0:
            continue
        data = z.read(i.filename)
        safe = re.sub(r"[\\/]", "_", fn)
        with open(os.path.join(tgt, safe), "wb") as f:
            f.write(data)
        kind = classify(data)
        extra = ""
        if data[:4] == b"\x00\x00\x00\x01":
            sig = data[4:20]
            try:
                extra = " 标识ASCII=%r" % sig.decode("ascii")
            except Exception:
                extra = " 标识hex=%s" % sig.hex()
        p("  %-26s raw=%-8d %-34s 熵=%.3f%s" % (fn, len(data), kind, entropy(data[:100000]), extra))

p("")
p("########## B. XML/GSP文本 型 GSP 归集到 out/xml/")
os.makedirs(OUTX, exist_ok=True)
cands = [
    (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\费率文件_增值税_18清单.GSP", "费率_增值税_18清单.xml"),
    (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\费率文件_简易计税_18清单.GSP", "费率_简易计税_18清单.xml"),
    (r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量规范(2013-江西)\GTJBQRulesData.GSP", "13清单_计算规则.xml"),
    (r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量规范(2013-江西)\GCLBQData.GSP", "13清单_工程量清单数据.xml"),
    (r"D:\Program Files\Glodon\数据库30.0\江西\清单库\工程量清单项目计量规范(2013-江西)\数据\..\数据", ""),
]
# 通用：把 定额库/清单库 下所有 XML 型 GSP 拷成 .xml（同名去重加序号）
allg = glob.glob(os.path.join(DB, "**", "*.GSP"), recursive=True)
copied = 0
seen = set()
for f in allg:
    try:
        d = open(f, "rb").read()
    except Exception:
        continue
    if d[:5] != b"<?xml":
        continue
    base = os.path.splitext(os.path.basename(f))[0]
    key = (base, len(d))
    if key in seen:
        continue
    seen.add(key)
    op = os.path.join(OUTX, base + ".xml")
    k = 1
    while os.path.exists(op):
        op = os.path.join(OUTX, "%s_%d.xml" % (base, k)); k += 1
    with open(op, "wb") as fh:
        fh.write(d)
    copied += 1
p("  已归集 XML 型 GSP 共 %d 个到 %s" % (copied, OUTX))

p("")
p("########## C. 归集后的 XML 概览（根元素/元素数/是否含数值）")
for f in sorted(os.listdir(OUTX)):
    fp = os.path.join(OUTX, f)
    d = open(fp, "rb").read()
    txt = d.decode("utf-8", "ignore")
    root = re.search(r"<([A-Za-z_][\w.-]*)", txt)
    tags = collections.Counter(re.findall(r"<([A-Za-z_][\w.-]*)[ />]", txt))
    nums = re.findall(r">\s*(-?\d+\.?\d*)\s*<", txt)
    p("  %-30s %8d 根=%-16s 元素种=%-3d 元素数=%-5d 文本数值数=%d 前3=%s" % (
        f, len(d), root.group(1) if root else "?", len(tags), sum(tags.values()),
        len(nums), nums[:3]))

open(os.path.join(r"D:\dsh\计价软件\_recon", "gbq7_probe.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_probe.txt")
