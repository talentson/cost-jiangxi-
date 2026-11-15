# -*- coding: utf-8 -*-
"""从 GBQ7 解压对象流解析 schema（库/表/字段）与数据流统计，供数据模型与对账使用。

依据：GBQ7 内层 zlib 流解压后为 <u8 长度><ASCII 标签> 的对象流，
      字符串统一为 <u32 字符数><UTF-16LE 字节>。
"""
import os, re, struct, csv, json, collections

OUT = r"D:\dsh\计价软件\_recon"
OUTD = os.path.join(OUT, "gbq7_decomp")
OD = r"D:\dsh\计价软件\out"
L = []
def p(*a):
    s = " ".join(str(x) for x in a); L.append(s); print(s)

TAG_DB = b"_DB_SCHEMA_"
TAG_TB = b"_TABLE_SCHEMA_"
TAG_DS = "_DATA_STREAM_".encode("utf-16-le")
TAG_DA = b"_DATA_"

def scan_utf16(b, start=0, end=None):
    """返回 [(off, chars, text)]：<u32 字符数><UTF-16LE>，严格校验可打印。"""
    end = len(b) if end is None else end
    out = []
    i = start
    while i + 4 <= end:
        n = struct.unpack_from("<I", b, i)[0]
        if 1 <= n <= 300 and i + 4 + 2 * n <= end:
            raw = b[i + 4:i + 4 + 2 * n]
            try:
                s = raw.decode("utf-16-le")
            except Exception:
                i += 1; continue
            if s and all(ord(c) >= 32 for c in s) and not re.search(r"[\x7f]", s):
                out.append((i, n, s))
                i += 4 + 2 * n
                continue
        i += 1
    return out

def parse_stream(b, label):
    """按标签切段，提取每段内的 UTF-16 串与数据流统计。"""
    p("")
    p("=== %s  解压体 %d 字节" % (label, len(b)))
    marks = []
    for tag, name in [(TAG_DB, "_DB_SCHEMA_"), (TAG_TB, "_TABLE_SCHEMA_")]:
        i = 0
        while True:
            j = b.find(tag, i)
            if j < 0:
                break
            marks.append((j, name))
            i = j + 1
    ds_utf16 = [m.start() for m in re.finditer(re.escape(TAG_DS), b)]
    ds_ascii = [m.start() for m in re.finditer(re.escape(TAG_DA), b)]
    marks.sort()
    p("  标签位置: " + ", ".join("%s@0x%x" % (n, o) for o, n in marks) or "无")
    p("  _DATA_STREAM_(UTF16) = %d 处，_DATA_ = %d 处" % (len(ds_utf16), len(ds_ascii)))

    tables = []
    for k, (off, name) in enumerate(marks):
        seg_end = marks[k + 1][0] if k + 1 < len(marks) else min(len(b), off + 400000)
        strings = scan_utf16(b, off, seg_end)
        texts = [s for _, _, s in strings]
        p("  -- %s @0x%x 段内 UTF-16 串 %d 个，前 24: %s" % (name, off, len(texts), texts[:24]))
        tables.append((name, off, texts))

    # 数据流：每条流长度（到下一条流或 EOF）
    if ds_utf16:
        bounds = sorted(ds_utf16) + [len(b)]
        sizes = [bounds[i + 1] - bounds[i] for i in range(len(ds_utf16))]
        p("  数据流段长: 最小 %d / 中位 %d / 最大 %d / 合计 %d" % (
            min(sizes), sorted(sizes)[len(sizes) // 2], max(sizes), sum(sizes)))
    return tables, len(ds_utf16)

all_rows = []
for label in ["GSPFiles_GBQ_4", "GSPFiles_Bid", "GSPFiles_BidEditorGBQ", "GSPFiles_FuncData"]:
    fp = os.path.join(OUTD, label + ".bin")
    if not os.path.exists(fp):
        continue
    b = open(fp, "rb").read()
    tables, nds = parse_stream(b, label)
    for name, off, texts in tables:
        for idx, t in enumerate(texts):
            all_rows.append({"工程": "模板工程_一般计税", "文件": label, "段类型": name,
                             "段偏移": "0x%x" % off, "序号": idx, "字符串": t})

os.makedirs(OD, exist_ok=True)
op = os.path.join(OD, "gbq7_对象流字符串.csv")
with open(op, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["工程", "文件", "段类型", "段偏移", "序号", "字符串"])
    w.writeheader()
    for r in all_rows:
        w.writerow(r)
p("")
p("写出 %s（%d 行）" % (op, len(all_rows)))

# 去重后的「候选表名/字段名」清单
uniq = list(dict.fromkeys(r["字符串"] for r in all_rows))
p("")
p("## schema 段去重字符串 %d 个（前 80）" % len(uniq))
p(", ".join(uniq[:80]))
op2 = os.path.join(OD, "gbq7_schema_串清单.txt")
with open(op2, "w", encoding="utf-8") as f:
    f.write("\n".join(uniq))
p("写出 %s" % op2)

open(os.path.join(OUT, "gbq7_schema.txt"), "w", encoding="utf-8").write("\n".join(L))
p("\nwritten gbq7_schema.txt")
