# -*- coding: utf-8 -*-
"""用计价数据交付的 GBQ7 对象流结构件，独立复核三件事：
  ① 37 个取费基名在模板工程字段流里的命中/未命中（未命中是否正好是 Norm*/ConstructMeasure/NormOther）
  ② 34 个 .gxt 表名命中情况，并区分「表引用 / 字段级 / 库表」
  ③ 294 条计算表达式里的 `GBQ4BidCostByID(<代号>,…)` 代号分布（只作线索，不当公式）

输入：out\\engine\\gbq7_对象流_字段中文名配对.csv、gbq7_对象流_全部UTF16串.csv、gbq7_计算表达式串.csv
输出：out\\engine\\gbq7_schema_coverage.csv / .json、gld_table_map_gbq7.csv（原映射加「流命中」列）
复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\37_check_gbq_schema_coverage.py
"""
import csv
import io
import json
import re
import sys
import pathlib
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "engine"

LIB_TABLES = {"ZGCL", "ZYCL", "XPSCL", "FBRCL", "CBRCL"}


def main():
    pairs = list(csv.DictReader(open(OUT / "gbq7_对象流_字段中文名配对.csv", encoding="utf-8-sig")))
    strings = list(csv.DictReader(open(OUT / "gbq7_对象流_全部UTF16串.csv", encoding="utf-8-sig")))
    exprs = list(csv.DictReader(open(OUT / "gbq7_计算表达式串.csv", encoding="utf-8-sig")))

    identifiers = {r["字段名"] for r in pairs}
    cn_map = {r["字段名"]: r["中文名"] for r in pairs}
    all_strings = {r["字符串"] for r in strings}
    print("字段配对 %d 行（唯一字段 %d），UTF16 串 %d 行（唯一 %d），表达式 %d 行"
          % (len(pairs), len(identifiers), len(strings), len(all_strings), len(exprs)))

    # ① 取费基名覆盖
    fee_rows = list(csv.DictReader(open(OUT / "gbq_fee_field_map.csv", encoding="utf-8-sig")))
    fee_cov = []
    for r in fee_rows:
        base = r["广联达基名"]
        e_rate, e_amount, e_base = r["费率字段"], r["金额字段"], r["基数字段"]
        hits = [x for x in (base, e_rate, e_amount, e_base) if x and x in identifiers]
        fee_cov.append({"类型": "取费基名", "名称": base, "引擎字段": r["引擎字段"],
                        "置信度": r["置信度"],
                        "命中": "是" if hits else "否", "命中字段": "/".join(hits),
                        "中文名(对象流)": cn_map.get(base, "")})
    hit = sum(1 for r in fee_cov if r["命中"] == "是")
    miss = [r for r in fee_cov if r["命中"] == "否"]
    print("\n① 取费基名命中 %d/%d；未命中 %d 个：%s"
          % (hit, len(fee_cov), len(miss), ", ".join(r["名称"] for r in miss)))
    print("   未命中项置信度分布:", dict(Counter(r["置信度"] for r in miss)))

    # ② 表名覆盖
    tab_rows = list(csv.DictReader(open(OUT / "gld_table_map.csv", encoding="utf-8-sig")))
    tab_cov = []
    for r in tab_rows:
        t = r["GSP表"]
        short = t.split(":")[-1]
        # 全名按「表名 token」匹配：前面不能是标识符字符，后面必须是 . 空格 ) ] , ; 或结尾，
        # 这样 FBFX:BQItem 不会误吃 FBFX:BQItemRate 的子串
        pat = re.compile(r"(?<![A-Za-z0-9_:])" + re.escape(t) + r"(?=[.\s\)\],;]|$)")
        full_hits = [s for s in all_strings if pat.search(s)]
        if full_hits:
            cat, hits = "表引用命中", [t]
        elif short in identifiers or short in all_strings:
            cat, hits = "字段级命中（流里是字段不是表引用）", [short]
        elif t in LIB_TABLES or short in LIB_TABLES:
            cat, hits = "库表（不在工程文件内）", []
        else:
            cat, hits = "未命中", []
        tab_cov.append({"类型": "GSP表", "名称": t, "引擎实体": r["引擎实体"],
                        "置信度": r["置信度"], "命中": "是" if hits else "否",
                        "命中类别": cat, "命中字段": "/".join(hits)})
    print("\n② 表名：")
    for k, v in Counter(r["命中类别"] for r in tab_cov).most_common():
        print("   %-32s %d" % (k, v))
    print("   表引用命中的 12 个:", ", ".join(r["名称"] for r in tab_cov
                                         if r["命中类别"] == "表引用命中"))

    # ③ 表达式里的费用项代号（线索，未验证）
    codes = Counter()
    for r in exprs:
        for m in re.finditer(r"GBQ4BidCostByID\(\s*(\d+)", r["表达式"]):
            codes[m.group(1)] += 1
    print("\n③ GBQ4BidCostByID 出现 %d 次，代号 %d 个: %s"
          % (sum(codes.values()), len(codes),
             ", ".join("%s(%d)" % (k, v) for k, v in codes.most_common(20))))
    fn_counter = Counter()
    for r in exprs:
        for m in re.finditer(r"([A-Za-z_][A-Za-z0-9_.]*)", r["表达式"]):
            fn_counter[m.group(1)] += 1
    print("   高频标识:", ", ".join("%s(%d)" % (k, v) for k, v in fn_counter.most_common(8)))

    # 输出
    FIELDS = ["类型", "名称", "引擎字段", "置信度", "命中", "命中类别", "命中字段", "说明"]
    with open(OUT / "gbq7_schema_coverage.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in fee_cov:
            w.writerow({"类型": r["类型"], "名称": r["名称"], "引擎字段": r["引擎字段"],
                        "置信度": r["置信度"], "命中": r["命中"], "命中类别": "字段名命中" if r["命中"] == "是" else "未命中",
                        "命中字段": r["命中字段"], "说明": r["中文名(对象流)"]})
        for r in tab_cov:
            w.writerow({"类型": r["类型"], "名称": r["名称"], "引擎字段": r["引擎实体"],
                        "置信度": r["置信度"], "命中": r["命中"], "命中类别": r["命中类别"],
                        "命中字段": r["命中字段"], "说明": ""})
    # 原映射 + 流命中列
    cov_by_name = {r["名称"]: r for r in tab_cov}
    with open(OUT / "gld_table_map_gbq7.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(tab_rows[0].keys()) + ["gbq7_流命中", "命中证据"])
        w.writeheader()
        for r in tab_rows:
            c = cov_by_name.get(r["GSP表"], {})
            row = dict(r)
            row["gbq7_流命中"] = c.get("命中", "")
            row["命中证据"] = c.get("命中类别", "")
            w.writerow(row)
    report = {
        "输入": {"字段配对行": len(pairs), "唯一字段": len(identifiers),
                 "UTF16串行": len(strings), "唯一串": len(all_strings), "表达式行": len(exprs)},
        "取费基名覆盖": {"总数": len(fee_cov), "命中": hit, "未命中": len(miss),
                        "未命中清单": [r["名称"] for r in miss],
                        "未命中置信度": dict(Counter(r["置信度"] for r in miss))},
        "表名覆盖": dict(Counter(r["命中类别"] for r in tab_cov)),
        "表达式费用项代号": dict(codes),
        "口径": "命中=模板工程对象流里出现该字段名；类型字段（FieldKind/DataType）未解，一律待核实；"
                "GBQ4BidCostByID 代号是广联达表达式方言，未验证，不作计价公式",
        "明细": {"取费基名": fee_cov, "GSP表": tab_cov},
    }
    (OUT / "gbq7_schema_coverage.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n输出:", OUT / "gbq7_schema_coverage.csv", "|", OUT / "gld_table_map_gbq7.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
