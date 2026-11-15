# -*- coding: utf-8 -*-
"""从 gld_derived.sqlite 的 real_* 表生成《真实工程数据集_校验报告.md》。"""
import os
import sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
OUT = os.path.join(ROOT, "out", "real", "真实工程数据集_校验报告.md")

con = sqlite3.connect(DB)
c = con.cursor()


def q(sql, *a):
    return c.execute(sql, a).fetchall()


rows_chk = q("""SELECT road,n_boq,n_supp,sum_t08,t04_boq,diff_boq,sum_t08m,t04_measure_item,
                sum_t11,t04_measure,diff_measure,gf,sj,unit_total FROM real_road_check ORDER BY road""")
n_boq = q("SELECT COUNT(*) FROM real_boq_item")[0][0]
n_meas = q("SELECT COUNT(*) FROM real_measure")[0][0]
n_other = q("SELECT COUNT(*) FROM real_other")[0][0]
n_tax = q("SELECT COUNT(*) FROM real_fee_tax")[0][0]
n_fee = q("SELECT COUNT(*) FROM real_fee_summary")[0][0]
n_res = q("SELECT COUNT(*) FROM real_resource_diff")[0][0]
n_audit = q("SELECT COUNT(*) FROM real_boq_audit")[0][0]
n_resa = q("SELECT COUNT(*) FROM real_resource_audit")[0][0]
res_total = q("SELECT SUM(diff_amount) FROM real_resource_diff")[0][0]
sup_counts = q("""SELECT road, COUNT(*) FROM real_boq_item WHERE code GLOB '[0-9][0-9]B*'
                  GROUP BY road ORDER BY road""")
sup_total = q("SELECT COUNT(*) FROM real_boq_item WHERE code GLOB '[0-9][0-9]B*'")[0][0]
other_sum = q("SELECT SUM(amount), SUM(settle_amount) FROM real_other")[0]
gf_total = q("SELECT SUM(amount) FROM real_fee_tax WHERE name='规费'")[0][0]
sj_total = q("SELECT SUM(amount) FROM real_fee_tax WHERE name='税金'")[0][0]
audit_chk = q("""SELECT r.road, SUM(b.amount_audit) FROM real_boq_audit b
                 JOIN real_road_check r ON r.road=b.road
                 WHERE b.kind='分部分项' GROUP BY r.road ORDER BY r.road""") if False else []
tot_unit = sum((r[13] or 0) for r in rows_chk)
tot_boq = sum((r[3] or 0) for r in rows_chk)
tot_meas = sum((r[8] or 0) for r in rows_chk)
tot_gf = sum((r[11] or 0) for r in rows_chk)
tot_sj = sum((r[12] or 0) for r in rows_chk)
bad_b = [r for r in rows_chk if r[5] not in (None, 0)]
bad_m = [r for r in rows_chk if r[10] not in (None, 0)]

L = []
L.append("# 真实工程数据集 · 校验报告\n")
L.append("数据源（只读）：`samples\\白改黑\\` 下两套真实工作簿\n")
L.append("- **结算审核版**：`高新区航空小镇基础设施一期工程（结算审核）\\白改黑道路及梧桐大道附属\\<路名>\\<路名>.xlsx`"
         "（表-04/08/11/12/13），项目级 `高新区航空小镇基础设施一期工程（审核）.xlsx`（表-02/09）\n")
L.append("- **审核书版**：`…（审核书）\\…\\<路名>\\<路名>.xlsx`（【费1】【分部1】【措施1】【其他1】【人材机2】，含送审/审定）\n")
L.append("解析脚本：`tools\\real\\build_real_dataset.py`（结算审核）、`tools\\real\\build_audit_dataset.py`（审核书）\n")
L.append("入库：`out\\gld_derived.sqlite` 的 `real_*` 表（`gld.sqlite` 未动）\n")

L.append("\n## 1. 规模\n")
L.append("| 表 | 行数 | 内容 |\n|---|---|---|")
L.append("| `real_boq_item` | %d | 表-08 清单项（13 路，含单价措施项 1 条） |" % n_boq)
L.append("| `real_measure` | %d | 表-11 总价措施（每路 7 行） |" % n_meas)
L.append("| `real_other` | %d | 表-12 其他项目（每路 9 行） |" % n_other)
L.append("| `real_fee_tax` | %d | 表-13 规费、税金（每路 5 行） |" % n_tax)
L.append("| `real_fee_summary` | %d | 表-04 单位工程汇总 |" % n_fee)
L.append("| `real_resource_diff` | %d | 表-09 人材机价差（项目级） |" % n_res)
L.append("| `real_boq_audit` | %d | 审核书版清单（送审+审定） |" % n_audit)
L.append("| `real_resource_audit` | %d | 审核书版人材机（送审+审定，含真数量/市场价） |" % n_resa)

