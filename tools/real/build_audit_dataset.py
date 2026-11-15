# -*- coding: utf-8 -*-
"""审核书版（送审/审定 对比）入 out\\real\\audit\\ + gld_derived.sqlite 的 real_*_audit 表。
清单/人材机/措施/其他/费 五表；用于审减归因与真实人材机量。"""
import os
import sqlite3
import sys
from decimal import Decimal

from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse_audit_books as P  # noqa

ROOT = r"D:\dsh\计价软件"
SRC = P.SRC
OUT = os.path.join(ROOT, "out", "real", "audit")
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")


def w(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    P.write_csv(path, cols, rows)


def main():
    roads = sorted(d for d in os.listdir(SRC) if os.path.isdir(os.path.join(SRC, d)))
    boq_all, res_all, chk = [], [], []
    for road in roads:
        xp = os.path.join(SRC, road, road + ".xlsx")
        if not os.path.exists(xp):
            print("  !! 缺", road); continue
        wb = load_workbook(xp, data_only=True)
        b = P.parse_fenbu(wb[P.find_sheet(wb, "分部")])
        items, subtot, pend = b
        mea = P.parse_cuoshi(wb[P.find_sheet(wb, "措施")])
        oth = P.parse_qita(wb[P.find_sheet(wb, "其他")])
        res = P.parse_rencaiji(wb[P.find_sheet(wb, "人材机")])
        fee = P.parse_fee(wb[P.find_sheet(wb, "费")])
        d = os.path.join(OUT, road)
        w(os.path.join(d, "清单明细_送审审定.csv"),
          ["seq", "code", "name", "feature", "unit", "qty_submit", "price_submit", "amount_submit",
           "qty_audit", "price_audit", "amount_audit", "delta", "section", "note"], items)
        w(os.path.join(d, "人材机_送审审定.csv"),
          ["seq", "category", "code", "name", "spec", "unit", "budget_price", "qty_submit",
           "market_submit", "amount_submit", "qty_audit", "market_audit", "amount_audit",
           "delta_price", "delta_amount", "note"], res)
        w(os.path.join(d, "措施_送审审定.csv"),
          ["seq", "name", "unit", "base_submit", "rate_submit", "amount_submit", "base_audit",
           "rate_audit", "amount_audit", "delta", "group"], mea)
        w(os.path.join(d, "其他_送审审定.csv"),
          ["seq", "name", "amount_submit", "amount_audit", "delta"], oth)
        w(os.path.join(d, "费用汇总_送审审定.csv"),
          ["seq", "name", "amount_submit", "amount_audit", "delta"], fee)
        for x in items:
            x["road"] = road
        for x in res:
            x["road"] = road
        boq_all += items; res_all += res
        s_a = sum((x["amount_audit"] or Decimal(0)) for x in items if x["kind"] == "分部分项")
        s_m = sum((x["amount_audit"] or Decimal(0)) for x in items if x["kind"] == "单价措施")
        f_b = next((f["amount_audit"] for f in fee if "分部分项" in f["name"] and "合计" in f["name"]), None)
        chk.append({"road": road, "n": len(items), "sum_audit": s_a, "fee_audit": f_b,
                    "diff": (s_a - f_b) if f_b is not None else None,
                    "n_res": len(res), "sum_measure": s_m})
        print("  %-6s 清单%3d 人材机%3d | 审定合计=%s 费表=%s 差=%s"
              % (road, len(items), len(res), s_a, f_b,
                 (s_a - f_b) if f_b is not None else "-"))

    w(os.path.join(OUT, "_all", "清单明细_送审审定_全路.csv"),
      ["road", "seq", "code", "name", "feature", "unit", "qty_submit", "price_submit",
       "amount_submit", "qty_audit", "price_audit", "amount_audit", "delta", "section", "note"], boq_all)
    w(os.path.join(OUT, "_all", "人材机_送审审定_全路.csv"),
      ["road", "seq", "category", "code", "name", "spec", "unit", "budget_price", "qty_submit",
       "market_submit", "amount_submit", "qty_audit", "market_audit", "amount_audit",
       "delta_price", "delta_amount", "note"], res_all)
    w(os.path.join(OUT, "_all", "路级校验_审核书.csv"),
      ["road", "n", "sum_audit", "fee_audit", "diff", "n_res"], chk)

    con = sqlite3.connect(DB)
    c = con.cursor()
    c.execute("DROP TABLE IF EXISTS real_boq_audit")
    c.execute("""CREATE TABLE real_boq_audit(road TEXT, seq TEXT, code TEXT, name TEXT,
        feature TEXT, unit TEXT, qty_submit REAL, price_submit REAL, amount_submit REAL,
        qty_audit REAL, price_audit REAL, amount_audit REAL, delta REAL, section TEXT, note TEXT,
        src TEXT)""")
    c.executemany("INSERT INTO real_boq_audit VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  [(x["road"], x["seq"], x["code"], x["name"], x["feature"], x["unit"],
                    float(x["qty_submit"]) if x["qty_submit"] is not None else None,
                    float(x["price_submit"]) if x["price_submit"] is not None else None,
                    float(x["amount_submit"]) if x["amount_submit"] is not None else None,
                    float(x["qty_audit"]) if x["qty_audit"] is not None else None,
                    float(x["price_audit"]) if x["price_audit"] is not None else None,
                    float(x["amount_audit"]) if x["amount_audit"] is not None else None,
                    float(x["delta"]) if x["delta"] is not None else None,
                    x["section"], x["note"], "审核书:分部1") for x in boq_all])
    c.execute("DROP TABLE IF EXISTS real_resource_audit")
    c.execute("""CREATE TABLE real_resource_audit(road TEXT, seq TEXT, category TEXT, code TEXT,
        name TEXT, spec TEXT, unit TEXT, budget_price REAL, qty_submit REAL, market_submit REAL,
        amount_submit REAL, qty_audit REAL, market_audit REAL, amount_audit REAL,
        delta_price REAL, delta_amount REAL, note TEXT)""")
    c.executemany("INSERT INTO real_resource_audit VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  [(x["road"], x["seq"], x["category"], x["code"], x["name"], x["spec"], x["unit"],
                    float(x["budget_price"]) if x["budget_price"] is not None else None,
                    float(x["qty_submit"]) if x["qty_submit"] is not None else None,
                    float(x["market_submit"]) if x["market_submit"] is not None else None,
                    float(x["amount_submit"]) if x["amount_submit"] is not None else None,
                    float(x["qty_audit"]) if x["qty_audit"] is not None else None,
                    float(x["market_audit"]) if x["market_audit"] is not None else None,
                    float(x["amount_audit"]) if x["amount_audit"] is not None else None,
                    float(x["delta_price"]) if x["delta_price"] is not None else None,
                    float(x["delta_amount"]) if x["delta_amount"] is not None else None,
                    x["note"]) for x in res_all])
    con.commit()
    for t in ("real_boq_audit", "real_resource_audit"):
        print("   %-22s %d" % (t, c.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]))
    con.close()
    bad = [x for x in chk if x["diff"] not in (None, Decimal(0))]
    print("审核书版 清单审定合计 vs 费表 不一致:", len(bad),
          [(x["road"], str(x["diff"])) for x in bad])


if __name__ == "__main__":
    main()
