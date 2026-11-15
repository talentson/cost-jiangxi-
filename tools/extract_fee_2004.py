# -*- coding: utf-8 -*-
"""抽取江西2004序列的取费程序（清单计价 + 定额计价工料法），字段与 取费程序_江西2017.csv 对齐。

来源（只读）：
  A. 清单计价\\单价构成\\**\\*.DJ              -> 表 RateDetail（单价构成，49 明文 / 38 加密 / 5 失败）
  B. 清单计价\\费用文件\\**\\*.ZYFY|.FY         -> 表 Summary（取费汇总）
  C. 定额计价工料法\\费用文件\\**\\*.ZYFY|.FY    -> 表 Summary
  D. 定额计价工料法\\费用文件\\费用项字典.GSP     -> 表 GrossRateTypeDict
输出：
  out\\取费程序_江西2004.csv（20 列，与 2017 同构）
  out\\取费程序_江西2004.md（按文件分组的可读摘要 + 家底统计）
加密文件（头 00 00 00 01 + ASCII 1234567812345678）单独计入 pending，不猜内容。
"""
import csv
import os
import re
from collections import Counter, OrderedDict

from lxml import etree

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额"
OUT_CSV = r"D:\dsh\计价软件\out\取费程序_江西2004.csv"
OUT_MD = r"D:\dsh\计价软件\out\取费程序_江西2004.md"

NS = {"a": "attribute", "c": "collection", "o": "object"}
COLS = ["__file", "__table", "SummaryID", "PID", "GrossRateTypeID", "CostCode", "SequenceNo",
        "Description", "BaseAmount", "BaseAmountRemark", "CostRatio", "InCompeteFlag",
        "Remark", "SummaryItemType", "Output", "RateDetailID", "RateFieldName",
        "AmountFieldName", "UseType", "IsAmountField"]
MAGIC = b"\x00\x00\x00\x01" + b"1234567812345678"


def split_record(text):
    fields, buf, inq = [], [], False
    i = 0
    while i < len(text):
        if text.startswith("&apos;", i):
            inq = not inq
            i += 6
            continue
        ch = text[i]
        if ch == "," and not inq:
            fields.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    fields.append("".join(buf))
    return fields


def classify(path):
    with open(path, "rb") as f:
        head = f.read(64)
    if head.startswith(MAGIC):
        return "encrypted"
    if head.lstrip()[:5] in (b"<?xml", b"<GSPM"):
        return "plain"
    if not head.strip():
        return "empty"
    if b"\x00" in head:
        return "binary-non-magic"
    return "unknown:" + head[:8].hex()


def parse_file(path):
    tree = etree.parse(path)
    root = tree.getroot()
    out = []
    for table in root.findall(".//o:Table", NS):
        tname = table.findtext("o:TableSchema/a:Name", default="", namespaces=NS)
        fields = [fs.findtext("a:FieldName", default="", namespaces=NS)
                  for fs in table.findall("o:TableSchema/c:FieldSchemas/o:FieldSchema", NS)]
        for rec in table.findall("o:TableData/c:Records/o:Record", NS):
            vals = split_record(rec.text or "")
            row = dict(zip(fields, vals))
            row["__table"] = tname
            out.append(row)
    return out


def collect():
    files = []
    # A 单价构成
    rootA = os.path.join(BASE, "清单计价", "单价构成")
    for dp, dns, fns in os.walk(rootA):
        for f in fns:
            if f.upper().endswith(".DJ"):
                files.append(("单价构成", os.path.join(dp, f)))
    # B/C 费用文件
    for sub in ("清单计价", "定额计价工料法"):
        root = os.path.join(BASE, sub, "费用文件")
        for dp, dns, fns in os.walk(root):
            for f in fns:
                ext = os.path.splitext(f)[1].upper()
                if ext in (".ZYFY", ".FY", ".GSP"):
                    files.append((sub + "\\费用文件", os.path.join(dp, f)))
    return files


