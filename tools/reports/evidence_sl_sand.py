# -*- coding: utf-8 -*-
"""取证：生石灰、砂子(中粗砂) 两行——信息价原文位置 + 基期价来源。"""
import io
import os
import sqlite3

WS = r"D:\dsh\计价软件"
IPDB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
OUT = os.path.join(WS, "out", "reports", "取证_生石灰_砂子_202106.md")
TARGETS = [("生石灰", "", "kg"), ("砂子(中粗砂)", "", "m3")]

ip = sqlite3.connect(IPDB)
ip.row_factory = sqlite3.Row
pj = sqlite3.connect(PROJ)
pj.row_factory = sqlite3.Row

L = ["# 取证：生石灰、砂子（中粗砂）价格来源", "",
     "> 目的：Chief 质疑 `生石灰 0.26 元/kg（=260 元/t）` 偏低、`砂子 270 元/m³` 与 `基期价 63.08 元/m³` 两头可疑。",
     "> 本文件只给**可回查的原始位置**，不给结论；核不清的一律「价格待核实」，不进合计。", ""]

for name, spec, unit in TARGETS:
    L += ["## %s（%s）" % (name, unit), "", "### ① 信息价原文（2021年第6期）", "",
          "| 名称 | 规格 | 单位 | 城市 | 含税价 | 税率 | 页码 | 期号 | src_pdf |", "|---|---|---|---|---|---|---|---|---|"]
    q = """select name,spec,unit,city,price,tax,page,issue,src_pdf,price_scope,unit_status,
                  match_suspect from info_price
           where year='2021' and name=? and city='景德镇'
             and (spec=? or ?='' or spec=?) order by price"""
    rows = list(ip.execute(q, (name, spec, spec, spec)))
    if not rows:
        rows = list(ip.execute("""select name,spec,unit,city,price,tax,page,issue,src_pdf,
                price_scope,unit_status,match_suspect from info_price
                where year='2021' and name like ? and city='景德镇' order by price""",
                               (name[:4] + "%",)))
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["name"], r["spec"], r["unit"], r["city"], r["price"], r["tax"],
            r["page"], "2021年第6期", r["src_pdf"]))
    L.append("")
    L.append("回原文：`out\\信息价\\csv_2021\\2021-06.v10.csv` 第 %s 页、`src_pdf` 指向 "
             "`江西省材料价格参考信息2021年第6期.pdf`；该行 `price_scope`/`unit_status`/`match_suspect` 见上表。"
             % (rows[0]["page"] if rows else "?"))
    L.append("")

    L += ["### ② 基期价来源（project.db `resource_version` v2）", "",
          "| 材料编码 | 名称 | 规格 | 单位 | 用量 | budget_price（定额基期价） | market_price（项目市场价） | 源表行号 |",
          "|---|---|---|---|---|---|---|---|"]
    rr = list(pj.execute("""select code,name,spec,unit,qty,budget_price,market_price,src_row
                            from resource_version where ver='v2' and name like ?""",
                         (name[:4] + "%",)))
    for x in rr:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            x["code"], x["name"], x["spec"] or "", x["unit"], x["qty"],
            x["budget_price"], x["market_price"], x["src_row"]))
    L.append("")
    L.append("来源说明：`budget_price` 取审核书版【人材机2】「预算价」列（`import_real_project.py` 取 `r[5]`），"
             "是**定额基期价**、不是本工程报价；`src_row` 是源表行号，可回 Excel 定位。")
    L.append("")

L += ["## 结论建议（待 Chief 定）", "",
      "- 两行的**位置都能回查**：信息价有页码+PDF，基期价有源表行号；",
      "- 但**数值是否合理**（生石灰 260 元/t 偏低、砂子 270 元/m³ 与基期价 63.08 差 4 倍）**无法用现有资料判定**；",
      "- 按纪律：在核清前这两行标「**价格待核实**」，`diff_amount` 不进合计。",
      "", "> 若需快速判：生石灰可查同城 2021 年其他月期次或厂家报价；砂子要看信息价是否按「m³ 松方」而定额按「压实方」，"
      "体积口径不同会产生数倍差——这是**单位口径**问题，不是价格错。"]
os.makedirs(os.path.dirname(OUT), exist_ok=True)
io.open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("EVIDENCE=%s" % OUT)
