# -*- coding: utf-8 -*-
"""核查：review_flag 分布、2021-06 usable=0 构成、全库无因排除行。"""
import sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
cur = con.cursor()

print("== review_flag 分布 ==")
for r in cur.execute("select ifnull(review_flag,'(空)') k,count(*) c from info_price group by k order by c desc"):
    print("   %-24s %d" % (r["k"], r["c"]))
print("\n== unit_src 分布 ==")
for r in cur.execute("select ifnull(unit_src,'(空)') k,count(*) c from info_price group by k order by c desc limit 8"):
    print("   %-24s %d" % (r["k"], r["c"]))

print("\n== 2021-06 usable=0 构成 ==")
rows = [dict(r) for r in cur.execute("""select id,page,name,unit,price,ifnull(hard_error,'') he,
        ifnull(suspect_reason,'') sr, ifnull(unit_src,'') src, ifnull(price_scope,'') ps
        from info_price where issue='2021-06' and usable=0""")]
print("   合计 %d" % len(rows))
c = Counter()
for r in rows:
    key = ("硬错误" if r["he"] else ("原因:" + r["sr"] if r["sr"] else
           ("推断:" + (r["src"] or "-") if r["src"].startswith("推断") else
            ("城市:" + r["ps"] if r["ps"] == "UNKNOWN" else "无原因"))))
    c[key] += 1
for k, v in c.most_common():
    print("   %-30s %d" % (k, v))

print("\n== 全库无因排除（usable=0 且 he/sr 皆空）==")
none_ = [dict(r) for r in cur.execute("""select id,issue,page,name,unit,price,ifnull(unit_src,'') src,
        ifnull(price_scope,'') ps, ifnull(unit_norm,'') un from info_price where usable=0
        and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''""")]
print("   合计 %d 行" % len(none_))
c2 = Counter(("推断" if r["src"].startswith("推断") else ("UNKNOWN" if r["ps"] == "UNKNOWN" else "其他")) for r in none_)
print("   构成：", dict(c2))
for r in none_[:10]:
    print("   %-10s p%-4s %-20s 单位%-6r 价%-9s src=%-8s scope=%s" % (r["issue"][:10], r["page"], r["name"][:20], r["unit"], r["price"], r["src"] or "-", r["ps"]))
con.close()
