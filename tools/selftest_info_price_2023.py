# -*- coding: utf-8 -*-
"""真库验证：用数据侧 `out\\信息价\\info_price.sqlite`（2023年第6期·南昌）跑 表-05 与 A10。

为什么要造工程：现有 13 路真实工程都是 2021 年（其信息价 OCR 未完成），库里没有 2021 期，
所以拿不到「同期价」。本脚本用**真实信息价行**（名称/规格/单位/含税价/税率全部来自库）
配**合成的工程量与定额基价**，端到端验证：期号解析、城市分列、除税换算、匹配、价差、偏差分布。
工程名带「口径验证」前缀，产出目录单独放 `out\\_verify_2023\\`，不混入真实工程。

手算口径（脚本内独立重算，不复用被测函数）：
  除税价 = 含税价 / (1 + 税率)
  价差单价 = round(除税价 − 定额基价, 2)；价差合计 = round(数量 × 价差单价, 2)
  A10 dev = 项目市场价 / 除税价 − 1

复现：python tools\\selftest_info_price_2023.py
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))
sys.path.insert(0, os.path.join(WS, "tools", "real"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD    # noqa: E402
import a10_price_deviation as A10  # noqa: E402

DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
OUT = os.path.join(WS, "out", "_verify_2023")
PERIOD = "2023-06"
CITY = "南昌"
PICK = [
    ("冷轧扭钢筋", "综合", "t", 10),
    ("水泥", "32.50", "t", 20),
    ("红机砖100#", "240*115*53", "千", 30),
    ("非泵送砼", "C15普通碎石砼", "m³", 5),
    ("KBG管", "Φ16X1.3mm", "m", 200),
    ("承插混凝土排水管（按标准图集）", "Φ300Ⅱ级", "m", 50),
    ("装配式预制钢筋混凝土外墙板", "钢筋含量130kg", "m³", 2),   # 无税率 → 必须拒
]
BASE_FACTOR = Decimal("0.80")     # 合成定额基价 = 除税价 × 0.80（明确标注合成）
MARKET_FACTOR = Decimal("1.05")   # 合成项目市场价 = 除税价 × 1.05


def D(x):
    return Decimal(str(x))


def m2(x):
    return D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def raw_rows():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    out = []
    for n, s, u, q in PICK:
        r = con.execute("""select name,spec,unit,price,tax,issue,city from info_price
                           where issue like ? and city=? and name=? and spec=? and unit=?
                           and price>0 limit 1""",
                        ("%" + PERIOD[2:4] + "年第6期", CITY, n, s, u)).fetchone()
        out.append({'name': n, 'spec': s, 'unit': u, 'qty': q,
                    'incl': r['price'] if r else None, 'tax': r['tax'] if r else None,
                    'issue': r['issue'] if r else None})
    con.close()
    return out


def build_project(rows):
    proj = os.path.join(OUT, "口径验证-2023年第6期南昌")
    os.makedirs(proj, exist_ok=True)
    db = os.path.join(proj, "project.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.execute("""create table project(id integer primary key, name text, boq_standard text,
        tax_method text, created_at text, tax_confirmed_by text, tax_confirmed_at text,
        tax_basis text, project_kind text, road text, project_name text, price_grade text,
        source_settle text, source_audit text, source_analysis text, caliber text, note text)""")
    con.execute("insert into project(name,boq_standard,tax_method,tax_confirmed_by,"
                "tax_confirmed_at,project_kind,road,project_name,caliber,note) "
                "values(?,?,?,?,?,?,?,?,?,?)",
                ("口径验证-2023年第6期南昌", "2013", "一般", "selftest", "2026-11-11 12:00:00",
                 "real", "口径验证", "口径验证工程（真实信息价+合成量价）", "2013清单+2017定额",
                 "量价合成，仅验证期号/城市/除税/匹配/价差/偏差链路；不得当真实工程造价"))
    con.execute("""create table resource_version(id integer primary key, ver text, kind text,
        code text, name text, spec text, unit text, budget_price numeric, qty numeric,
        market_price numeric, amount numeric, src_row integer)""")
    for i, r in enumerate(rows, 1):
        if r["incl"] is None:
            continue
        if r["tax"]:
            ex = D(r["incl"]) / (1 + D(str(r["tax"]).replace("%", "")) / 100)
            bp, mk = m2(ex * BASE_FACTOR), m2(ex * MARKET_FACTOR)
        else:
            # 无税率行：照样入库，表-05 应判「无法除税·待核实」（验证拒配落表）
            bp, mk = m2(D(r["incl"]) * Decimal("0.70")), m2(D(r["incl"]) * Decimal("0.95"))
        con.execute("""insert into resource_version(ver,kind,code,name,spec,unit,budget_price,
            qty,market_price,amount) values(?,?,?,?,?,?,?,?,?,?)""",
                    ("v2", "材料", "V%03d" % i, r["name"], r["spec"], r["unit"],
                     float(bp), r["qty"], float(mk), float(D(r["qty"]) * mk)))
    con.commit()
    con.close()
    return proj


def main():
    res = []

    def chk(name, ok, detail=""):
        res.append((name, bool(ok), detail))
        print("%-52s %s  %s" % (name, "PASS" if ok else "FAIL", detail))

    if not os.path.isfile(DB):
        print("SKIP 缺信息价库：%s" % DB)
        return 2
    ip = IP.InfoPrice(DB)
    chk("1 真库可用（含 2021-06，共 46 期）",
        ip.available and len(ip.periods()) == 46 and "2021-06" in ip.periods(),
        "期数=%d 区间=%s" % (len(ip.periods()), [ip.periods()[0], ip.periods()[-1]]))
    chk("2 期间取期号而非发布月",
        ip.period_label(PERIOD) == "2023年第6期" and ip.publish_month(PERIOD) == "2023-07",
        "%s / 发布 %s" % (ip.period_label(PERIOD), ip.publish_month(PERIOD)))

    rows = raw_rows()
    got = [r for r in rows if r["incl"] is not None]
    chk("3 真库取到 7 条材料（含 1 条无税率）", len(got) == 7,
        "；".join("%s=%s" % (r["name"][:6], r["incl"]) for r in got))

    r = ip.lookup(PERIOD, "冷轧扭钢筋", "综合", "t", CITY)
    ex_hand = D("4000") / (1 + D("0.13"))
    chk("4 除税换算手算一致", r.get("price") == float(ex_hand.quantize(Decimal("0.0001"))),
        "库=%s 手算=%s（含税 4000 ÷1.13）" % (r.get("price"), ex_hand))

    r_no_city = ip.lookup(PERIOD, "冷轧扭钢筋", "综合", "t", None)
    chk("5 不给城市 → 拒绝不猜", r_no_city.get("price") is None
        and "未指定工程所在城市" in r_no_city["reason"], r_no_city.get("reason"))

    r_tax = ip.lookup(PERIOD, "装配式预制钢筋混凝土外墙板", "钢筋含量130kg", "m³", CITY)
    chk("6 无税率行 → 拒（不猜税率）", r_tax.get("price") is None
        and "无法除税" in r_tax["reason"], r_tax.get("reason"))

    proj = build_project(rows)
    plan = GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=PERIOD,
              ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))
    chk("7 表-05 可算 6 行 + 1 行待核实", len(plan["可算"]) == 6
        and len(plan["待核实"]) == 1,
        "可算=%d 待核实=%d" % (len(plan["可算"]), len(plan["待核实"])))

    hand_total = Decimal("0")
    for rr in rows:
        if rr["incl"] is None or not rr["tax"]:
            continue
        ex = D(rr["incl"]) / (1 + D(str(rr["tax"]).replace("%", "")) / 100)
        bp = m2(ex * BASE_FACTOR)
        dp = m2(ex - bp)          # 价差单价先落两位，再乘量（表内可复算）
        hand_total += m2(D(rr["qty"]) * dp)
    chk("8 价差合计=逐行手算合计", plan["价差合计"] == str(m2(hand_total)),
        "%s vs 手算 %s" % (plan["价差合计"], m2(hand_total)))

    d0 = {x["name"]: x for x in plan["rows"]}
    row1 = d0["冷轧扭钢筋"]
    ex1 = D("4000") / (1 + D("0.13"))
    chk("9 首行价差单价手算一致",
        row1["diff_price"] == str(m2(ex1 - m2(ex1 * BASE_FACTOR))),
        "库行除税=%.4f 基价=%s 价差单价=%s" % (float(ex1), row1["budget_price"],
                                        row1["diff_price"]))
    chk("10 无税率行在表-05 里是待核实且不带数字",
        d0["装配式预制钢筋混凝土外墙板"]["status"] == GMD.NO_PI
        and d0["装配式预制钢筋混凝土外墙板"]["diff_amount"] is None,
        d0["装配式预制钢筋混凝土外墙板"]["reason"])

    a = A10.analyze_one(proj, "v2", PERIOD, A10.THRESHOLD, ip, CITY)
    chk("11 A10 状态=已执行、可算 6",
        a["状态"] == A10.STATE_DONE and a["可算"] == 6,
        "%s 可算=%d" % (a["状态"], a["可算"]))
    chk("12 A10 加权偏差=5.00%（=市场系数 1.05）", a.get("金额加权偏差") == "5.00%",
        a.get("金额加权偏差"))
    chk("13 A10 超阈值 0 条（5% < 20%）", a.get("超阈值条数") == 0, a.get("超阈值条数"))

    # 出件：表-05 ODS/PDF 与 A10 md（真价格）
    GMD.gen_one(proj, "v2", PERIOD, True, ip, CITY)
    ods = os.path.join(proj, "out", "表-05_主要材料及价差_口径验证.ods")
    pdf = os.path.join(proj, "out", "表-05_主要材料及价差_口径验证.pdf")
    chk("14 表-05 ODS/PDF 落盘", os.path.isfile(ods) and os.path.isfile(pdf),
        "%s / %s" % (os.path.basename(ods), os.path.basename(pdf)))

    bad = [x for x in res if not x[1]]
    print("\nINFO2023_SELFTEST=%s (%d/%d)" % (
        "FAIL:" + ",".join(x[0] for x in bad) if bad else "PASS", len(res) - len(bad), len(res)))
    print("VERIFY_PROJECT=%s" % proj)
    print("NOTE=量价合成、信息价真实（%s %s）；结论只证链路，不证该工程造价" % (PERIOD, CITY))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
