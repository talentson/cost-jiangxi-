# -*- coding: utf-8 -*-
"""13 行定点修正（2021-06 横版按城市分行，page+seq 不唯一，改用 page+名称+价格 定位）

上一版按 page+seq+名称 定位，命中了同页同名的**另一个城市行**（水 4.45、杉木板 1780），
得修正：按价格精确匹配，并对被误改的行回退。
"""
import csv, os, sqlite3, sys
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

log = []


def hit(page, name, price):
    return cur.execute("""select id,city,name,unit,price,usable,ifnull(unit_norm,'') un,
                                 ifnull(unit_src,'') src
                          from info_price where issue='2021-06' and page=? and name=?
                          and abs(price-?)<0.01""", (page, name, price)).fetchall()


# 1) 回退被误改的行（水 4.45 不是目标行；杉木板 1780 的 unit_norm 应回 m2）
cur.execute("""update info_price set unit_norm='m2', unit_src='OCR原图'
               where issue='2021-06' and page=62 and name like '杉木板%'
               and abs(price-1780)<0.01 and unit_norm='m3'""")
print("回退 杉木板 1780 的 unit_norm → m2：%d 行" % cur.rowcount)

# 2) 水 3.12 / 电 0.65 恢复
for page, name, price in ((65, "水", 3.12), (65, "电", 0.65)):
    for r in hit(page, name, price):
        cur.execute("""update info_price set usable=1, suspect_reason=null,
                       price_suspect=0, hard_error=null
                       where id=?""", (r["id"],))
        log.append((page, name, price, r["city"], r["unit"], "RECOVER", "FAMILY_MISGROUP"))

# 3) 杉木板 2200：m²→m³（推断），同族 m3 中位 1560，倍数 1.41 → 可用
for r in hit(62, "杉木板、枋料", 2200):
    cur.execute("""update info_price set unit_norm='m3', unit_src='推断·同族', unit_fix=1,
                   price_norm=price, usable=1, suspect_reason=null, hard_error=null
                   where id=?""", (r["id"],))
    log.append((62, r["name"], 2200, r["city"], r["unit"], "UNIT_FIX", "UNIT_WRONG"))

# 4) 其余 10 行：单位缺失/错写的，原因码统一（含所有同价城市行）
BACK = [(59, "镀锌工字钢≤18#", 6200, "UNIT_MISSING"), (59, "镀锌扁钢≤100mm", 6200, "UNIT_MISSING"),
        (59, "镀锌角钢≤10#", 6200, "UNIT_MISSING"), (60, "不锈钢板≤4mm", 17000, "UNIT_MISSING"),
        (60, "花纹钢板≤20mm", 5760, "UNIT_MISSING"), (60, "镀锌钢板0=1.0mm", 6360, "UNIT_MISSING"),
        (60, "镀锌钢板6=0.75mm", 6360, "UNIT_MISSING"), (61, "内墙铝塑板", 48, "UNIT_WRONG"),
        (61, "内墙铝塑板", 60, "UNIT_WRONG"), (64, "乳化沥青(进口)", 3900, "UNIT_MISSING")]
for page, name, price, code in BACK:
    rs = hit(page, name, price)
    for r in rs:
        cur.execute("update info_price set suspect_reason=?, usable=0 where id=?", (code, r["id"]))
    log.append((page, name, price, "%d 城市行" % len(rs), "", "BACKFILL_UNIT", code))
con.commit()

with open(os.path.join(GATE, "2021-06_13行复评结果.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["页", "名称", "目标价", "城市/行数", "原单位", "处置", "原因码"])
    w.writerows(log)

print("\n== 修正后核对 ==")
for page, name, price in ((65, "水", 3.12), (65, "电", 0.65)):
    for r in hit(page, name, price):
        print("   p%s %-3s 价%-6s %-6s usable=%s" % (page, name, price, r["city"], r["usable"]))
for q, lab in [("select count(*) from info_price where issue='2021-06' and usable=1", "2021-06 usable=1"),
               ("select count(*) from info_price where issue='2021-06' and price_scope='CITY_市本级' and city like '%景德镇%' and usable=1", "景德镇市本级 usable=1")]:
    print("   %-24s %d" % (lab, cur.execute(q).fetchone()[0]))
print("   全库 usable=1 %d" % cur.execute("select count(*) from info_price where usable=1").fetchone()[0])
con.close()
