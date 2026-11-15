# -*- coding: utf-8 -*-
"""① 沥青族取证：抽 5 条「项目材料 ↔ 2021-06 信息价」配对，逐项列 单位/规格/税/价，
并给出偏差；同时在库内把该族标 match_suspect=1（Chief 要求：查清前禁止参与统计）。
用法：python probe_asphalt.py [--mark] [--n 5]
"""
import argparse, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import thesaurus as T
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PROJ = os.path.join(WS, "out", "projects", "real")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mark", action="store_true")
    ap.add_argument("--n", type=int, default=5)
    a = ap.parse_args()
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
    if "match_suspect" not in cols:
        cur.execute("alter table info_price add column match_suspect integer default 0")
        con.commit()
    if a.mark:
        cur.execute("""update info_price set match_suspect=1
                       where issue='2021-06' and (name like '%沥青%' or spec like '%沥青%')""")
        con.commit()
        print("已标 match_suspect=1：", cur.execute(
            "select count(*) from info_price where issue='2021-06' and match_suspect=1").fetchone()[0], "行")

    info = []
    for r in cur.execute("""select name,spec,unit,city,price,tax,page,price_scope
                            from info_price where issue='2021-06' and unit_status='VERIFIED'
                            and price>0 and name like '%沥青%'"""):
        info.append(dict(name=r[0], spec=r[1], unit=r[2], city=r[3], price=r[4], tax=r[5], page=r[6], scope=r[7]))
    print("信息价沥青族行 %d（示例规格：%s）" % (len(info), sorted({x['spec'][:14] for x in info})[:6]))

    pairs = []
    for dn in sorted(os.listdir(PROJ)):
        if not dn.startswith("白改黑-"):
            continue
        dbp = os.path.join(PROJ, dn, "project.db")
        if not os.path.exists(dbp):
            continue
        c2 = sqlite3.connect(dbp)
        rows = c2.execute("select name,ifnull(spec,''),ifnull(unit,''),ifnull(market_price,0) from resource_version").fetchall()
        c2.close()
        for name, spec, unit, mp in rows:
            if not mp or float(mp) <= 0:
                continue
            if T.classify(name, spec, unit)["family"] != "沥青":
                continue
            cands = [c for c in info if T.units_compatible(unit, c["unit"])
                     and T.item_compatible(name, c["name"], "沥青")[0]
                     and T.lcs_ratio_raw(name, c["name"]) >= 0.6 and T.spec_compatible(name, spec, c["name"], c["spec"])[0]]
            if not cands:
                continue
            c = max(cands, key=lambda x: T.lcs_ratio_raw(name, x["name"]))
            d = (float(mp) - c["price"]) / c["price"]
            pairs.append((dn, name, spec, unit, float(mp), c, d))

    print("\n配对 %d 条。全部偏差：%s" % (len(pairs), sorted(round(p[6], 3) for p in pairs)))
    print("\n== 抽 %d 条回原文逐项对 ==" % a.n)
    for dn, name, spec, unit, mp, c, d in pairs[:a.n]:
        print("\n项目：%s" % dn)
        print("  项目侧  名称=%s | 规格=%s | 单位=%s | 市场价=%.2f" % (name, spec, unit, mp))
        print("  信息价  名称=%s | 规格=%s | 单位=%s | 价=%.2f | 税=%s | %s | p%s | scope=%s"
              % (c["name"], c["spec"], c["unit"], c["price"], c["tax"], c["city"], c["page"], c["scope"]))
        print("  偏差=%.2f%%  单位同基=%s  品目同名=%s  LCS=%.2f"
              % (d * 100, T.norm_unit(unit) == T.norm_unit(c["unit"]), name == c["name"],
                 T.lcs_ratio_raw(name, c["name"])))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())


