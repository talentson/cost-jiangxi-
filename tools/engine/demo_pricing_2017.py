# -*- coding: utf-8 -*-
"""跑 5 条算例：从 std17_quota 选 5 条不同章节的定额，按 2017 基价法计价，输出对照表。"""
import os
import sqlite3
import sys
from decimal import Decimal

sys.path.insert(0, r"D:\dsh\计价软件\tools\engine")
sys.stdout.reconfigure(encoding="utf-8")
import pricing_2017 as P  # noqa: E402

DB = P.DB
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

rows = con.execute(
    'SELECT "定额编号","名称候选","计量单位","基价","章节" FROM std17_quota '
    'WHERE "基价" IS NOT NULL AND CAST("基价" AS REAL) > 100 ORDER BY CAST("基价" AS REAL) DESC'
).fetchall()
print("候选定额:", len(rows))

picked = []
seen_sec = set()
for r in rows:
    sec = (r["章节"] or "")[:8]
    if sec in seen_sec:
        continue
    seen_sec.add(sec)
    picked.append(r)
    if len(picked) >= 5:
        break
if len(picked) < 5:
    picked = rows[:5]

items = []
for i, r in enumerate(picked):
    items.append((r["定额编号"], r["名称候选"], r["计量单位"], 10 * (i + 1)))

res = P.price("建筑工程", items)
lines = res["lines"]
fee = res["fee"]

# 校验：K 是否等于各项之和
A = sum(Decimal(x.get("人工费", "0")) for x in lines if "error" not in x)
B = sum(Decimal(x.get("材料费", "0")) for x in lines if "error" not in x)
C = sum(Decimal(x.get("机械费", "0")) for x in lines if "error" not in x)
recon = A + B + C + Decimal(fee["E"]) + Decimal(fee["F"]) + Decimal(fee["G"]) + Decimal(fee["H"]) + Decimal(fee["J"])
diff = Decimal(fee["K"]) - recon

out = [f"# 2017 基价法算例（{res['profession']}）", "",
       "> 口径：**定额基价法**（2017 消耗量不可得，按基价拆分的人材机计价）；费率树取自 `out\\取费程序_江西2017.csv`。",
       "", "## 明细", "",
       "| 定额编号 | 名称 | 单位 | 工程量 | 基价 | 合价 | 人工费 | 材料费 | 机械费 |",
       "|---|---|---|---:|---:|---:|---:|---:|---:|"]
for x in lines:
    if "error" in x:
        out.append(f"| {x['定额编号']} | {x['名称']} | - | - | - | 定额未找到 | | | |")
        continue
    out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
        x["定额编号"], x["名称"], x["单位"], x["工程量"], x["基价"], x["合价"], x["人工费"], x["材料费"], x["机械费"]))

out += ["", "## 费用汇总", "", "| 码 | 项目 | 金额 |", "|---|---|---:|"]
names = {"E11": "安全文明环保费", "E12": "临时设施费", "E": "总价措施费", "F": "管理费(含附加税)",
         "G": "利润", "H": "规费", "J": "税金", "K": "工程总造价"}
for k in ("E", "F", "G", "H", "J", "K"):
    out.append(f"| {k} | {names[k]} | {fee[k]} |")

out += ["", "## 自检",
        f"- 人材机合计：A={A} / B={B} / C={C}",
        f"- Σ(A..H)+J = {recon} vs K = {fee['K']}，差 = {diff}（应 0.00）",
        "- 已知边界：未计未计价材料(D)、估价项目(I)、市场价差；不替代 GCCP 的消耗量组价。"]

p = os.path.join(P.WS, "out", "2017基价法算例_20261115.md")
open(p, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
print("\n".join(out[:16]))
print("...")
print("diff:", diff, "->", p)
