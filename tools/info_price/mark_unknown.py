# -*- coding: utf-8 -*-
"""UNKNOWN 行禁用 + 城市待核实清单 + COUNTY=0 核验。
  1) info_price 加 usable 列：UNKNOWN → 0，其余 → 1（查询默认过滤 usable=1）
  2) 出 _gate/<期>/城市待核实清单.csv（带 usable、原因「该段表头无城市标签」）
  3) 在 2021-06 检索景德镇县区名（浮梁/乐平/昌江），确认 COUNTY=0 属哪种情况
用法：python mark_unknown.py 2021-06
"""
import csv, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def main():
    issue = sys.argv[1] if len(sys.argv) > 1 else "2021-06"
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
    if "usable" not in cols:
        cur.execute("alter table info_price add column usable integer default 1")
    cur.execute("update info_price set usable=case when ifnull(price_scope,'')='UNKNOWN' then 0 else 1 end")
    con.commit()
    tot, unus = cur.execute("select count(*), sum(case when usable=0 then 1 else 0 end) from info_price").fetchone()
    print("全库 %d 行，usable=0 %d 行" % (tot, unus or 0))
    # 本期 UNKNOWN 清单
    rows = cur.execute("""select page,seq,name,ifnull(spec,''),ifnull(unit,''),city,ifnull(city_parent,''),
                                 price, '' from info_price
                          where issue=? and price_scope='UNKNOWN' order by page""", (issue,)).fetchall()
    # info_price 无备注列 → 用原因模板
    gdir = os.path.join(GATE, issue)
    os.makedirs(gdir, exist_ok=True)
    p = os.path.join(gdir, "城市待核实清单.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["期号", "页码", "序号", "材料名称", "规格", "单位", "城市", "城市上级", "价格", "usable", "原因"])
        for page, seq, name, spec, unit, city, parent, price, _n in rows:
            w.writerow([issue, page, seq, name, spec, unit, city, parent, price, 0,
                        "该段表头无城市标签，列位未解；不参与任何统计与取价"])
    print("%s UNKNOWN %d 行 -> %s" % (issue, len(rows), p))
    # 景德镇县区核验
    print("\n景德镇县区在 2021-06 是否存在：")
    for nm in ("浮梁", "乐平", "昌江"):
        n = cur.execute("""select count(*) from info_price where issue=? and (city like ? or city_parent like ?)""",
                        (issue, nm + "%", "%" + nm + "%")).fetchone()[0]
        print("  %s：%d 行" % (nm, n))
    n_county_jdz = cur.execute("""select count(*) from info_price where issue=? and price_scope='COUNTY_县区'
                                  and city_parent like '景德镇%'""", (issue,)).fetchone()[0]
    print("  price_scope=COUNTY_县区 且 city_parent 属景德镇：%d 行" % n_county_jdz)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
