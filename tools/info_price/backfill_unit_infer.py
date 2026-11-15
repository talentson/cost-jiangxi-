# -*- coding: utf-8 -*-
"""单位「可唯一推断」回填（不覆盖 unit 原字段）。

规则（严格）：
  1. 只处理单位为空/不可识别的行；
  2. 按其「名称+规格」在**全库**检索出现过的合法单位，必须**只有一种**；
  3. 回填 unit_norm=<该单位>，unit_src='推断·同名唯一'，unit_status='INFERRED'，unit_fix=1；
     `unit` 原文一律不动（'/' 也留着），可追溯。
  4. 另：2021-06 杉木板、枋料（m²→m³ 已推断）在同族同量纲内重判，不超分布则恢复 usable=1。

输出：_gate/单位推断回填.csv
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T
from gate_units import BASE, CONV, unit_ok

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
for c in ("unit_status", "unit_fix"):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s" % (c, "text" if c == "unit_status" else "integer"))

rows = [dict(r) for r in cur.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,
        ifnull(unit,'') unit,price,ifnull(unit_norm,'') unit_norm,ifnull(unit_src,'') unit_src
        from info_price""")]
pool = defaultdict(Counter)
for r in rows:
    ok, un, _ = unit_ok(r["unit"])
    if ok:
        pool[(r["name"].strip(), r["spec"].strip())][un] += 1

done, skip = [], Counter()
for r in rows:
    ok = unit_ok(r["unit"])[0]
    if ok:
        continue
    if r["unit_norm"] in BASE and r["unit_src"].startswith("推断"):
        skip["已有推断"] += 1
        continue
    cand = pool.get((r["name"].strip(), r["spec"].strip()), Counter())
    if len(cand) != 1:
        skip["多候选" if cand else "无参照"] += 1
        continue
    un = list(cand)[0]
    k = CONV.get(un, (un, 1.0))[1]
    norm = CONV.get(un, (un, 1.0))[0]
    pn = round(r["price"] * k, 6) if r["price"] else None
    cur.execute("""update info_price set unit_norm=?, unit_src='推断·同名唯一',
                   unit_status='INFERRED', unit_fix=1, price_norm=? where id=?""",
                (un, pn, r["id"]))
    done.append(dict(期次=r["issue"], 页=r["page"], 序号=r["seq"], 名称=r["name"],
                     规格=r["spec"], 原单位=r["unit"], 推断单位=un,
                     归一量纲=norm, 价格=r["price"], price_norm=pn))
con.commit()
print("单位推断回填 %d 行；跳过 %s" % (len(done), dict(skip)))
print("  按期次前六：", dict(Counter(d["期次"][:7] for d in done).most_common(6)))

# 杉木板重判
sub = cur.execute("""select id,price_norm from info_price
                     where unit_norm='m3' and name like '%杉木%'""").fetchall()
vals = sorted(x["price_norm"] for x in sub if x["price_norm"])
if len(vals) >= 5:
    med = vals[len(vals) // 2]
    print("\n杉木板同族 m3 样本 %d，中位 %.2f" % (len(vals), med))
    for x in sub:
        pn = x["price_norm"]
        if pn and med / 2 <= pn <= med * 2:
            cur.execute("""update info_price set usable=1, suspect_reason=null
                           where id=? and issue='2021-06'""", (x["id"],))
            print("   恢复 id=%s %.2f（中位 %.2f）" % (x["id"], pn, med))
else:
    print("\n杉木板同族 m3 样本 %d 条，不足 5，保留 unusable 待核实" % len(vals))
con.commit()

with open(os.path.join(GATE, "单位推断回填.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    if done:
        w = csv.DictWriter(fh, fieldnames=list(done[0].keys()))
        w.writeheader()
        w.writerows(done)
print("-> _gate/单位推断回填.csv")
con.close()
