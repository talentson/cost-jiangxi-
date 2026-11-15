# -*- coding: utf-8 -*-
"""2021 八期逐期硬错误率 + 2021-06 分类细目（只读）。
硬错误 = hard_error 非空；分类按码互斥：价格类(H1/H2) > 单位空(H3_UNIT_MISSING) > 单位不可识别。
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

rows = [dict(r) for r in cur.execute("""select issue,hard_error from info_price
        where issue like '2021%' and ifnull(hard_error,'')<>''""")]
tot = dict((r[0], r[1]) for r in cur.execute("""select issue,count(*) from info_price
             where issue like '2021%' group by issue"""))

def cat(he):
    c = set(he.split(","))
    if c & {"H1_PRICE_NOT_POSITIVE", "H2_PRICE_NOT_NUMERIC"}:
        return "价格非正/非数值"
    if any(x.startswith("H3_UNIT_MISSING") for x in c):
        return "单位空"
    return "单位不可识别"

agg = {}
for r in rows:
    k = (r["issue"], cat(r["hard_error"]))
    agg[k] = agg.get(k, 0) + 1

issues = sorted(tot)
lines = ["# 2021 八期逐期硬错误率（2026-11-12）", "",
         "硬错误 = `hard_error` 非空的行（互斥归类：价格类 > 单位空 > 单位不可识别）。",
         "闸门：≤0.5%。2021-06 是白改黑口径期，单独判。", "",
         "| 期次 | 行数 | 硬错误 | 硬错误率 | 价格非正/非数值 | 单位空 | 单位不可识别 | 判定 |",
         "|---|---|---|---|---|---|---|---|"]
for iss in issues:
    n = tot[iss]; h = sum(v for (i, _), v in agg.items() if i == iss)
    a = agg.get((iss, "价格非正/非数值"), 0); b = agg.get((iss, "单位空"), 0); c3 = agg.get((iss, "单位不可识别"), 0)
    pct = 100.0 * h / n
    verdict = ("VERIFIED" if pct <= 0.5 else "PENDING")
    lines.append("| %s | %d | %d | **%.3f%%** | %d | %d | %d | %s |" % (iss, n, h, pct, a, b, c3, verdict))
open(os.path.join(GATE, "2021逐期硬错误率.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[4:]))

# 2021-06 池级
p = cur.execute("""select count(*) from info_price where issue='2021-06'
                   and price_scope='CITY_市本级' and city like '%景德镇%'""").fetchone()[0]
p0 = cur.execute("""select count(*) from info_price where issue='2021-06'
                    and price_scope='CITY_市本级' and city like '%景德镇%' and usable=0""").fetchone()[0]
print("\n2021-06 池：%d 行，不可用 %d（%.2f%%）" % (p, p0, 100.0 * p0 / p))
print("-> _gate/2021逐期硬错误率.md")
con.close()
