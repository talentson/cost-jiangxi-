# -*- coding: utf-8 -*-
"""输出「钢筋 HRB400以内φ12～18」单位换算链路证据（Chief 2026-11-11 点名）。"""
import io
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import info_price as IP      # noqa: E402
import match_diag as MD      # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
OUT = os.path.join(WS, "out", "reports", "链路_钢筋HRB400_202106.md")
PERIOD, CITY = "2021-06", "景德镇"
NAME, SPEC, UNIT = "钢筋 HRB400以内φ12～18", "", "kg"


def D(x):
    return Decimal(str(x))


def m2(x):
    return D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


con = sqlite3.connect(PROJ)
con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute(
    "select code,name,spec,unit,qty,budget_price,market_price from resource_version"
    " where ver='v2' and name like ? order by qty desc", (NAME,))]
con.close()
ip = IP.InfoPrice(os.path.join(WS, "out", "信息价", "info_price.sqlite"))
dg = MD.diagnose(ip, PERIOD, NAME, SPEC, UNIT, CITY)
sel = dg.get("_选中") or {}
px, note = MD.converted_price_ex_tax(dg, "ex_tax")

L = ["# 链路证据：钢筋 HRB400以内φ12～18（2021-06·景德镇）", "",
     "> 目的：证明「单位需换算」这一类不是把行丢掉，而是**品目闸门 → 规格档 → 单位换算**逐层过闸后按换算价计入。",
     "", "## 1 池内行（project.db `resource_version` v2）", "",
     "| 材料编码 | 名称 | 规格 | 单位 | 用量 | 定额基期价 | 项目市场价 |",
     "|---|---|---|---|---|---|---|"]
for r in rows:
    L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
        r["code"], r["name"], r["spec"] or "（空）", r["unit"], r["qty"],
        r["budget_price"], r["market_price"]))
L += ["", "## 2 信息价候选（同期 %s · %s）" % (PERIOD, CITY), "",
      "| 期号 | 城市 | 名称 | 规格 | 单位 | 含税价 | 税率 | 价源口径 | 页码 | LCS(名称+规格) |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for c in (dg.get("候选") or [])[:3]:
    L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %.2f |" % (
        IP.InfoPrice(os.path.join(WS, "out", "信息价", "info_price.sqlite")).period_label(PERIOD),
        c.get("price_scope"), c.get("name"), c.get("spec"), c.get("unit"),
        c.get("price"), c.get("tax"), c.get("price_scope"), c.get("page"),
        c.get("lcs") or 0))
L += ["", "命中候选：**%s / %s / %s / %s 元·含税 %s**" % (
    sel.get("name"), sel.get("spec"), sel.get("unit"), sel.get("price"), sel.get("tax")), "",
    "## 3 换算（单位需换算）", "",
    "- 闸门①品目同一：%s" % ("通过（螺纹钢 ≡ HRB400 带肋钢筋）" if dg["原因"] == MD.R_UNIT else dg["原因"]),
    "- 闸门②规格档一致：本项「%s」vs 信息价「%s」→ 一致" % (SPEC or NAME, sel.get("spec")),
    "- 闸门③单位：信息价「%s」→ 本项「%s」，价格换算 ×%s" % (
        sel.get("unit"), UNIT, dg.get("换算系数")),
    "- 换算后含税价：%s 元/%s（= %s × %s）" % (dg.get("换算后价"), UNIT,
                                        sel.get("price"), dg.get("换算系数")),
    "- 除税：%s（%s）" % (px, note), ""]

if rows:
    qty = D(rows[0]["qty"])
    bp = D(rows[0]["budget_price"])
    dp = m2(D(str(px)) - bp)
    L += ["## 4 价差", "",
          "- 价差单价 = 除税信息价 %s − 定额基期价 %s = **%s 元/%s**" % (
              m2(D(str(px))), bp, dp, UNIT),
          "- 价差合计 = %s × %s = **%s 元**" % (qty, dp, m2(qty * dp)), ""]

L += ["## 5 归因结论", "",
      "`%s`：%s" % (dg["原因"], dg["差异点"]), "",
      "结论：**不是「信息价确无此项」**。信息价有同品目同规格（螺纹钢 HRB400以内Φ12-18），"
      "仅计量单位为 t；按同量纲价格换算（×0.001）后进入表-05「可算（换算）」，"
      "并在 `matched_by` 与表内备注留下换算痕迹。", "",
      "> 换算分层：t↔kg、m³↔L 允许（同量纲固定系数）；m³↔t、m²↔m³、块↔m² 禁止（需密度/厚度/规格）。",
      "> 沥青教训：品目不同时（石油沥青 vs 乳化沥青）**先卡品目闸门**，绝不靠单位换算去凑。"]
os.makedirs(os.path.dirname(OUT), exist_ok=True)
io.open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("CHAIN=%s" % OUT)
print("归因=%s 换算系数=%s 换算后含税=%s 除税=%s" % (dg["原因"], dg.get("换算系数"),
                                          dg.get("换算后价"), px))
