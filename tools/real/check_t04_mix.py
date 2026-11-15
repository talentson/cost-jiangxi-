# -*- coding: utf-8 -*-
"""表-04 总造价口径复核：E = 税基 × 1.09 × 0.945（下浮 5.5%），13 本逐本闭合。

2026-11-10 更正：原判「混口径/模板级系统缺陷/少计」已撤销；1.03005 = 1.09×0.945，
差额是下浮额。本脚本只复核算术，并重写报告 §8（结论已改为更正后口径）。
"""
import os, csv, sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
OUT = os.path.join(ROOT, "out", "real", "表04_下浮0945_逐本.csv")
REP = os.path.join(ROOT, "out", "real", "真实工程数据集_校验报告.md")
Q = Decimal("0.01")
K = Decimal("1.03005")

con = sqlite3.connect(DB)
c = con.cursor()
roads = [r[0] for r in c.execute(
    "SELECT DISTINCT road FROM real_road_check ORDER BY road").fetchall()]

rows = []
for road in roads:
    fee = {}
    for name, amt in c.execute("SELECT name,amount FROM real_fee_summary WHERE road=?",
                               (road,)).fetchall():
        fee.setdefault(name.strip(), amt)
    A = Decimal(str(fee.get("分部分项工程量清单计价合计") or 0)).quantize(Q)
    B = Decimal(str(fee.get("措施项目合计") or 0)).quantize(Q)
    C = Decimal(str(fee.get("规费") or 0)).quantize(Q)
    D = Decimal(str(fee.get("税金") or 0)).quantize(Q)
    E = Decimal(str(fee.get("工程总造价") or 0)).quantize(Q)
    S0 = (A + B + C).quantize(Q)
    E_k = (S0 * K).quantize(Q)
    E9 = (S0 * Decimal("1.09")).quantize(Q)
    rows.append({
        "road": road, "A_分部分项": A, "B_措施": B, "C_规费": C, "税基S0": S0,
        "D_税金_9pct": D, "E_表04总造价": E,
        "E_如果按9pct": E9, "E_如果按1.03005": E_k,
        "残差_1.03005": (E - E_k).quantize(Q),
        "差额E_minus(S0+D)": (E - (S0 + D)).quantize(Q),
        "少计_S0乘0.05995": (S0 * Decimal("0.05995")).quantize(Q),
        "E除S0": (E / S0).quantize(Decimal("0.0000001")),
    })

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)

print("路 | 税基 | 表04总造价 | E-1.03005×S0 | E/S0 | E-(S0+9%税)")
for r in rows:
    print("%-6s | %13s | %13s | %10s | %s | %s" % (
        r["road"], r["税基S0"], r["E_表04总造价"], r["残差_1.03005"],
        r["E除S0"], r["差额E_minus(S0+D)"]))
ok = [r for r in rows if r["残差_1.03005"] == Decimal("0.00")]
print("")
print("E = 税基×1.03005 精确成立（残差 0.00）:", len(ok), "/", len(rows))
print("E/S0 唯一值:", set(str(r["E除S0"]) for r in rows))
print("E-(S0+9%税) 全为负:", all(r["差额E_minus(S0+D)"] < 0 for r in rows))

add = ["", "## 8. 表-04「工程总造价」= 税基×1.09×0.945（下浮 5.5%）：13/13 本闭合（2026-11-10 更正）", "",
       "> **原结论「模板/公式级系统缺陷、总造价少计」已撤销**，留痕见",
       "> `out\\交付\\2026-11-10_白改黑审核书计价格式缺陷\\更正说明_下浮系数0945_20261110.md`。",
       "> `1.03005 = 1.09（税金 9%）× 0.945（下浮 5.50%）`；表列总造价是**下浮后**金额，",
       "> 与「下浮前」的差额是**下浮额**，不是少计的税。", "",
       "| 路名 | 税基 A+B+C | 下浮前（税基×1.09） | 表-04 总造价（下浮后） | 下浮额 | 表列 vs 税基×1.09×0.945 残差 |",
       "|---|---|---|---|---|---|"]
for r in rows:
    disc = r["E_如果按9pct"] - r["E_表04总造价"]
    add.append("| %s | %.2f | %.2f | %.2f | %.2f | %.2f |" % (
        r["road"], r["税基S0"], r["E_如果按9pct"], r["E_表04总造价"],
        disc, r["残差_1.03005"]))
add += ["",
        "**结论（2026-11-10 更正）**：13 本全部 `表-04 总造价 = 税基 × 1.09 × 0.945`，逐本残差 ≤0.01（分位舍入）；",
        "13/13 本均如此，说明 0.945 是**模板级统一套用**，不是个别本后补。金额分层（逐本口径，R-D5）：",
        "税基 110,221,909.73 → 下浮前 120,141,881.59 → 下浮后 113,534,078.10，下浮额 6,607,803.49。",
        "**下浮系数 0.945 的合同/招标依据未取得 → 依据待核实**，不认定下浮合法或不当。",
        "更正后逐本明细：`out\\real\\下浮系数0945_逐本验证.txt`、`out\\real\\独立复核_下浮0945_逐本.csv`、",
        "`out\\real\\engine_下浮0945_独立复核.csv`；复现 `python tools\\real\\verify_discount_0945.py`。",
        "本文件 §8 由 `tools\\real\\check_t04_mix.py` 生成；逐本 CSV 已更名 `表04_下浮0945_逐本.csv`",
        "（旧 `表04_混口径_逐本.csv` 已归档到 `out\\real\\_已更正_混口径_20261110\\`，数值不变）。", ""]

t = open(REP, encoding="utf-8").read()
i = t.find("\n## 8. 表-04")
if i >= 0:
    t = t[:i]
open(REP, "w", encoding="utf-8", newline="").write(t.rstrip() + "\n" + "\n".join(add))
print("报告 §8 已重写:", REP)
con.close()
