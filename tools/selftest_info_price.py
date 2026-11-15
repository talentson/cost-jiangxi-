# -*- coding: utf-8 -*-
"""信息价口径自测（2026-11-11）：同期匹配 / 不跨期 / 不猜 / 表-05 价差 / A10 分布。

用**合成 fixture**（`SELFTEST-合成`，非真实信息价，仅验证口径），真实价格由数据侧
`out\\info_price\\info_price.db` 提供。断言都是手算值，脚本自核。

复现：python tools\\selftest_info_price.py
"""
import datetime
import json
import os
import sqlite3
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))
sys.path.insert(0, os.path.join(WS, "tools", "real"))

import info_price as IP          # noqa: E402
import gen_material_diff as GMD  # noqa: E402
import a10_price_deviation as A10  # noqa: E402

BASE = os.path.join(WS, "out", "_selftest_info_price_" +
                    datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
ROWS = [
    # period, name, spec, unit, price, level, source_file
    ("2022-05", "钢筋", "HRB400", "t", 4200, 1, "SELFTEST-合成"),
    ("2022-05", "水泥", "P.O42.5", "t", 480, 1, "SELFTEST-合成"),
    ("2022-05", "中砂", "", "kg", 0.15, 1, "SELFTEST-合成"),      # 单位与工程不一致 → 不换算
    ("2022-05", "商品砼", "C30", "m3", 480, 1, "SELFTEST-合成"),   # 同名同规格两条不同价 → 不猜
    ("2022-05", "商品砼", "C30", "m3", 490, 1, "SELFTEST-合成"),
    ("2022-07", "钢筋", "HRB400", "t", 4300, 1, "SELFTEST-合成"),  # 只用来验证「不跨期」
]
MAT = [
    # code, name, spec, unit, qty, budget_price, market_price
    ("M001", "钢筋", "HRB400", "t", 10, 3000, 4300),
    ("M002", "水泥", "P.O42.5", "t", 5, 400, 520),
    ("M003", "中砂", "", "m3", 2, 100, 160),
    ("M004", "商品砼", "C30", "m3", 1, 400, 500),
]


def make_fixture():
    os.makedirs(BASE, exist_ok=True)
    ipdb = os.path.join(BASE, "info_price.db")
    con = sqlite3.connect(ipdb)
    con.execute("""create table info_price(id integer primary key, period text, name text,
        spec text, unit text, price numeric, level integer, period_label text,
        source_file text, tax_incl integer)""")
    for p, n, s, u, pr, lv, src in ROWS:
        con.execute("insert into info_price(period,name,spec,unit,price,level,period_label,"
                    "source_file,tax_incl) values(?,?,?,?,?,?,?,?,1)",
                    (p, n, s, u, pr, lv, _label(p), src))
    con.commit()
    con.close()
    # 迷你工程库
    proj = os.path.join(BASE, "proj")
    os.makedirs(proj, exist_ok=True)
    db = os.path.join(proj, "project.db")
    con = sqlite3.connect(db)
    con.execute("""create table project(id integer primary key, name text, boq_standard text,
        tax_method text, created_at text, tax_confirmed_by text, tax_confirmed_at text,
        tax_basis text, project_kind text, road text, project_name text, price_grade text,
        source_settle text, source_audit text, source_analysis text, caliber text, note text)""")
    con.execute("insert into project(name,boq_standard,tax_method,tax_confirmed_by,"
                "tax_confirmed_at,project_kind,road,project_name) values(?,?,?,?,?,?,?,?)",
                ("自测-信息价口径", "2013", "一般", "selftest", "2026-11-11 00:00:00",
                 "real", "自测路", "自测工程"))
    con.execute("""create table resource_version(id integer primary key, ver text, kind text,
        code text, name text, spec text, unit text, budget_price numeric, qty numeric,
        market_price numeric, amount numeric, src_row integer)""")
    for code, n, s, u, q, bp, mk in MAT:
        con.execute("insert into resource_version(ver,kind,code,name,spec,unit,budget_price,"
                    "qty,market_price,amount) values(?,?,?,?,?,?,?,?,?,?)",
                    ("v2", "材料", code, n, s, u, bp, q, mk, q * mk))
    con.commit()
    con.close()
    return ipdb, proj


def _label(p):
    if "-" in p:
        y, m = p.split("-")
        return "%s年第%d期" % (y, int(m))
    return p


def main():
    ipdb, proj = make_fixture()
    ip = IP.InfoPrice(ipdb)
    res = []

    def chk(name, ok, detail=""):
        res.append((name, bool(ok), detail))
        print("%-42s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    chk("1 库可用 + 期数", ip.available and len(ip.periods()) == 2,
        "periods=%s" % ip.periods())

    r = ip.lookup("2022-05", "钢筋", "HRB400", "t")
    chk("2 同期精确命中", r.get("price") == 4200 and r["matched_by"] == "名称+规格精确",
        "%s / %s" % (r.get("price"), r.get("matched_by")))

    r = ip.lookup("2022-04", "钢筋", "HRB400", "t")
    chk("3 无该期 → 拒绝且不跨期", r.get("price") is None and "不得用别的期次顶" in r["reason"],
        r.get("reason"))

    r = ip.lookup("2022-05", "商品砼", "C30", "m3")
    chk("4 同名同规格不同价 → 不取中位",
        r.get("price") is None and "价格不一致" in r["reason"], r.get("reason"))

    r = ip.lookup("2022-05", "中砂", "", "m3")
    chk("5 单位不一致 → 不换算", r.get("price") is None and "计量单位不一致" in r["reason"],
        r.get("reason"))

    # 表-05：期号只有 2021-06 有数据；钢筋/水泥可算，中砂/商品砼待核实
    plan = GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period="2022-05",
              ip=ip, city=None, scopes=("CITY", "PROVINCE"))
    expect = Decimal("12000.00") + Decimal("400.00")
    chk("6 表-05 可算 2 / 待核实 2", len(plan["可算"]) == 2 and len(plan["待核实"]) == 2,
        "可算=%d 待核实=%d" % (len(plan["可算"]), len(plan["待核实"])))
    chk("7 表-05 价差合计手算 12,400.00", plan["价差合计"] == str(expect),
        "%s vs %s" % (plan["价差合计"], expect))
    chk("8 表-05 待核实行不带数字",
        all(x["diff_amount"] is None and x["status"] == GMD.NO_PI for x in plan["待核实"]),
        "；".join(x["name"] for x in plan["待核实"]))

    # 跨期不顶：用库内确实存在的 2021-07 去匹配 2021-06 工程的钢筋 → 必须拿 4200 而不是 4300
    plan0706 = GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period="2022-07",
              ip=ip, city=None, scopes=("CITY", "PROVINCE"))
    d = {x["name"]: x for x in plan0706["rows"]}
    chk("9 换期 → 取当期价（钢筋 4300 而非 4200）",
        d["钢筋"]["info_price"] == "4300.00", "钢筋信息价=%s" % d["钢筋"]["info_price"])
    chk("10 换期 → 该期无水泥/中砂，不借用 2021-06 价",
        d["水泥"]["status"] == GMD.NO_PI and d["中砂"]["status"] == GMD.NO_PI,
        "水泥=%s 中砂=%s" % (d["水泥"]["status"], d["中砂"]["status"]))

    # 期号未定：全表待核实
    plan_none = GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=None,
              ip=ip, city=None, scopes=("CITY", "PROVINCE"))
    chk("11 期号未定 → 全表待核实且合计 0",
        len(plan_none["可算"]) == 0 and plan_none["价差合计"] == "0.00",
        "可算=%d" % len(plan_none["可算"]))

    # A10：加权 = (10*4300+5*520)/(10*4200+5*480)-1 = 45600/44400-1 = 2.70%
    a = A10.analyze_one(proj, "v2", "2022-05", A10.THRESHOLD, ip)
    chk("12 A10 可算 2 行、状态已执行", a["可算"] == 2 and a["状态"] == A10.STATE_DONE,
        "%s 可算=%d" % (a["状态"], a["可算"]))
    chk("13 A10 金额加权偏差 = 2.70%", a.get("金额加权偏差") == "2.70%",
        a.get("金额加权偏差"))
    chk("14 A10 阈值标注为软件自定义", a["阈值性质"].startswith("软件自定义"), a["阈值性质"])
    reb = next(x for x in a["偏差最大10条"] if x["name"] == "钢筋")
    chk("15 A10 单材料偏差 钢筋 2.38% / 水泥 8.33%，均未超 20%",
        reb["dev"] == float(Decimal("4300") / Decimal("4200") - 1)
        and a["超阈值条数"] == 0 and a["偏差最大10条"][0]["name"] == "水泥",
        "钢筋dev=%s 最大=%s 超阈值=%s" % (round(reb["dev"], 4),
                                        a["偏差最大10条"][0]["name"], a["超阈值条数"]))

    # 无库时：状态必须是「数据未接入」，不得出数字
    empty = IP.InfoPrice(os.path.join(BASE, "nope.db"))
    a2 = A10.analyze_one(proj, "v2", "2022-05", A10.THRESHOLD, empty)
    chk("16 无库 → A10 状态=数据未接入、无偏差数字",
        a2["状态"] == A10.STATE_NO_DB and "金额加权偏差" not in a2, a2["状态"])

    bad = [x for x in res if not x[1]]
    print("\nINFO_PRICE_SELFTEST=%s (%d/%d)" % (
        "FAIL:" + ",".join(x[0] for x in bad) if bad else "PASS",
        len(res) - len(bad), len(res)))
    print("FIXTURE=%s" % BASE)
    print("NOTE=fixture 为合成样例（SELFTEST-合成），非真实信息价；真实价格以数据侧 info_price 库为准")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
