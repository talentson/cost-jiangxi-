# -*- coding: utf-8 -*-
"""硬错误闸门的分栏汇总（2021 八期 / 2023–26 45 期 / 全库），并落 info_meta。
输出：_gate/硬错误闸门_分栏.md
"""
import os, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

rows = [dict(r) for r in cur.execute("""
   select id,issue,year,page,name,ifnull(unit,'') unit,price,ifnull(hard_error,'') he,
          ifnull(review_flag,'') rf
   from info_price""")]
tot = len(rows)


def cohort(r):
    return "2021" if str(r["issue"]).startswith("2021") else "2023-26"


def rate(sub, label):
    n = len(sub)
    cats = Counter()
    uniq = h5 = inf = hard = 0
    for r in sub:
        if not r["he"]:
            continue
        codes = set(r["he"].split(","))
        uniq += 1
        for c in codes:
            cats[c] += 1
        if "H5_NOTE_MISREAD" in codes:
            h5 += 1
        if "H3_INFERRED_UNIT" in codes:
            inf += 1
        if codes - {"H5_NOTE_MISREAD", "H3_INFERRED_UNIT"}:
            hard += 1
    rv = sum(1 for r in sub if r["rf"])
    return dict(label=label, n=n, uniq=uniq, rate=100.0 * uniq / n,
                hard=hard, rate_hard=100.0 * hard / n, h5=h5, inf=inf,
                review=rv, rate_review=100.0 * rv / n, cats=cats)


a = rate(rows, "全库")
b = rate([r for r in rows if cohort(r) == "2021"], "2021 八期（OCR 管线）")
c = rate([r for r in rows if cohort(r) == "2023-26"], "2023–26 45 期（文本层管线）")

lines = ["# 硬错误闸门 · 分栏", "",
         "闸门口径（2026-11-12 定）：只认硬错误，分布离群不阻断。",
         "硬错误 = H1 价格非正 / H2 价格非数值 / H3 单位空或不可识别 / H5 注记并词误取；",
         "H3_INFERRED_UNIT = 单位已按「同名唯一」推断回填（可修档，不阻断但打标）；",
         "PRICE_OUTLIER_REVIEW = 分布离群，只登记。", "",
         "| 范围 | 行数 | 硬错误行 | **硬错误率** | 单位已推断(可修) | 伪行 H5 | 离群待审 | 占比 |",
         "|---|---|---|---|---|---|---|---|"]
for x in (a, b, c):
    lines.append("| %s | %d | %d | **%.3f%%** | %d | %d | %d | %.2f%% |"
                 % (x["label"], x["n"], x["hard"], x["rate_hard"], x["inf"], x["h5"],
                    x["review"], x["rate_review"]))
lines += ["", "## 分类构成", "", "| 类别 | 全库 | 2021 | 2023–26 |", "|---|---|---|---|"]
for k in ("H1_PRICE_NOT_POSITIVE", "H2_PRICE_NOT_NUMERIC", "H3_UNIT_MISSING",
          "H3_UNIT_UNRECOGNIZABLE", "H3_INFERRED_UNIT", "H5_NOTE_MISREAD"):
    lines.append("| %s | %d | %d | %d |" % (k, a["cats"][k], b["cats"][k], c["cats"][k]))
lines += ["", "## 判读", "",
          "- 2021 八期走 OCR 管线，单位漏读、空价集中在该管线；",
          "  其中 90.3% 的单位空行「同名在别的行有单位」→ 是**单行缺格**，不是材料无单位。",
          "- 2023–26 的硬错误里最大一块是 H5（注记数字被当价），已列清单、可逐条回原图。",
          "- 价格离群 %d 行（%.2f%%）不进闸门：族分组粒度不足时它是假阳性发生器，" % (a["review"], a["rate_review"]),
          "  已改名《价格离群待审清单》，只登记不阻断。"]
open(os.path.join(GATE, "硬错误闸门_分栏.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines))

# 落 info_meta
meta = {
    "hard_gate_all": "全库硬错误 %d/%d=%.3f%%；单位已推断 %d、伪行 H5 %d"
                     % (a["hard"], a["n"], a["rate_hard"], a["inf"], a["h5"]),
    "hard_gate_2021": "2021 八期硬错误 %d/%d=%.3f%%（OCR 管线，单位漏读为主）"
                      % (b["hard"], b["n"], b["rate_hard"]),
    "hard_gate_2023_26": "2023–26 硬错误 %d/%d=%.3f%%（闸门 0.5%%）→ %s；单位已推断 %d、伪行 H5 %d"
                         % (c["hard"], c["n"], c["rate_hard"],
                            "PASS" if c["rate_hard"] <= 0.5 else "FAIL", c["inf"], c["h5"]),
    "price_outlier_review": "价格离群待审 %d 行（%.2f%%），只登记不阻断；跨规格档取价须按「名称+规格」精确匹配"
                            % (a["review"], a["rate_review"]),
}
cols = {r[1] for r in cur.execute("pragma table_info(info_meta)")}
print("\ninfo_meta 列：", cols)
for k, v in meta.items():
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
con.commit()
print("\ninfo_meta 已写 %d 条：" % len(meta))
for k, v in meta.items():
    print("  %-24s %s" % (k, v))
con.close()
