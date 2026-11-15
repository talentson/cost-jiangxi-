# -*- coding: utf-8 -*-
"""契约测试（fixture 驱动，不挂任何真实期次）：直取 / 同规格多价 / t→kg 换算 / 恒等式 / 枚举。

fixture 落在 `out\\_fixture\\info_price_contract\\`（可用 --reset 重建），不依赖 2021-06。
复现：python tools\\selftest_info_price_contract.py
"""
import os
import sqlite3
import sys
import argparse

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD    # noqa: E402

FIX = os.path.join(WS, "out", "_fixture", "info_price_contract")
PERIOD, CITY = "2022-03", "景德镇"
IP_ROWS = [
    # period, name, spec, unit, city, price, tax, scope
    # 口径：price_scope 用四档新枚举 CITY_市本级（旧 CITY_<市> 已废弃），城市由 city 列决定
    (PERIOD, "螺纹钢", "HRB400以内Φ12-18", "t", CITY, 5000.0, "13%", "CITY_市本级"),
    (PERIOD, "柴油", "0#", "kg", CITY, 7.57, "13%", "CITY_市本级"),
    (PERIOD, "柴油", "0#", "kg", CITY, 7.83, "13%", "CITY_市本级"),
    (PERIOD, "水泥", "P.O42.5", "t", CITY, 500.0, "13%", "CITY_市本级"),
    # 其他城市的市本级价：必须不被当成景德镇（(city, scope) 二元组判据）
    (PERIOD, "水泥", "P.O42.5", "t", "南昌", 800.0, "13%", "CITY_市本级"),
    # 跨层同规格：景德镇市本级 150 + 全省 130 → 必须取 150，且不得算「同规格多价」
    (PERIOD, "碎石", "", "m3", CITY, 150.0, "3%", "CITY_市本级"),
    (PERIOD, "碎石", "", "m3", "全省", 130.0, "3%", "PROVINCE_全省"),
    # 价格格纯数字闸门：五格脏值 + 一格好值，同材料同规格 → 只认好值那条
    (PERIOD, "价格闸门品", "", "kg", CITY, "1200-1500", "13%", "CITY_市本级"),
    (PERIOD, "价格闸门品", "", "kg", CITY, "详见2026年4月九江市补充部分地材", "13%", "CITY_市本级"),
    (PERIOD, "价格闸门品", "", "kg", CITY, "/", "13%", "CITY_市本级"),
    (PERIOD, "价格闸门品", "", "kg", CITY, "", "13%", "CITY_市本级"),
    (PERIOD, "价格闸门品", "", "kg", CITY, "t17100", "13%", "CITY_市本级"),
    (PERIOD, "价格闸门品", "", "kg", CITY, 8.0, "13%", "CITY_市本级"),
    # 单位写法差异：信息价写 kw/h、项目写 kW·h —— 同一单位（千瓦时/度），必须命中
    (PERIOD, "电", "", "kw/h", CITY, 0.65, "13%", "CITY_市本级"),
]
MAT = [
    # code, name, spec, unit, qty, budget, market, kind
    ("F001", "钢筋 HRB400以内φ12～18", "", "kg", 100, 3.0, 4.0, "材料"),
    ("F002", "柴油", "0#", "kg", 10, 6.0, 7.0, "材料"),
    ("F003", "水泥", "P.O42.5", "t", 1, 400.0, 480.0, "材料"),
    ("F004", "其他材料费", "", "元", 1000, 1.0, 1.0, "材料"),
    ("F005", "塑料薄膜", "", "m2", 0, 5.0, 5.0, "材料"),
    ("F006", "碎石", "", "m3", 10, 100.0, 140.0, "材料"),
    ("F007", "价格闸门品", "", "kg", 1, 5.0, 6.0, "材料"),
    ("F008", "电", "", "kW·h", 100, 0.87, 0.70, "材料"),
]


