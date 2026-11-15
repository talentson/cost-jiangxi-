# -*- coding: utf-8 -*-
"""GBQ7 对象流 → 全量 UTF-16 串清单 + 字段名/中文名配对（供字段级覆盖校验）。

只在解压体上工作（不解密、不碰原件）。类型字段语义未解，标「待核实」。
"""
import os, re, struct, csv

OUTD = r"D:\dsh\计价软件\_recon\gbq7_decomp"
OD = r"D:\dsh\计价软件\out\engine"
os.makedirs(OD, exist_ok=True)
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def utf16_all(b):
    out, i = [], 0
    while i + 4 <= len(b):
        n = struct.unpack_from("<I", b, i)[0]
        if 1 <= n <= 200 and i + 4 + 2 * n <= len(b):
            try:
                s = b[i + 4:i + 4 + 2 * n].decode("utf-16-le")
            except Exception:
                i += 1; continue
            if s and all(ord(c) >= 32 for c in s):
                out.append((i, s)); i += 4 + 2 * n; continue
        i += 1
    return out

cjk = lambda s: bool(re.search(r"[\u4e00-\u9fff]", s))
ident = lambda s: bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s))

seq_rows, pair_rows = [], []
for fn in sorted(os.listdir(OUTD)):
    if not fn.endswith(".bin") or fn.endswith(".zlib.bin"):
        continue
    b = open(os.path.join(OUTD, fn), "rb").read()
    base = fn[:-4]
    seq = utf16_all(b)
    p("=== %-26s %-7d UTF-16 串 %d" % (fn, len(b), len(seq)))
    for k, (off, s) in enumerate(seq):
        kind = "标识符" if ident(s) else ("中文" if cjk(s) else "其他")
        seq_rows.append({"文件": base, "序号": k, "字节偏移": "0x%x" % off, "类别": kind, "字符串": s})
    for k in range(len(seq) - 1):
        a, bb = seq[k][1], seq[k + 1][1]
        if ident(a) and cjk(bb) and len(bb) <= 24:
            pair_rows.append({"文件": base, "字节偏移": "0x%x" % seq[k][0],
                              "字段名": a, "中文名": bb, "类型": "待核实"})

op1 = os.path.join(OD, "gbq7_对象流_全部UTF16串.csv")
with open(op1, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件", "序号", "字节偏移", "类别", "字符串"])
    w.writeheader()
    for r in seq_rows:
        w.writerow(r)
p("")
p("写出 %s（%d 行）" % (op1, len(seq_rows)))

op2 = os.path.join(OD, "gbq7_对象流_字段中文名配对.csv")
with open(op2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件", "字节偏移", "字段名", "中文名", "类型"])
    w.writeheader()
    for r in pair_rows:
        w.writerow(r)
p("写出 %s（%d 行，去重字段名 %d）" % (op2, len(pair_rows), len(set(r["字段名"] for r in pair_rows))))

# 覆盖校验
fee = os.path.join(r"D:\dsh\计价软件\out", "gbq7_取费字段字典.csv")
fee_names = {r["基名"] for r in csv.DictReader(open(fee, encoding="utf-8-sig", newline=""))} if os.path.exists(fee) else set()
idx = os.path.join(r"D:\dsh\计价软件\out\jx_interface", "映射_NodeRule.csv")
gxt = set()
if os.path.exists(idx):
    for r in csv.DictReader(open(idx, encoding="utf-8-sig", newline="")):
        if r.get("GSP表"):
            gxt.add(r["GSP表"])
fnames = set(r["字段名"] for r in pair_rows)
allstr = set(r["字符串"] for r in seq_rows)

p("")
p("## 覆盖校验（对 计价引擎 的 34 表映射 / 37 取费字典）")
p("- 取费字典 37 基名：命中字段名 %d，命中任意串 %d" % (len(fee_names & fnames), len(fee_names & allstr)))
p("  命中: %s" % sorted(fee_names & allstr)[:40])
p("- .gxt 34 表名（含 FBFX:/CSXM: 前缀）：命中 %d" % len(gxt & allstr))
p("  命中: %s" % sorted(gxt & allstr)[:40])

open(os.path.join(r"D:\dsh\计价软件\_recon", "schema_full_export.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/schema_full_export.txt")
