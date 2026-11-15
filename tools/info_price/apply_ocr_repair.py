# -*- coding: utf-8 -*-
"""回填 ocr2021_06_repair.csv 里 price_changed=Y 的 85 行价格。

只改 price（原值备份到 price_ocr_before），加 price_src='OCR_REPAIR'；
unit 未变（unit_changed 全空），不动 unit/unit_src。
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
P = r"D:\dsh\计价软件\out\信息价\_gate\ocr2021_06_repair.csv"
con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("price_src", "price_ocr_before"):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s" % (c, "text" if c == "price_src" else "real"))

rows = [r for r in csv.DictReader(open(P, encoding="utf-8-sig")) if r["price_changed"] == "Y"]
print("待回填 %d 行" % len(rows))
done, miss, dup = 0, [], 0
for r in rows:
    try:
        newp = float(r["new_price"])
    except Exception:
        miss.append((r["page"], r["name"], "new_price 非数"))
        continue
    q = cur.execute("""select id,price from info_price where issue='2021-06' and page=?
                       and name=? and (abs(price-?)<0.01 or abs(ifnull(price,0))<0.01)""",
                    (r["page"], r["name"], float(r["db_price"] or 0))).fetchall()
    if len(q) != 1:
        miss.append((r["page"], r["name"], "定位 %d 条" % len(q)))
        if len(q) > 1:
            dup += 1
        continue
    rid, old = q[0]
    cur.execute("""update info_price set price=?, price_ocr_before=?, price_src='OCR_REPAIR',
                   price_norm=case when unit_norm is null then null
                                   else round(? * (case when unit='t' then 0.001
                                                        when unit='千块' then 0.001
                                                        when unit='百块' then 0.01
                                                        when unit='百米' then 0.01
                                                        when unit='千根' then 0.001
                                                        when unit='斤' then 2.0
                                                        when unit='l' then 1000.0
                                                        when unit='mm' then 0.001
                                                        else 1.0 end), 6) end
                   where id=?""", (newp, old, newp, rid))
    done += 1
con.commit()
print("回填 %d 行；未定位 %d（其中多条歧义 %d）" % (done, len(miss), dup))
for m in miss[:10]:
    print("   ", m)
cur.execute("insert or replace into info_meta(key,value) values(?,?)",
            ("ocr_repair_2021_06", "85 行价格按 400dpi 重识别回填（price_src='OCR_REPAIR'），"
                                   "原值留在 price_ocr_before；单位 0 行变更"))
con.commit()
print("库内 price_src='OCR_REPAIR'：%d" % cur.execute("select count(*) from info_price where price_src='OCR_REPAIR'").fetchone()[0])
con.close()
