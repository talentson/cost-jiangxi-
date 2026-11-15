# -*- coding: utf-8 -*-
"""收口：① 2 条孤立错误行出清单并置 usable=0；② info_meta 写城市列位/全量自检两行。
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")

ISO = [
    dict(期次="2023-06-01_江西省材料价格参考信息2023年第6期", 页码=6, 名称="球阀", 规格="",
         城市="景德镇", 库内价=20.01,
         原图整行="南昌13.81｜九江12.55｜上饶/｜抚州/｜宜春13.8｜吉安12.81｜赣州/｜景德镇13.81｜萍乡/｜新余/｜鹰潭/",
         定性="孤立错误行：库内价在原图整行任何城市列都找不到，非串列、非同名两规格"),
    dict(期次="2025-06-04_江西省材料价格参考信息2025年第5期", 页码=6, 名称="铜杆闸阀", 规格="",
         城市="吉安", 库内价=266.50,
         原图整行="南昌251.41｜九江269.84｜上饶/｜抚州/｜宜春/｜吉安225.50｜赣州/｜景德镇257.12｜萍乡/｜新余/｜鹰潭/",
         定性="孤立错误行：库内价在原图整行任何城市列都找不到；最近列九江269.84差3.34，不相等"),
]
p = os.path.join(GATE, "孤立错误行.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(ISO[0].keys())); w.writeheader(); w.writerows(ISO)
con = sqlite3.connect(DB)
cur = con.cursor()
n = 0
for r in ISO:
    cur.execute("""update info_price set usable=0, suspect_reason='孤立错误行·原图整行无此价'
                   where issue=? and page=? and name=? and city=? and abs(ifnull(price,0)-?)<0.011""",
                (r["期次"], r["页码"], r["名称"], r["城市"], r["库内价"]))
    n += cur.rowcount
cur.execute("create table if not exists info_meta(key text primary key, value text)")
meta = {
    "city_columns": "2023–26 城市列位：相邻列命中 0（抽检 40 行，三分类判定）；孤立错误 2 行已置 usable=0（_gate/孤立错误行.csv）",
    "full_selfcheck": ("全量列位自检：核心（价格与量纲）出错率 1.52%（闸门 0.5%→未过）；"
                       "辅助（序号与登记）6.15%（其中「单位不在基础集」15,618 属不参与分布比较，移出后 0.39%）"),
    "seq_unavailable": "seq 字段在竖版/部分横版行普遍为空：全库 271,505 行中仅 6.4% 有合法序号；下游不得用 seq 做键，用 页码+名称+规格 定位",
}
for k, v in meta.items():
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
con.commit()
print("孤立错误行置不可用 %d 行 -> %s" % (n, p))
for k, v in cur.execute("select key,value from info_meta where key in ('city_columns','full_selfcheck','seq_unavailable')"):
    print("  %-16s %s" % (k, v))
con.close()