def build_fixture():
    os.makedirs(FIX, exist_ok=True)
    ipdb = os.path.join(FIX, "info_price.sqlite")
    proj = os.path.join(FIX, "proj")
    os.makedirs(proj, exist_ok=True)
    for p in (ipdb, os.path.join(proj, "project.db")):
        if os.path.exists(p):
            os.remove(p)
    c = sqlite3.connect(ipdb)
    c.execute("""create table info_price(id integer primary key, issue text, year text,
        month text, page integer, seq text, name text, spec text, unit text, city text,
        price numeric, tax text, src_pdf text, unit_status text, level integer,
        price_scope text, match_suspect integer)""")
    for i, (per, nm, sp, un, ct, pr, tx, sc) in enumerate(IP_ROWS, 1):
        c.execute("""insert into info_price(id,issue,year,month,page,seq,name,spec,unit,city,
            price,tax,src_pdf,unit_status,level,price_scope,match_suspect)
            values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (i, per, per[:4], per[5:], 10 + i, str(i), nm, sp, un, ct, pr, tx,
                   "fixture.pdf", "VERIFIED", 1, sc, 0))
    c.commit(); c.close()
    # fixture 自带期次映射表（与产品同一口径：issue -> period，不靠字符串反推）
    with open(os.path.join(FIX, "issue_period_map.csv"), "w",
              encoding="utf-8-sig", newline="") as fh:
        fh.write("issue,period,rows,publish_date_guess,src_rule\n")
        for per in sorted({r[0] for r in IP_ROWS}):
            fh.write("%s,%s,,,fixture直取\n" % (per, per))

    db = os.path.join(proj, "project.db")
    c = sqlite3.connect(db)
    c.execute("""create table project(id integer primary key, name text, boq_standard text,
        tax_method text, created_at text, tax_confirmed_by text, tax_confirmed_at text,
        tax_basis text, project_kind text, road text, project_name text, price_grade text,
        source_settle text, source_audit text, source_analysis text, caliber text, note text)""")
    c.execute("insert into project(name,boq_standard,tax_method,tax_confirmed_by,"
              "tax_confirmed_at,project_kind,road) values(?,?,?,?,?,?,?)",
              ("契约 fixture", "2013", "一般", "fixture", "2026-11-11", "real", "fixture"))
    c.execute("""create table resource_version(id integer primary key, ver text, kind text,
        code text, name text, spec text, unit text, budget_price numeric, qty numeric,
        market_price numeric, amount numeric, src_row integer)""")
    for code, nm, sp, un, q, bp, mk, kind in MAT:
        c.execute("""insert into resource_version(ver,kind,code,name,spec,unit,budget_price,
            qty,market_price,amount) values(?,?,?,?,?,?,?,?,?,?)""",
                  ("v2", kind, code, nm, sp, un, bp, q, mk, q * mk))
    c.commit(); c.close()
    return ipdb, proj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    if a.reset or not os.path.isfile(os.path.join(FIX, "proj", "project.db")):
        build_fixture()
    ipdb, proj = os.path.join(FIX, "info_price.sqlite"), os.path.join(FIX, "proj")
    ip = IP.InfoPrice(ipdb)
    plan = GMD.build(db=os.path.join(proj, "project.db"), ver="v2", period=PERIOD, ip=ip,
              city=CITY, scopes=("CITY", "PROVINCE"), price_basis="ex_tax")
    plan.update(GMD.match_stats(plan))
    rows = {r["name"]: r for r in plan["rows"]}
    res = []

    def chk(n, ok, d=""):
        res.append((n, bool(ok), d))
        print("%-52s %s  %s" % (n, "PASS" if ok else "FAIL", d))

    reb = rows["钢筋 HRB400以内φ12～18"]
    chk("22d-正例 钢筋 t→kg 换算命中：5000×(1/1.13)×0.001",
        reb["status"] == "可算（换算）" and reb["info_price"] == "4.42"
        and reb["diff_amount"] == "142.00",
        "%s / 信息价 %s / 价差 %s" % (reb["status"], reb.get("info_price"), reb.get("diff_amount")))
    chk("22c 换算行带换算痕迹（matched_by 含单位换算）",
        "单位换算" in (reb.get("matched_by") or ""), (reb.get("matched_by") or "")[:40])
    die = rows["柴油"]
    chk("24 同城市同规格两条价 → 待择价且不进合计",
        die["status"] == "同规格多价·待择价" and die.get("diff_amount") is None,
        "%s / %s" % (die["status"], (die.get("reason") or "")[:26]))
    cem = rows["水泥"]
    chk("直取 同城市单条价 → 可算（非换算）",
        cem["status"] == "可算" and cem["info_price"] == "442.48",
        "%s / %s" % (cem["status"], cem.get("info_price")))
    # 27 跨层同规格：市本级一条 + 全省一条不同价 → 取市本级，不算多价
    kuang = rows["碎石"]
    chk("27 跨层（市本级 1 条 + 全省 1 条）→ 取市本级价、不进择价表",
        kuang["status"] in ("可算", "可算（换算）")
        and str(kuang.get("info_scope") or "").startswith("CITY_"),
        "%s / 信息价 %s / 口径 %s" % (kuang["status"], kuang.get("info_price"),
                                    kuang.get("info_scope")))
    # 28 覆盖率计数不被展示上限截断：可算行数 == 已匹配行数 == 状态计数
    n_ok_status = len([r for r in plan["rows"] if r["status"] in ("可算", "可算（换算）")])
    chk("28 matched_all 计数与展示解耦（可算行 = 已匹配行 = 状态计数，无截断）",
        len(plan["可算"]) == plan["已匹配行"] == n_ok_status,
        "%d / %d / %d" % (len(plan["可算"]), plan["已匹配行"], n_ok_status))
    # 恒等式（Chief 2026-11-11 写死）
    eq = {"已匹配": len([r for r in plan["rows"] if r["status"] in ("可算", "可算（换算）")]),
          "待择价": len([r for r in plan["rows"] if r["status"] == "同规格多价·待择价"]),
          "品种待核实": len([r for r in plan["rows"] if r["status"] == "品种待核实（同物异条）"]),
          "单位待核实": len([r for r in plan["rows"] if r["status"] == "单位待核实（UNVERIFIED）"]),
          "无市本级价": len([r for r in plan["rows"] if r["status"] == "无市本级价"]),
          "未匹配": plan["未匹配行"]}
    chk("21 恒等式：需计价 = 已匹配+待择价+品种+单位+无市本级+未匹配",
        plan["需计价行"] == sum(eq.values()),
        "%d vs %s" % (plan["需计价行"], eq))
    chk("22b 非材料项（元计量）与无用量在等式之外，单独两列",
        plan["非材料项行"] == 1 and plan["无用量行"] == 1,
        "非材料项=%d 无用量=%d" % (plan["非材料项行"], plan["无用量行"]))
    ENUM = ("可算", "可算（换算）", "无同期信息价·待核实", "单位待核实（UNVERIFIED）",
            "同规格多价·待择价", "非材料项·不计", "无用量·不计", "体积/口径待核实",
            "品种待核实（同物异条）", "无市本级价")
    kinds = {r["status"] for r in plan["rows"]}
    chk("23 枚举闭合 + 枚举外必报错（「无此材料」不在内）",
        kinds <= set(ENUM) and "无此材料" not in ENUM,
        "；".join(sorted(kinds)))
    # 29/30 价格格纯数字闸门（区间/注记/无价符/空/并词 一律当无价）
    gate = rows.get("价格闸门品")
    warn = [w for w in getattr(ip, "warnings", []) if "价格格非纯数字" in w]
    chk("29 价格格非纯数字一律当无价（只认纯数字那条 8.00→除税 7.08）",
        bool(gate) and gate["status"] in ("可算", "可算（换算）")
        and gate.get("info_price") == "7.08",
        "%s / 信息价 %s" % (gate and gate["status"], gate and gate.get("info_price")))
    chk("30 五种脏格全部拦下并计数（剔除 5 行进 warnings）",
        bool(warn) and " 5 行" in warn[0],
        (warn[0] if warn else "无 warnings"))
    # 31 单位写法差异（信息价 kw/h ↔ 项目 kW·h）必须命中，不得卡单位闸门
    ele = rows.get("电")
    chk("31 单位写法差异归一（信息价 kw/h ↔ 项目 kW·h → 同一单位，命中）",
        bool(ele) and ele["status"] in ("可算", "可算（换算）")
        and ele.get("info_price") == "0.58",
        "%s / 信息价 %s" % (ele and ele["status"], ele and ele.get("info_price")))
    import json as _json
    _out = os.path.join(WS, "out", "\u4fe1\u606f\u4ef7", "_gate")
    os.makedirs(_out, exist_ok=True)
    with open(os.path.join(_out, "contract_selftest.json"), "w", encoding="utf-8") as _fh:
        _json.dump({"suite": "contract", "total": len(res),
                    "pass": len(res) - len([x for x in res if not x[1]]),
                    "fail": [x[0] for x in res if not x[1]],
                    "rows": [{"case": x[0], "ok": x[1], "detail": x[2]}
                             for x in res]}, _fh, ensure_ascii=False, indent=2)
    bad = [x for x in res if not x[1]]
    print("\nCONTRACT_SELFTEST=%s (%d/%d)" % (
        "FAIL:" + ",".join(x[0] for x in bad) if bad else "PASS",
        len(res) - len(bad), len(res)))
    print("FIXTURE=%s" % FIX)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
