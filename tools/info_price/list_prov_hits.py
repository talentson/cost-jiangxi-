# -*- coding: utf-8 -*-
"""列出表-05 明细里所有 PROVINCE_全省 命中行（4 条），并回查其来源页/城市归属。"""
import json, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
d = json.load(open(r"D:\dsh\计价软件\out\信息价\_gate\表05_合盛路_五个数.json", encoding="utf-8"))
rows = d.get("可算明细") or []
print("明细行数:", len(rows))
if rows:
    print("字段:", list(rows[0].keys()))
prov = [r for r in rows if "PROVINCE" in json.dumps(r, ensure_ascii=False)]
print("\n含 PROVINCE 的行:", len(prov))
for r in prov:
    print("  ", {k: r[k] for k in list(r.keys())[:12]})
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()
for r in prov:
    nm = r.get("材料") or r.get("name") or ""
    c.execute("""select id,page,seq,name,spec,unit,city,price from info_price
                 where period='2021-06' and city='全省' and name like ?""", (f"%{nm[:4]}%",))
    hits = c.fetchall()[:4]
    print(f"\n[{nm}] 库内全省行样例:")
    for h in hits:
        print("    ", h)
con.close()
