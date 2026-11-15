# -*- coding: utf-8 -*-
"""抽取 Glodon 江西2017 序列定额里的明文「计价程序 / 单价构成 / 费用项字典」。

输入：out\fee_plain 与 out\fee_plain2 下已转 UTF-8 的 GSPModel XML
输出：
  out\取费程序_江西2017.csv      每行一个费用项（含基数表达式、费率、说明）
  out\取费程序_江西2017.md       按文件分组的可读摘要

记录文法（<c:Records Format="1">）：
  <o:Record>用逗号分隔的字段，字符串用 &apos;...&apos; 包裹，空字段留空。
  字段顺序 = TableSchema.c:FieldSchemas 里 FieldKind 0/1/2 声明的顺序。
"""
import csv
import glob
import os
import re

from lxml import etree

SRC_DIRS = [r"D:\dsh\计价软件\out\fee_plain", r"D:\dsh\计价软件\out\fee_plain2"]
OUT_CSV = r"D:\dsh\计价软件\out\取费程序_江西2017.csv"
OUT_MD = r"D:\dsh\计价软件\out\取费程序_江西2017.md"

NS = {"a": "attribute", "c": "collection", "o": "object"}
ROW_FIELDS = ["SummaryID", "PID", "GrossRateTypeID", "CostCode", "SequenceNo",
              "Description", "BaseAmount", "BaseAmountRemark", "CostRatio",
              "InCompeteFlag", "Remark", "IsProtected", "SummaryItemType",
              "Output", "RateDetailID", "RateFieldName", "AmountFieldName",
              "UseType", "IsAmountField"]


def split_record(text):
    """按逗号切分，但 &apos;...&apos; 内的逗号不切。"""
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


def schema_fields(table):
    names = []
    for fs in table.findall("o:TableSchema/c:FieldSchemas/o:FieldSchema", NS):
        name = fs.findtext("a:FieldName", default="", namespaces=NS)
        names.append(name)
    return names


def parse_file(path):
    try:
        tree = etree.parse(path)
    except Exception as exc:
        return None, str(exc)
    root = tree.getroot()
    out = []
    for table in root.findall(".//o:Table", NS):
        tname = table.findtext("o:TableSchema/a:Name", default="", namespaces=NS)
        tdisp = table.findtext("o:TableSchema/a:DisplayName", default="", namespaces=NS)
        fields = schema_fields(table)
        for rec in table.findall("o:TableData/c:Records/o:Record", NS):
            vals = split_record(rec.text or "")
            row = dict(zip(fields, vals))
            row["__table"] = tname
            row["__table_display"] = tdisp
            row["__file"] = os.path.basename(path)
            out.append(row)
    return out, None


def main():
    rows = []
    bad = []
    for d in SRC_DIRS:
        for p in sorted(glob.glob(os.path.join(d, "*"))):
            data, err = parse_file(p)
            if err:
                bad.append((p, err))
                continue
            rows.extend(data or [])

    cols = ["__file", "__table", "SummaryID", "PID", "GrossRateTypeID",
            "CostCode", "SequenceNo", "Description", "BaseAmount",
            "BaseAmountRemark", "CostRatio", "InCompeteFlag", "Remark",
            "SummaryItemType", "Output", "RateDetailID", "RateFieldName",
            "AmountFieldName", "UseType", "IsAmountField"]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("CSV=%s rows=%d files_bad=%d" % (OUT_CSV, len(rows), len(bad)))
    for p, e in bad:
        print("  BAD %s: %s" % (os.path.basename(p), e[:80]))

    # 可读摘要
    groups = {}
    for r in rows:
        groups.setdefault(r["__file"], []).append(r)
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("# 江西2017 取费程序（由 Glodon 明文费用文件抽取）\n\n")
        f.write("源：`D:\\Program Files\\Glodon\\数据库30.0\\江西\\定额库\\"
                "江西2017序列定额`（只读）；\n生成脚本 `tools\\engine\\extract_fee_program.py`；"
                "明细 `out\\取费程序_江西2017.csv`。\n\n")
        for fname in sorted(groups):
            f.write("## %s\n\n| 序号 | 费用名称 | 取费基数（表达式） | 基数说明 | 费率 | 计算式 |\n"
                    "|---|---|---|---|---|---|\n" % fname)
            for r in groups[fname]:
                f.write("| %s | %s | `%s` | %s | %s | %s |\n" % (
                    r.get("SequenceNo", ""), r.get("Description", ""),
                    r.get("BaseAmount", ""), r.get("BaseAmountRemark", ""),
                    r.get("CostRatio", ""), r.get("Remark", "")))
            f.write("\n")
    print("MD=%s" % OUT_MD)
    print("GROUPS=%d" % len(groups))


if __name__ == "__main__":
    main()
