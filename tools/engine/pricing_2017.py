# -*- coding: utf-8 -*-
"""2017 基价法计价引擎（最小可用）：定额基价 → 人材机 → 措施/管理/利润/规费/税金 → 总造价。

费率树来自 `out\\取费程序_江西2017.csv` 的 RateDetail 表（按专业文件取行）：
  A1 定额人工费 → E1 安全文明(1.6+0.4)% / E2 其他总价措施 0.56%
  F1 企业管理费 10.79% / F2 附加税 2.18% / G 利润 6.86% / H 规费 (8.97+2.27)% of (A1+C1)
  J 税金 9% of (A+B+C+D+E+F+G+H+I)
口径声明：2017 消耗量不可得，本引擎按**定额基价拆分的人材机**计价（基价法），
不做市场价替换；输出中 basis="定额基价法"，与“按消耗量组价”区分。
"""
import csv
import io
import os
import sqlite3
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
FEE = os.path.join(WS, "out", "取费程序_江西2017.csv")
D0 = Decimal("0.01")


def num(x):
    """容错取数：千分位/空/非数字一律按 0。"""
    try:
        return Decimal(str(x).replace(",", "").strip())
    except Exception:
        return Decimal(0)


def q2(x):
    return Decimal(x).quantize(D0, rounding=ROUND_HALF_UP)


def load_rates(profession_kw="建筑工程"):
    """从取费程序取某专业文件的 RateDetail 行 → {code: (desc, base, ratio)}"""
    rows = list(csv.DictReader(io.open(FEE, encoding="utf-8-sig")))
    files = sorted({r["__file"] for r in rows if profession_kw in r["__file"] and r["__table"] == "RateDetail"})
    if not files:
        raise SystemExit("找不到专业文件: " + profession_kw)
    f = files[0]
    tree = {}
    for r in rows:
        if r["__table"] != "RateDetail" or r["__file"] != f:
            continue
        code = r["CostCode"].strip()
        if not code:
            continue
        tree[code] = {
            "desc": r["Description"].strip(),
            "base": r["BaseAmount"].strip(),
            "ratio": r["CostRatio"].strip(),
        }
    return f, tree


def evaluate(tree, code, vals):
    """按费率树求值；vals 提供叶子金额（A/B/C/A1/B1/C1/D/I）。"""
    if code in vals:
        return Decimal(vals[code])
    node = tree.get(code)
    if not node:
        return Decimal(0)
    ratio, base = node["ratio"], node["base"]
    if ratio:
        try:
            r = Decimal(ratio) / 100
        except Exception:
            return Decimal(0)
        return r * evaluate_expr(tree, base, vals)
    return evaluate_expr(tree, base, vals)


def evaluate_expr(tree, expr, vals):
    if not expr:
        return Decimal(0)
    if expr in tree or expr in vals:
        return evaluate(tree, expr, vals)
    total = Decimal(0)
    sign = 1
    token = ""
    tokens = []
    for ch in expr:
        if ch in "+-":
            if token:
                tokens.append((sign, token))
            sign = 1 if ch == "+" else -1
            token = ""
        else:
            token += ch
    if token:
        tokens.append((sign, token))
    for s, t in tokens:
        t = t.strip()
        if t and (t in tree or t in vals):
            total += s * evaluate(tree, t, vals)
    return total


def price(profession_kw, items):
    """items: [(定额编号, 名称, 单位, 工程量)] → dict 结果"""
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    f, tree = load_rates(profession_kw)

    A = B = C = D = I = Decimal(0)
    lines = []
    for no, name, unit, qty in items:
        r = con.execute(
            'SELECT "基价","人工费","材料费","机械费" FROM std17_quota WHERE "定额编号"=? LIMIT 1', (no,)
        ).fetchone()
        if not r:
            lines.append({"定额编号": no, "名称": name, "error": "定额未找到"})
            continue
        q = Decimal(str(qty))
        a, b, c = num(r[1]) * q, num(r[2]) * q, num(r[3]) * q
        base = num(r[0]) * q
        A += a
        B += b
        C += c
        lines.append({
            "定额编号": no, "名称": name, "单位": unit, "工程量": str(q),
            "基价": str(q2(num(r[0]))), "合价": str(q2(base)),
            "人工费": str(q2(a)), "材料费": str(q2(b)), "机械费": str(q2(c)),
        })

    vals = {"A": A, "B": B, "C": C, "D": D, "A1": A, "B1": B, "C1": C, "I": I}
    out = {}
    for code in ("E11", "E12", "E1", "E2", "E", "F1", "F2", "F", "G", "H1", "H2", "H3", "H", "J", "K"):
        out[code] = q2(evaluate(tree, code, vals))
    return {"profession": f, "basis": "定额基价法", "lines": lines, "fee": {k: str(v) for k, v in out.items()}, "tree": tree}


if __name__ == "__main__":
    res = price("建筑工程", [("A1-1", "人工平整场地", "m2", 100)])
    print(res["fee"])
