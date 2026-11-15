# -*- coding: utf-8 -*-
"""硬错误细分：把 H3/H2/H5 拆成「规则问题（白名单缺项）」与「数据问题」。"""
import os, re, sqlite3, sys
from collections import Counter
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
BASE = {"t", "kg", "m3", "m2", "m", "个", "套", "组", "台班", "桶", "卷", "块", "千块",
        "张", "根", "台", "副", "樘", "只", "对", "片", "座", "kWh"}
RE_COMPOUND = re.compile(r"^([a-zA-Z\u4e00-\u9fa5³²/·\.]+)\s*/\s*([a-zA-Z\u4e00-\u9fa5³²/·\.]+)$")


def unit_ok(unit):
    raw = (unit or "").strip()
    if not raw or raw in {"/", "-", "—", "无"}:
        return False, None, "UNIT_MISSING"
    s = raw.replace("元", "").replace(" ", "")
    if s.startswith("/") and len(s) > 1:
        s = s[1:]
    if s.endswith("/"):
        s = s[:-1]
    u = T.norm_unit(s)
    if u in BASE:
        return True, u, ""
    m = RE_COMPOUND.match(s)
    if m:
        a, b = T.norm_unit(m.group(1)), T.norm_unit(m.group(2))
        if a in BASE and b in BASE:
            return True, a, ""
    return False, None, "UNIT_UNRECOGNIZABLE"


con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""
    select id,issue,page,name,ifnull(unit,'') unit,price,typeof(price) ptype
    from info_price""")]
print("全库 %d 行" % len(rows))

c_missing, c_unrec = Counter(), Counter()
bad_num = []
for r in rows:
    ok, un, why = unit_ok(r["unit"])
    if ok:
        continue
    if why == "UNIT_MISSING":
        c_missing[r["unit"] or "(空)"] += 1
    else:
        c_unrec[r["unit"]] += 1

print("\n== UNIT_MISSING %d 行，" % sum(c_missing.values()))
print("   ", dict(c_missing.most_common(8)))

print("\n== UNIT_UNRECOGNIZABLE %d 行，top40 原值 ==" % sum(c_unrec.values()))
for u, n in c_unrec.most_common(40):
    print("   %-18r %5d" % (u, n))
print("   不同写法共 %d 种" % len(c_unrec))

print("\n== 价格非数值/非正样本 ==")
for r in rows:
    if r["ptype"] not in ("real", "integer") or r["price"] is None or (r["price"] or 0) <= 0:
        bad_num.append(r)
for r in bad_num[:15]:
    print("   p%-4s %-22s 单位%-6r 价%r (%s)" % (r["page"], r["name"][:22], r["unit"], r["price"], r["ptype"]))
print("   合计 %d" % len(bad_num))
con.close()