def main():
    files = collect()
    print("候选文件:", len(files))
    rows, stat, groups, pending = [], OrderedDict(), OrderedDict(), []
    for kind, p in sorted(files):
        rel = os.path.relpath(p, BASE)
        st = classify(p)
        stat.setdefault(kind, Counter())[st] += 1
        if st != "plain":
            pending.append((rel, st, os.path.getsize(p)))
            continue
        try:
            data = parse_file(p)
        except Exception as e:
            pending.append((rel, "parse_fail:%s" % str(e)[:40], os.path.getsize(p)))
            continue
        if not data:
            continue
        for r in data:
            r["__file"] = rel.replace("\\", "__")
        rows.extend(data)
        groups[rel] = data

    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # 统计：专业分支 = 最近的、不是口径目录的上级目录名
    SKIP_DIRS = {"费用文件", "单价构成", "一般计税", "简易计税", "13清单04定额", "18清单",
                 "计算公式记取措施费单价构成", "增值税(简易计税)", "清单计价", "定额计价工料法"}

    def prof_of(rel):
        parts = rel.split("\\")
        for d in reversed(parts[:-1]):
            if d.startswith("增值税") or d in SKIP_DIRS:
                continue
            return d
        return os.path.splitext(parts[-1])[0]

    prof = Counter()
    for rel in groups:
        prof[prof_of(rel)] += 1
    tabc = Counter(r["__table"] for r in rows)

    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("# 江西2004 序列取费程序（Glodon 明文费用文件抽取）\n\n")
        f.write("源：`D:\\Program Files\\Glodon\\数据库30.0\\江西\\定额库\\江西2004序列定额`（只读）；"
                "脚本 `tools\\extract_fee_2004.py`；明细 `out\\取费程序_江西2004.csv`。\n\n")
        f.write("## 0. 家底统计\n\n| 来源 | 明文 | 加密(00 00 00 01 族) | 解析失败 |\n|---|---|---|---|\n")
        for k, c in stat.items():
            f.write("| %s | %d | %d | %d |\n" % (k, c.get("plain", 0), c.get("encrypted", 0),
                                                 c.get("unknown", 0)))
        f.write("\n- 抽取文件（明文且有记录）：**%d** 个；费用项记录：**%d** 条；表分布：%s\n"
                % (len(groups), len(rows), dict(tabc)))
        f.write("- 专业分支（按 13清单04定额 子目录归并，前 15）：%s\n\n"
                % dict(prof.most_common(15)))
        if pending:
            f.write("### 未抽（标「待核实」，不猜内容）\n\n| 文件 | 原因 | 字节 |\n|---|---|---|\n")
            for rel, st, sz in pending:
                f.write("| `%s` | %s | %d |\n" % (rel, st, sz))
            f.write("\n")
        f.write("## 1. 逐文件取费程序\n\n")
        for fname in sorted(groups):
            f.write("### %s\n\n| 序号 | 费用名称 | 取费基数（表达式） | 基数说明 | 费率 | 计算式 |\n"
                    "|---|---|---|---|---|---|\n" % fname)
            for r in groups[fname]:
                f.write("| %s | %s | `%s` | %s | %s | %s |\n" % (
                    r.get("SequenceNo", ""), r.get("Description", ""), r.get("BaseAmount", ""),
                    r.get("BaseAmountRemark", ""), r.get("CostRatio", ""), r.get("Remark", "")))
            f.write("\n")

    print("CSV=%s rows=%d files=%d" % (OUT_CSV, len(rows), len(groups)))
    print("MD=%s" % OUT_MD)
    for k, c in stat.items():
        print("  %-24s %s" % (k, dict(c)))
    print("  表分布:", dict(tabc))
    print("  待核实:", len(pending))
    for x in pending[:8]:
        print("     ", x[1], x[0])


if __name__ == "__main__":
    main()
