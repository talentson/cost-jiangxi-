# -*- coding: utf-8 -*-
"""硬错误构成分析：按 期次 / 类别 / 名称特征 分布，判断是「规则问题」还是「数据问题」。"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""
   select id,issue,year,page,name,ifnull(unit,'') unit,price,hard_error
   from info_price where hard_error is not null and hard_error<>''""")]
print("硬错误行 %d" % len(rows))

by = defaultdict(Counter)
for r in rows:
    for c in r["hard_error"].split(","):
        by[c][r["issue"][:10]] += 1
for c in ("H3_UNIT_MISSING", "H3_UNIT_UNRECOGNIZABLE", "H5_NOTE_MISREAD",
          "H1_PRICE_NOT_POSITIVE", "H2_PRICE_NOT_NUMERIC"):
    tot = sum(by[c].values())
    top = by[c].most_common(6)
    print("\n== %s %d 行 ==" % (c, tot))
    print("   期次 top: " + "；".join("%s %d" % (k, v) for k, v in top))

print("\n== 单位空 3,424 的名称样本（前 25）==")
miss = [r for r in rows if "H3_UNIT_MISSING" in r["hard_error"]]
print("   价格区间 %.2f ~ %.2f，为空价的 %d 行"
      % (min((r["price"] or 0) for r in miss), max((r["price"] or 0) for r in miss),
         sum(1 for r in miss if not r["price"])))
for r in miss[:25]:
    print("   %-10s p%-4s %-26s 单位%-4r 价%r >> %s"
          % (r["issue"][:10], r["page"], r["name"][:26], r["unit"], r["price"],
             {c: v for c, v in by.items() if any(x["id"] == r["id"] for x in [r])}))

# 同 名称 是否在别的期有单位（说明是本行缺格，不是材料没有单位）
print("\n== 单位空行的「同名他期有单位」比例（判断是否单行缺格）==")
names = {r["name"] for r in miss}
q = ",".join("?" * len(names))
ok = 0
has = {}
for r in cur.execute("select distinct name, unit from info_price where name in (%s)" % q, list(names)):
    if r["unit"] and r["unit"].strip():
        has[r["name"]] = r["unit"]
for r in miss:
    if r["name"] in has:
        ok += 1
print("   %d / %d = %.1f%% 的行，同名在别的行有单位" % (ok, len(miss), 100.0 * ok / max(1, len(miss))))
con.close()