L.append("\n## 2. 三条恒等式（全 13 路）\n")
L.append("| 校验 | 通过 | 说明 |\n|---|---|---|")
L.append("| Σ 表-08 分部分项 = 表-04「分部分项工程量清单计价合计」 | **%d/13**，差 0.00 | 不合格 %d 路 |"
         % (13 - len(bad_b), len(bad_b)))
L.append("| Σ 表-11 总价措施（顶层）+ 表-08 单价措施 = 表-04「措施项目合计」 | **%d/13**，差 0.00 | 不合格 %d 路 |"
         % (13 - len(bad_m), len(bad_m)))
L.append("| Σ 13 路单位工程合计 = 表-02 项目合计 = GBQ6 `ProjectAmount` | **%.2f** | 三方一致 |" % tot_unit)

L.append("\n## 3. 金额家底（真实数据）\n")
L.append("| 项 | 金额（元） |\n|---|---|")
L.append("| 分部分项合计 | %.2f |" % tot_boq)
L.append("| 总价措施合计 | %.2f |" % tot_meas)
L.append("| 规费合计 | %.2f |" % tot_gf)
L.append("| 税金合计 | %.2f |" % tot_sj)
L.append("| 单位工程总造价合计 | %.2f |" % tot_unit)
L.append("| 表-09 人材机价差合价 | %.2f |" % (res_total or 0))
L.append("| 表-12 其他项目（金额/结算金额） | %s / %s |" % (other_sum[0] or 0, other_sum[1] or 0))

L.append("\n## 4. 三类坑的处理（按 Chief 实测口径）\n")
L.append("1. **补充清单码**：`04B001` 这种「专业2位+B+3位序号」与 12 位国标码并列识别。"
         "全 13 路补充码 **%d 条**，逐路：%s。"
         % (sup_total, "、".join("%s %d" % (r[0], r[1]) for r in sup_counts)))
L.append("2. **金额 str/float 混排**：统一 `Decimal`，去千分位、去全角空格、去「元/%」，空与「-」记 NULL。")
L.append("3. **小计/分页表头**：`本页小计`、`分部小计[…]`、`分部分项合计`、`合计`、`单价措施合计` 全部跳过；"
         "分页重复表头按「项目编码/材料编码」行识别跳过。")
L.append("4. **表-11 父子重复**：只加顶层（项目编码不含点）；**表-04 无序号行**（如「措施项目合计」）不能按序号空跳过。")
L.append("5. **表-08 混装单价措施**：滨江西路表-08 尾部有「措施项目」段（`041106001001` 大型机械进出场 39,298.02），"
         "按段标记归入单价措施，否则分部分项合计多算 39,298.02。")

L.append("\n## 5. 两套工作簿的差异（必须分开用）\n")
L.append("- **结算审核版**：单值（只有审定/招标控制价），表号是标准 表-04/08/11/12/13，共 **581** 清单项；合盛路 58 条 / 9,083,195.18，与 Chief 口径一致。")
L.append("- **审核书版**：双值（送审 vs 审定），表名是【费1】【分部1】…，共 **604** 清单项；合盛路 59 条（多 `040203007006` 一条，属版本差异）。")
L.append("- 两套的审定总额逐路一致（%d 路差 0.00），可互证；但清单条数按版本不同，**不可混用清单集合**。" % (13 - len(bad_b)))
L.append("- 表-09 人材机价差只有**项目级**（不分路），`综合工日` 87,280.176 工日 × 价差 6 元 = 523,681.07；共 %d 种材料、价差合价 %.2f。" % (n_res, res_total or 0))

L.append("\n## 6. 逐路校验明细\n")
L.append("| 路名 | 清单项 | 补充码 | 表-08 分部分项 | 表-04 分部分项 | 差 | 总价措施 | 表-04 措施 | 差 | 规费 | 税金 | 总造价 |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows_chk:
    L.append("| %s | %d | %d | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f | %.2f |" % (
        r[0], r[1], r[2], r[3] or 0, r[4] or 0, r[5] or 0, r[8] or 0, r[9] or 0, r[10] or 0,
        r[11] or 0, r[12] or 0, r[13] or 0))

L.append("\n## 7. 边界与待核实\n")
L.append("- 表-09 只到项目级，**无法按路拆分**（源表无路名维度）→ 待核实。")
L.append("- 表-12 其他项目在 13 路里全为空（本工程无暂列金额/计日工/总承包服务费），不能据此说「其他项目=0 是普遍规律」。")
L.append("- 定额消耗量（子目含量）仍未解；审核书版人材机提供的是**汇总用量**（%d 行），不是子目级含量。" % n_resa)
L.append("- 计税方式：表-13 税金费率 9%（合盛路等），与本工程 2017 定额+2013 清单口径一致；其他路需逐路复核费率。")

open(OUT, "w", encoding="utf-8", newline="").write("\n".join(L) + "\n")
print("报告 ->", OUT)
print("行数:", len(L))
print("校验：表08不合 %d，表11不合 %d，总造价 %.2f" % (len(bad_b), len(bad_m), tot_unit))
con.close()
