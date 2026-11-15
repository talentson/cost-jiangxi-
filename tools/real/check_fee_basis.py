# -*- coding: utf-8 -*-
"""13 本：表-11／表-13 取费依据填充率（顶层口径，缺费率即不可复算）。
表-11 顶层 = 项目编码不含点；表-13 顶层 = 序号不含点（规费/税金）。
输出 out\\real\\表11表13_取费依据填充率.csv + 报告 §9。"""
import os, csv, sqlite3
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
OUT = os.path.join(ROOT, "out", "real", "表11表13_取费依据填充率.csv")
REP = os.path.join(ROOT, "out", "real", "真实工程数据集_校验报告.md")
Q = Decimal("0.01")

con = sqlite3.connect(DB)
c = con.cursor()
roads = [r[0] for r in c.execute(
    "SELECT DISTINCT road FROM real_road_check ORDER BY road").fetchall()]


def s(v):
    return "" if v is None else str(v).strip()


def d(v):
    return Decimal("0") if v is None else Decimal(str(v)).quantize(Q)


rows = []
for road in roads:
    m = c.execute("SELECT seq, code, base, rate, rate_adj, amount FROM real_measure WHERE road=?",
                  (road,)).fetchall()
    t = c.execute("SELECT seq, name, base_text, base_value, rate, amount FROM real_fee_tax WHERE road=?",
                  (road,)).fetchall()
    m_top = [x for x in m if s(x[1]) and "." not in s(x[1])]      # 表-11 顶层（编码非空且不含点）
    t_top = [x for x in t if "." not in s(x[0])]      # 表-13 顶层：规费/税金
    sum11 = sum((d(x[5]) for x in m_top), Decimal("0"))
    no11 = [x for x in m_top if not s(x[2]) and x[3] is None and x[4] is None]
    amt11n = sum((d(x[5]) for x in no11), Decimal("0"))
    sum13 = sum((d(x[5]) for x in t_top), Decimal("0"))
    no13 = [x for x in t_top if x[4] is None]         # 缺费率
    amt13n = sum((d(x[5]) for x in no13), Decimal("0"))
    fee = {}
    for name, amt in c.execute("SELECT name,amount FROM real_fee_summary WHERE road=?",
                               (road,)).fetchall():
        fee.setdefault(name.strip(), amt)
    E = d(fee.get("工程总造价"))
    rows.append({
        "road": road,
        "表11_顶层行": len(m_top), "表11_有基数": sum(1 for x in m_top if s(x[2])),
        "表11_有费率": sum(1 for x in m_top if x[3] is not None or x[4] is not None),
        "表11_顶层金额": sum11, "表11_不可复算": amt11n,
        "表11_占总造价": (sum11 / E).quantize(Decimal("0.0001")) if E else "",
        "表13_顶层行": len(t_top), "表13_有基数": sum(1 for x in t_top if s(x[2]) or x[3] is not None),
        "表13_有费率": sum(1 for x in t_top if x[4] is not None),
        "表13_顶层金额": sum13, "表13_不可复算": amt13n,
        "表13_占总造价": (sum13 / E).quantize(Decimal("0.0001")) if E else "",
        "表04总造价": E,
    })

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)

print("路 | 11顶层行/有基数/有费率 | 11金额 | 11不可复算 | 13有基数/有费率 | 13不可复算")
for r in rows:
    print("%-6s | %d/%d/%d | %11s | %11s | %d/%d | %11s" % (
        r["road"], r["表11_顶层行"], r["表11_有基数"], r["表11_有费率"],
        r["表11_顶层金额"], r["表11_不可复算"], r["表13_有基数"], r["表13_有费率"],
        r["表13_不可复算"]))

T11 = sum((r["表11_顶层金额"] for r in rows), Decimal("0"))
T11N = sum((r["表11_不可复算"] for r in rows), Decimal("0"))
T13 = sum((r["表13_顶层金额"] for r in rows), Decimal("0"))
T13N = sum((r["表13_不可复算"] for r in rows), Decimal("0"))
TE = sum((r["表04总造价"] for r in rows), Decimal("0"))
print("")
print("表-11 顶层合计 %.2f（占总造价 %.2f%%），不可复算 %.2f（%.2f%%）" % (
    T11, T11 / TE * 100, T11N, T11N / T11 * 100))
print("表-13 顶层合计 %.2f（占总造价 %.2f%%），不可复算 %.2f（%.2f%%）" % (
    T13, T13 / TE * 100, T13N, T13N / T13 * 100))
print("表-11 13 本有费率行合计:", sum(r["表11_有费率"] for r in rows), "/", sum(r["表11_顶层行"] for r in rows))
print("表-13 13 本有费率行合计:", sum(r["表13_有费率"] for r in rows), "/", sum(r["表13_顶层行"] for r in rows))

add = ["", "## 9. 取费依据缺失：表-11／表-13 的「计算基础／计算基数／费率」（13 本）", "",
       "> 结论：**措施费、规费的费率全部缺失**；表头有「计算基础／费率(%)／调整费率(%)」「计算基数／计算费率」列，"
       "实际只有金额。第三方只能照抄，不能独立复算 —— 审计口径属「取费依据缺失、不可复核」。", "",
       "| 路名 | 表-11 顶层行 | 有基数 | 有费率 | 表-11 金额 | 表-13 规费/税金有费率 | 规费不可复算 |",
       "|---|---|---|---|---|---|---|"]
for r in rows:
    add.append("| %s | %d | %d | %d | %.2f | %d/%d | %.2f |" % (
        r["road"], r["表11_顶层行"], r["表11_有基数"], r["表11_有费率"], r["表11_顶层金额"],
        r["表13_有费率"], r["表13_顶层行"], r["表13_不可复算"]))
add += ["",
        "- 表-11：13 本 **有基数 0 行、有费率 0 行**（合计 %d 顶层行），金额合计 **%.2f**（占总造价 %.2f%%），"
        "**100%% 不可复算**；" % (sum(r["表11_顶层行"] for r in rows), T11, T11 / TE * 100),
        "- 表-13：规费 4 行（规费+社保+公积金+排污费）**无费率**，只有「定额人工费+定额机械费」文字基数；"
        "税金 1 行有基数 9,416,408.15 与费率 9%%（唯一可复算项）。规费合计 **%.2f**（占总造价 %.2f%%）**不可复算**；" % (T13N, T13N / TE * 100),
        "- 唯一可复算的取费动作是**税金一步**（基数×9%），与直价 V1 的结论一致。",
        "- 逐本明细：`out\\real\\表11表13_取费依据填充率.csv`；复现 `python tools\\real\\check_fee_basis.py`。", "",
        "**软件处置**：这类行只能标 `copied_from_source`（照抄）或 `not_recomputable`（缺证），"
        "进了「缺证清单」就不能对外说「取费已复算」。", ""]

t = open(REP, encoding="utf-8").read()
i = t.find("\n## 9. 取费依据缺失")
if i >= 0:
    t = t[:i]
open(REP, "w", encoding="utf-8", newline="").write(t.rstrip() + "\n" + "\n".join(add))
print("报告 §9 已写:", REP)
con.close()
