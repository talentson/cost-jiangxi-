# -*- coding: utf-8 -*-
"""生成《覆盖统计》md：参考库、标准编码、定额条目、组价覆盖率一次算清。"""
import datetime
import os
import sqlite3
import sys

sys.path.insert(0, r"D:\dsh\计价软件")
sys.path.insert(0, r"D:\dsh\计价软件\_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")
from tools.engine.bill_similar import similar_bills  # noqa: E402
from tools.engine.plan_price import plans_for  # noqa: E402

DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
OUT = r"D:\dsh\计价软件\docs\reference\覆盖统计.md"

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
q = lambda s: con.execute(s).fetchone()[0]

pairs = q("SELECT COUNT(*) FROM bill_quota_ref_all")
bills = q("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_ref_all")
multi = q("""SELECT COUNT(*) FROM (SELECT 清单编码 FROM bill_quota_ref_all
             GROUP BY 清单编码 HAVING COUNT(DISTINCT 定额编号) >= 2)""")
withf = q("SELECT COUNT(*) FROM bill_quota_ref_all WHERE trim(ifnull(项目特征,''))<>''")
pref = con.execute(
    "SELECT substr(replace(清单编码,'-',''),1,2) p, COUNT(*) FROM bill_quota_ref_all GROUP BY p "
    "ORDER BY 2 DESC").fetchall()
std = q("SELECT COUNT(DISTINCT substr(\"项目编码\",1,9)) FROM std13_bill")
std2 = q("SELECT COUNT(*) FROM std13_bill_std")
a17 = q("SELECT COUNT(*) FROM std17_item_v2 WHERE trust='A'")
a17_rc = q("SELECT COUNT(*) FROM std17_item_v2 WHERE trust='A' AND 材料费 IS NOT NULL")

gbq_rows = q("SELECT COUNT(*) FROM gbq_project_boq")
gbq_feat = q("SELECT COUNT(*) FROM gbq_project_boq WHERE trim(ifnull(项目特征,''))<>''")
codes01 = [r[0] for r in con.execute(
    'SELECT DISTINCT "项目编码" FROM std13_bill WHERE "项目编码" LIKE "01%"')]
con.close()

sample = codes01[:150]
have = sum(1 for c in sample if plans_for(c))
multi_s = sum(1 for c in sample if len(plans_for(c)) >= 2)
sim_only = sum(1 for c in sample if not plans_for(c) and similar_bills(c, "", "", k=1))

# 分层抽样：按章（前 4 位）各取 20 条，避免只测开头几章
chapters = sorted({c[:4] for c in codes01})
strat = []
for ch in chapters:
    cs = [c for c in codes01 if c.startswith(ch)][:20]
    if not cs:
        continue
    h = sum(1 for c in cs if plans_for(c))
    strat.append((ch, h, len(cs)))


lines = [
    "# 覆盖统计（自动生成）",
    "",
    f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
    f"- 数据源：`{DB}`（只读）",
    "",
    "## 一、参考库（表-09 历史套法）",
    "",
    "| 指标 | 数值 |",
    "|---|---|",
    f"| 清单→定额 配对数 | **{pairs}** |",
    f"| 覆盖清单编码 | **{bills}** 条 |",
    f"| 可多套法清单（≥2 子目） | **{multi}** 条 |",
    f"| 带项目特征的配对 | **{withf}** 对 |",
    "",
    "按专业前缀：" + "，".join(f"{p} {n} 对" for p, n in pref[:6]),
    "",
    "## 二、标准清单编码",
    "",
    "| 来源 | 条数 |",
    "|---|---|",
    f"| std13_bill（本地 13 清单库，9 位去重） | {std} |",
    f"| std13_bill_std（多部计量规范 OCR 补缺口） | {std2} |",
    "",
    "## 三、2017 定额条目",
    "",
    "| 指标 | 数值 |",
    "|---|---|",
    f"| A 级条目 | {a17} |",
    f"| 其中人材机齐全 | {a17_rc}（{a17_rc / a17:.1%}） |",
    "",
    "## 四、组价方案覆盖率（房建 01* 前 150 条标准编码）",
    "",
    f"- 有历史套法：**{have} / {len(sample)} = {have / len(sample):.1%}**",
    f"- 其中 ≥2 套法：**{multi_s}** 条",
    f"- 无套法但有相似历史清单：**{sim_only}** 条"
    f"（{sim_only/len(sample):.1%}）",
    "",
    "### 分层抽样（按章各取 20 条）",
    "",
    "| 章 | 有套法 | 抽样 | 覆盖 |",
    "|---|---|---|---|",
] + ["| %s | %d | %d | %.0f%% |" % (ch, h, n, 100.0 * h / n) for ch, h, n in strat] + [
    "",
    "## 五、GBQ 工程清单（80 本）",
    "",
    f"- 清单行：**{gbq_rows}**（带特征 {gbq_feat}）",
    "- 编码标准命中率与缺口见 `docs/reference/GBQ工程清单体检.md`",
    "",
    "## 六、OCR 资产",
    "",
    "| 文档 | 页数 | 产出 |",
    "|---|---|---|",
    "| GB50500-2013 计价规范 | 122 | 430 条条文索引（docs/reference/GB50500_条文索引.md） |",
    "| GB50854-2013 房建计量规范 | 132 | 447 个编码（407 已在库，40 补入 std13_bill_std） |",
]
open(OUT, "w", encoding="utf-8").write("\n".join(lines))
print("写出", OUT)
print(f"配对 {pairs}｜清单 {bills}｜多套法 {multi}｜房建抽样覆盖 {have}/{len(sample)} = {have/len(sample):.1%}")
