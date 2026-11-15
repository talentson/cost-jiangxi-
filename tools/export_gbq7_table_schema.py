# -*- coding: utf-8 -*-
"""GBQ7 对象流 → `_TABLE_SCHEMA_` 结构件 CSV（供 34 表映射 / 37 取费字典字段覆盖校验）。

已确认：解压体里 `<u8 长度><ASCII 标签>` 分段；段内字符串为 `<u32 字符数><UTF-16LE>`。
类型字段（FieldKind/DataType）的字节语义**未解**，本表只给「字段名 / 中文名 / 顺序 / 字节偏移」，
类型列标 `待核实`，不猜。
"""
import os, re, struct, csv, collections

OUTD = r"D:\dsh\计价软件\_recon\gbq7_decomp"
OD = r"D:\dsh\计价软件\out\engine"
os.makedirs(OD, exist_ok=True)
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

def utf16_seq(b, start, end):
    """按 <u32 字符数><UTF-16LE> 顺序取串，返回 [(off, text)]"""
    out = []
    i = start
    while i + 4 <= end:
        n = struct.unpack_from("<I", b, i)[0]
        if 1 <= n <= 200 and i + 4 + 2 * n <= end:
            try:
                s = b[i + 4:i + 4 + 2 * n].decode("utf-16-le")
            except Exception:
                i += 1; continue
            if s and all(ord(c) >= 32 for c in s) and not re.search(r"[\ufffd]", s):
                out.append((i, s))
                i += 4 + 2 * n
                continue
        i += 1
    return out

cjk = lambda s: bool(re.search(r"[\u4e00-\u9fff]", s))
ident = lambda s: bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s))

rows_seq, rows_pair = [], []
for fn in sorted(os.listdir(OUTD)):
    if not fn.endswith(".bin") or fn.endswith(".zlib.bin"):
        continue
    b = open(os.path.join(OUTD, fn), "rb").read()
    base = fn[:-4]
    p("")
    p("=== %s  %d 字节" % (fn, len(b)))
    for tag in [b"_DB_SCHEMA_", b"_TABLE_SCHEMA_"]:
        i = b.find(tag)
        if i < 0:
            p("  %-16s 未出现" % tag.decode())
            continue
        # 段尾：下一个标签或首个 _DATA_STREAM_
        cands = [x for x in [b.find(nt, i + 1) for nt in (b"_DB_SCHEMA_", b"_TABLE_SCHEMA_")] if x > i]
        nds = b.find("_DATA_STREAM_".encode("utf-16-le"), i)
        if nds > i:
            cands.append(nds)
        end = min(cands) if cands else min(len(b), i + 60000)
        seq = utf16_seq(b, i + len(tag), end)
        p("  %-16s @0x%-6x 段长 %-6d UTF-16 串 %d 个" % (tag.decode(), i, end - i, len(seq)))
        for k, (off, s) in enumerate(seq):
            kind = "表名" if (k == 0 and ident(s)) else ("中文名" if cjk(s) else ("字段名" if ident(s) else "其他"))
            rows_seq.append({"文件": base, "标签": tag.decode(), "段偏移": "0x%x" % i,
                             "序号": k, "字节偏移": "0x%x" % off, "类别": kind, "字符串": s})
        # 配对：标识符 + 紧跟中文名
        for k in range(len(seq) - 1):
            a, bb = seq[k][1], seq[k + 1][1]
            if ident(a) and cjk(bb):
                rows_pair.append({"文件": base, "段偏移": "0x%x" % i,
                                  "序号": k, "字段名": a, "中文名": bb,
                                  "推断角色": "表" if k == 0 else "字段", "类型": "待核实"})

# 写出
op1 = os.path.join(OD, "gbq7_schema_序列.csv")
with open(op1, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件", "标签", "段偏移", "序号", "字节偏移", "类别", "字符串"])
    w.writeheader()
    for r in rows_seq:
        w.writerow(r)
p("")
p("写出 %s（%d 行）" % (op1, len(rows_seq)))

op2 = os.path.join(OD, "gbq7_schema_字段配对.csv")
with open(op2, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件", "段偏移", "序号", "字段名", "中文名", "推断角色", "类型"])
    w.writeheader()
    for r in rows_pair:
        w.writerow(r)
p("写出 %s（%d 行）" % (op2, len(rows_pair)))

# 汇总：出现过的表名 / 字段名
tables = [r for r in rows_pair if r["推断角色"] == "表"]
fields = [r for r in rows_pair if r["推断角色"] == "字段"]
p("")
p("## 汇总")
p("- 表名候选 %d 个: %s" % (len(tables), [(r["文件"], r["字段名"], r["中文名"]) for r in tables]))
p("- 字段名/中文名对 %d 个（去重字段名 %d）" % (len(fields), len(set(r["字段名"] for r in fields))))

# 与 37 条取费字典字段 / .gxt 34 表名做覆盖比对
fee = os.path.join(r"D:\dsh\计价软件\out", "gbq7_取费字段字典.csv")
fee_names = set()
if os.path.exists(fee):
    for r in csv.DictReader(open(fee, encoding="utf-8-sig", newline="")):
        fee_names.add(r["基名"])
idx = os.path.join(r"D:\dsh\计价软件\out\jx_interface", "映射_NodeRule.csv")
gxt_tables = set()
if os.path.exists(idx):
    for r in csv.DictReader(open(idx, encoding="utf-8-sig", newline="")):
        if r.get("GSP表"):
            gxt_tables.add(r["GSP表"])
fnames = set(r["字段名"] for r in fields)
p("- 取费字典 37 基名 在 _TABLE_SCHEMA_ 字段名中出现: %d/%d %s" % (
    len(fee_names & fnames), len(fee_names), sorted(fee_names & fnames)))
p("- .gxt 34 表名 在 _TABLE_SCHEMA_ 表名中出现: %d/%d %s" % (
    len(gxt_tables & set(r["字段名"] for r in tables)), len(gxt_tables),
    sorted(gxt_tables & set(r["字段名"] for r in tables))))

open(os.path.join(r"D:\dsh\计价软件\_recon", "table_schema_export.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten _recon/table_schema_export.txt")
