# -*- coding: utf-8 -*-
"""
复算 version_info 三版：各自 (A+M+O+GF+TAX) × 0.945 == total
并把 v3 与 project_summary 的「工程总造价」对上。
数据侧自算，不读引擎自报。
"""
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
DB = WS / "out" / "projects" / "real" / "白改黑-合盛路" / "project.db"


def d(v):
    if v is None or v == "":
        return Decimal("0")
    return Decimal(str(v))


def q2(x):
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)

cols = [d_[1] for d_ in con.execute("PRAGMA table_info(version_info)").fetchall()]
print("version_info 列:", cols)
rows = con.execute("select * from version_info").fetchall()
print()
print("%-4s %-28s %14s %14s %14s %14s %14s %14s %6s %s" % (
    "ver", "label", "A", "M", "O", "GF", "TAX", "(和)×0.945", "=?total", "source_file"))
print("-" * 150)
all_ok = True
for r in rows:
    g = dict(zip(cols, r))
    A = d(g.get("a")); M = d(g.get("m")); O = d(g.get("o"))
    GF = d(g.get("gf")); TAX = d(g.get("tax"))
    tot = g.get("total")
    s = A + M + O + GF + TAX
    calc = q2(s * Decimal("0.945"))
    ok = (tot is not None) and (abs(q2(d(tot)) - calc) < Decimal("0.005"))
    all_ok = all_ok and ok
    print("%-4s %-28s %14s %14s %14s %14s %14s %14s %6s %s" % (
        g.get("ver"), (g.get("label") or "")[:26], q2(A), q2(M), q2(O), q2(GF), q2(TAX),
        calc, "OK" if ok else "FAIL", (g.get("source_file") or "").split("\\")[-3:]))

print()
print("三版各自闭合(×0.945) 全部成立 =", all_ok)

# v3 vs project_summary
sm = con.execute("select label, amount from project_summary order by id").fetchall()
want = {"分部分项工程量清单计价合计": None, "措施项目合计": None, "规费": None, "税金": None,
        "工程总造价": None}
for lbl, amt in sm:
    if lbl in want:
        want[lbl] = amt
print()
print("project_summary:", {k: (str(v) if v is not None else None) for k, v in want.items()})

v3 = dict(zip(cols, [r for r in rows if r[cols.index("ver")] == "v3"][0]))
print()
print("v3 与 project_summary 逐项:")
for k_v, k_p in (("a", "分部分项工程量清单计价合计"), ("m", "措施项目合计"),
                 ("gf", "规费"), ("tax", "税金"), ("total", "工程总造价")):
    a = q2(d(v3.get(k_v)))
    b = q2(d(want[k_p]))
    print("  %-6s v3=%-16s summary=%-16s %s" % (k_v, a, b, "一致" if a == b else "不同"))
con.close()
