# -*- coding: utf-8 -*-
"""L4 页序推断·补充诊断（只读，不作归属建议）：
1) 连续块划分：同期内 L4 页按页号连成块，给块内页数与行数
2) 最近有效页：同期内向前/向后找最近的、库内主城市非『全省』的页，记距离与城市
3) 若块前块后城市一致 → 记『块级一致』，仅供诊断
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUTD = os.path.join(GATE, "_l3l4")

con = sqlite3.connect(DB)
pagedist = defaultdict(Counter)
for iss, pg, city, n in con.execute("""select issue,page,city,count(*) from info_price
        where issue like '2021%' group by issue,page,city"""):
    pagedist[(iss, int(pg))][(city or '').strip()] += n
allpages = defaultdict(set)
for (i, p) in pagedist:
    allpages[i].add(p)
con.close()

def main_city(k):
    d = pagedist.get(k) or Counter()
    c = {kk: v for kk, v in d.items() if kk not in ('', '全省', '分市·待核实')}
    return (max(c.items(), key=lambda kv: kv[1]) if c else (None, 0))

l4 = [r for r in csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), encoding="utf-8-sig"))
      if r["判定"].startswith("L4")]
byissue = defaultdict(list)
for r in l4:
    byissue[r["期次"]].append(int(r["页"]))

blocks = []
for iss, ps in byissue.items():
    ps = sorted(ps)
    cur = [ps[0]]
    for p in ps[1:]:
        if p == cur[-1] + 1:
            cur.append(p)
        else:
            blocks.append((iss, cur[0], cur[-1], len(cur))); cur = [p]
    blocks.append((iss, ps[0] if len(ps) == 1 else cur[0], cur[-1], len(cur)))
blocks.sort()
print("L4 连续块 %d 个，块页数分布 %s" % (len(blocks), Counter(b[3] for b in blocks).most_common()))
rows_of = {(r["期次"], int(r["页"])): int(r["全省行"]) for r in l4}

diag = []
ok = amb = 0
ok_rows = amb_rows = 0
for iss, a, b, n in blocks:
    pb, _ = main_city((iss, a - 1)) if a - 1 in allpages[iss] else (None, 0)
    pa, _ = main_city((iss, b + 1)) if b + 1 in allpages[iss] else (None, 0)
    same = bool(pb and pa and pb == pa)
    for p in range(a, b + 1):
        if (iss, p) not in rows_of:
            continue
        prov = rows_of[(iss, p)]
        diag.append(dict(期次=iss, 页=p, 块=f"p{a}-p{b}({n}页)", 块前页城市=pb or "", 块后页城市=pa or "",
                         块级一致="是" if same else "否", 全省行=prov))
        if same:
            ok += 1; ok_rows += prov
        else:
            amb += 1; amb_rows += prov
print("块级前后一致：%d 页 / %d 行；不一致：%d 页 / %d 行" % (ok, ok_rows, amb, amb_rows))
print("块级一致的城市分布：", dict(Counter((d["块前页城市"], d["期次"]) for d in diag if d["块级一致"] == "是").most_common(10)))

p = os.path.join(OUTD, "seq_diag_blocks.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(diag[0].keys())); w.writeheader(); w.writerows(diag)
print("->", p)

# 抽 5 页回图候选：跨期次、跨块、块级一致，便于比对
cands = [d for d in diag if d["块级一致"] == "是"]
picked = []
seen = set()
for d in cands:
    if d["期次"] in seen:
        continue
    seen.add(d["期次"]); picked.append(d)
    if len(picked) == 5:
        break
print("\n回图抽样：")
for d in picked:
    print("  %s p%s 块%s 前=%s 后=%s 行%s" % (d["期次"], d["页"], d["块"], d["块前页城市"], d["块后页城市"], d["全省行"]))
