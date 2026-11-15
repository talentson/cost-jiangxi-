# -*- coding: utf-8 -*-
"""计价引擎 v2：2004 条目级定额 + 官方 2017 费率表（rates_2017.json）→ 5 条算例。

口径：基价法（定额基价拆分的人材机），费率按官方费率表 T01–T04，税金 9%（一般计税）。
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
RATES = os.path.join(WS, "out", "rates_2017.json")
D0 = Decimal("0.01")


def num(x):
    try:
        return Decimal(str(x).replace(",", "").strip())
    except Exception:
        return Decimal(0)


def q2(x):
    return Decimal(x).quantize(D0, rounding=ROUND_HALF_UP)


def load_rates(prof="建筑工程"):
    d = json.load(open(RATES, encoding="utf-8"))
    r = d["professions"][prof]
    for k in ("安全文明环保费", "临时设施费", "其他总价措施费", "企业管理费",
              "附加税_市区", "利润", "社会保险费", "住房公积金", "工程排污费"):
        r.setdefault(k, 0)
        if r[k] is None:
            r[k] = 0
    r["税金"] = d.get("税金_一般计税", 9.0)
    return r


def compute(items, prof="建筑工程"):
    """items: [(库, 编号, 名称, 单位, 数量)]"""
    r = load_rates(prof)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    A = B = C = Decimal(0)
    lines = []
    for lib, no, name, unit, qty in items:
        row = con.execute(
            'SELECT "基价","人工费","材料费","机械费" FROM quota WHERE 库=? AND 编号=? LIMIT 1', (lib, no)
        ).fetchone()
        if not row:
            lines.append({"编号": no, "名称": name, "error": "定额未找到"})
            continue
        q = Decimal(str(qty))
        a, b, c = num(row[1]) * q, num(row[2]) * q, num(row[3]) * q
        A += a
        B += b
        C += c
        lines.append({"库": lib, "编号": no, "名称": name, "单位": unit, "数量": str(q),
                      "基价": str(num(row[0])), "合价": str(q2(num(row[0]) * q)),
                      "人工费": str(q2(a)), "材料费": str(q2(b)), "机械费": str(q2(c))})
    A1, C1 = A, C
    E1 = A1 * (num(r["安全文明环保费"]) + num(r["临时设施费"])) / 100
    E2 = A1 * num(r["其他总价措施费"]) / 100
    E = E1 + E2
    F = A1 * (num(r["企业管理费"]) + num(r["附加税_市区"])) / 100
    G = A1 * num(r["利润"]) / 100
    H = (A1 + C1) * (num(r["社会保险费"]) + num(r["住房公积金"]) + num(r["工程排污费"])) / 100
    base_tax = A + B + C + E + F + G + H
    J = base_tax * num(r["税金"]) / 100
    K = base_tax + J
    fee = {"A 人工费": q2(A), "B 材料费": q2(B), "C 机械费": q2(C), "E1 安全文明+临设": q2(E1),
           "E2 其他总价措施": q2(E2), "E 总价措施": q2(E), "F 管理费+附加税": q2(F), "G 利润": q2(G),
           "H 规费": q2(H), "J 税金9%": q2(J), "K 总造价": q2(K)}
    chk = A + B + C + E + F + G + H + J
    return {"lines": lines, "fee": {k: str(v) for k, v in fee.items()}, "check_diff": str(q2(K - chk)), "rates": r}


def demo():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    picks = con.execute("""
        SELECT 库, 编号, 名称, 单位, 基价 FROM quota
        WHERE 库 IN ('tj2005','zs2005') AND CAST(基价 AS REAL) BETWEEN 100 AND 3000 AND CAST(人工费 AS REAL) > 0 AND 名称 NOT LIKE '%塔式%' AND 名称 NOT LIKE '%货架%'
        GROUP BY 名称 HAVING COUNT(*) = 1
        ORDER BY CAST(基价 AS REAL) DESC LIMIT 5
    """).fetchall()
    items = [(p[0], p[1], p[2], p[3], 100) for p in picks]
    prof = "装饰工程" if picks and picks[0][0] == "zs2005" else "建筑工程"
    res = compute(items, prof)
    out = ["# 计价引擎 v2 · 5 条算例（2004 条目级定额 + 官方 2017 费率）", "",
           "> 口径：基价法；费率 = `out/rates_2017.json`（T01–T04 官方表，专业=%s）；税金 9%%（一般计税）。" % prof, "",
           "## 明细", "", "| 库 | 定额编号 | 名称 | 单位 | 数量 | 基价 | 合价 | 人工费 | 材料费 | 机械费 |",
           "|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for x in res["lines"]:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            x["库"], x["编号"], (x["名称"] or "")[:22], x["单位"], x["数量"], x["基价"], x["合价"],
            x["人工费"], x["材料费"], x["机械费"]))
    out += ["", "## 费用汇总", "", "| 项目 | 金额 |", "|---|---:|"]
    for k, v in res["fee"].items():
        out.append("| %s | %s |" % (k, v))
    out += ["", "## 自检", "- 各项之和 vs K 差：%s（应 0.00）" % res["check_diff"],
            "- 费率取值：%s" % json.dumps({k: v for k, v in res["rates"].items()}, ensure_ascii=False)]
    p = os.path.join(WS, "out", "计价引擎v2_5条算例_20261115.md")
    open(p, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
    print("\n".join(out[:30]))
    print("...\n->", p)


if __name__ == "__main__":
    demo()
