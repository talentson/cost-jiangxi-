# -*- coding: utf-8 -*-
"""族分组探针：水/电/型材/木材 命中的行，以及「未归类」族按单位分组的规模。"""
import os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
rows = con.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
                             price,ifnull(unit_norm,'') unit_norm,ifnull(usable,1) usable
                      from info_price""").fetchall()
print("全库 %d 行" % len(rows))

for target in ("水", "电", "电费"):
    sub = [r for r in rows if r["name"].strip() == target]
    print("\n== 名称整名『%s』 %d 行 ==" % (target, len(sub)))
    print("   价格区间 %.2f ~ %.2f ; 单位 %s" % (
        min(x["price"] for x in sub) if sub else 0, max(x["price"] for x in sub) if sub else 0,
        dict(Counter(x["unit"] for x in sub))))

# 未归类 与 能源 族按 unit_norm 分组的规模（看混组有多严重）
agg = defaultdict(Counter)
fam_of = {}
for r in rows:
    f = T.info_family_of(r["name"], r["spec"], r["unit"])
    fam_of[r["id"]] = f
    agg[f][r["unit_norm"] or "(NULL)"] += 1
for f in ("未归类", "能源"):
    tot = sum(agg[f].values())
    print("\n== 族『%s』 %d 行，按 unit_norm 分组 ==" % (f, tot))
    for u, c in agg[f].most_common(12):
        print("   %-8s %6d" % (u, c))

print("\n== 未归类 族里 m3/kg/m2/t 组的名称样本 ==")
for u in ("m3", "kg", "m2", "t"):
    names = [r["name"] for r in rows if fam_of[r["id"]] == "未归类" and (r["unit_norm"] or "") == u]
    print("  %-4s %5d 行  例：%s" % (u, len(names), "、".join(dict.fromkeys(names).keys().__iter__().__next__() for _ in [0]) if names else ""))
    seen = list(dict.fromkeys(names))[:12]
    print("        %s" % "、".join(seen))
con.close()
