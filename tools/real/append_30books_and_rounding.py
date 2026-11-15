# -*- coding: utf-8 -*-
"""补：30 本构成（13+13+4，另 2 个 .xls）+ 汇总级 4 本金额 + 0.02 舍入口径提示，追加报告。"""
import os, csv
from decimal import Decimal, ROUND_HALF_UP
from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
OUT = os.path.join(ROOT, "out", "real")
REP = os.path.join(OUT, "独立复核_下浮0945_报告.md")
Q = Decimal("0.01")


def q(v):
    return Decimal(v).quantize(Q, rounding=ROUND_HALF_UP)


def num(v):
    try:
        return q(str(v).strip().replace(",", ""))
    except Exception:
        return None


def cs(r):
    return ["" if c is None else str(c).strip() for c in r]


# 汇总级 4 本的关键金额（已由 probe_summary_books.py 定位到合计行）
data = [
    {"book": "单项_审核书版", "sheet": "【单项1】单项工程审核对比表", "送审": Decimal("142423643.05"),
     "审定": Decimal("125768440.21"), "增减": Decimal("-16655202.84"),
     "源": "…（审核书）\\…\\白改黑道路及梧桐大道附属.xlsx 合计行"},
    {"book": "项目_审核书版", "sheet": "【项1】工程审核汇总对比表", "送审": Decimal("142423643.05"),
     "审定": Decimal("125768440.21"), "增减": Decimal("-16655202.84"),
     "源": "…（审核书）\\…（审核）.xlsx 合计行"},
    {"book": "单项_结算审核版", "sheet": "表-03 单项工程招标控制价汇总表", "送审": None,
     "审定": Decimal("113534078.10"), "增减": None,
     "源": "…（结算审核）\\白改黑道路及梧桐大道附属\\白改黑…附属.xlsx 合计行（安全文明 725,123.26 / 规费 1,926,497.08）"},
    {"book": "项目_结算审核版", "sheet": "表-02 建设项目招标控制价汇总表", "送审": None,
     "审定": Decimal("113534078.10"), "增减": None,
     "源": "…（结算审核）\\高新区…（审核）.xlsx 表-02（含表-09 人材机价差 81 行）"},
]
p = os.path.join(OUT, "独立复核_下浮0945_基线_汇总级4本.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["book", "sheet", "送审", "审定", "增减", "源"])
    w.writeheader()
    for r in data:
        w.writerow(r)
print("写出:", p)

# 0.02 口径
base_total = Decimal("110221909.73")
pre_agg = q(base_total * Decimal("1.09"))          # 税基合计×1.09
pre_row = Decimal("120141881.59")                  # 逐本 ×1.09 后求和（脚本实测）
disc_row = pre_row - Decimal("113534078.10")       # 逐本口径的下浮额
disc_theo = q(base_total * Decimal("0.05995"))
print("")
print("税基合计 =", base_total)
print("口径A 逐本先乘后合计：下浮前 =", pre_row, " 下浮额 =", disc_row)
print("口径B 税基合计×1.09 ：下浮前 =", pre_agg, " 下浮额 =", pre_agg - Decimal("113534078.10"))
print("口径C 税基×0.05995  ：下浮额 =", disc_theo)

add = ["", "## 5. 30 本构成（samples\\白改黑 全量清点）", "",
       "| 类别 | 本数 | 说明 |", "|---|---|---|",
       "| 结算审核版（表-04/08/11/12/13） | 13 | 15 个单位工程汇总表齐全，本复核 A 组 |",
       "| 审核书版（【费1】/【分部1】/【措施1】/【其他1】/【人材机2】） | 13 | 送审/审定双值，本复核 B 组 |",
       "| 汇总级（无 一~七） | 4 | 审核书版【单项1】/【项1】、结算审核版 表-03/表-02+09 |",
       "| **xlsx 小计** | **30** | 与 `audit_check.py` 口径一致 |",
       "| 另 .xls | 2 | 竣工结算定案表、增减分析数据（非工作簿模板） |",
       "",
       "汇总级 4 本金额：",
       "",
       "| 工作簿 | 表 | 送审 | 审定 | 增减 |",
       "|---|---|---|---|---|"]
for r in data:
    add.append("| %s | %s | %s | %s | %s |" % (
        r["book"], r["sheet"],
        f"{r['送审']:,}" if r["送审"] is not None else "—",
        f"{r['审定']:,}" if r["审定"] is not None else "—",
        f"{r['增减']:,}" if r["增减"] is not None else "—"))
add += ["",
        "## 6. 一处口径提示（0.02 元，分位舍入）", "",
        "`更正说明` 里「下浮前 120,141,881.61」是**税基合计×1.09**（110,221,909.73×1.09=120,141,881.6057）的合计口径；",
        "而**逐本先 ×1.09 再求和**得 **120,141,881.59**（13 本各自舍入后相加，差 0.02）。",
        "下浮额写作 6,607,803.49 时，与「逐本口径」自洽（120,141,881.59−113,534,078.10=6,607,803.49）；",
        "若保留 120,141,881.61，则下浮额应为 6,607,803.51。**建议文档统一用逐本口径（.59 / .49）**，",
        "或在数字旁注明「合计口径」，避免差 0.02 被对方拿去质疑。", ""]

t = open(REP, encoding="utf-8").read()
i = t.find("\n## 5. 30 本构成")
if i >= 0:
    t = t[:i]
open(REP, "w", encoding="utf-8", newline="").write(t.rstrip() + "\n" + "\n".join(add))
print("报告已追加 §5/§6:", REP)
