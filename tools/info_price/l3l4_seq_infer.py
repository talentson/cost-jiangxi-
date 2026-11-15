# -*- coding: utf-8 -*-
"""L4 页城市：页序邻接推断（只读）。

对每个 L4 页（451 页）：
  取同期前 3 页 / 后 3 页各自的库内主城市（city 众数，排除『全省』与空）
  → 取「最近的有效前页/后页」城市作前后证据
  → 前=后 → 推断城市 + 一致=是；否则 AMBIGUOUS
输出 _gate\L3L4_页序城市推断.csv（含 20,818 加总表尾块）
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUTD = os.path.join(GATE, "_l3l4")

con = sqlite3.connect(DB)
# 逐页城市分布
pagedist = defaultdict(Counter)
pageinfo = {}
for iss, pg, city, n in con.execute("""
        select issue,page,city,count(*) from info_price where issue like '2021%'
        group by issue,page,city"""):
    pagedist[(iss, int(pg))][ (city or '').strip() ] += n
for iss, pg, n, prov in con.execute("""
        select issue,page,count(*),sum(case when trim(city)='全省' then 1 else 0 end)
        from info_price where issue like '2021%' group by issue,page"""):
    pageinfo[(iss, int(pg))] = (n, prov)
con.close()

def main_city(k):
    """该页主城市（排除全省/空）；返回 (city, n) 或 (None, 0)"""
    d = pagedist.get(k) or Counter()
    c = {kk: v for kk, v in d.items() if kk not in ('', '全省', '分市·待核实')}
    if not c:
        return None, 0
    top = max(c.items(), key=lambda kv: kv[1])
    return top[0], top[1]

# L4 页
l4 = [r for r in csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), encoding="utf-8-sig"))
      if r["判定"].startswith("L4")]
print("L4 页数 %d，全省行 %d" % (len(l4), sum(int(r["全省行"]) for r in l4)))

# 各期页范围
issues = sorted({r["期次"] for r in l4})
rng = {}
for iss in issues:
    ps = [p for (i, p) in pageinfo if i == iss]
    rng[iss] = (min(ps), max(ps))

out, stat = [], Counter()
rows_ok = rows_amb = 0
for r in l4:
    iss, pg = r["期次"], int(r["页"])
    prov = int(r["全省行"])
    front, back = [], []
    for k in (1, 2, 3):
        q = pg - k
        if q < rng[iss][0]:
            front.append((q, '—', 0))
        else:
            c, n = main_city((iss, q))
            front.append((q, c or '全省页', n))
    for k in (1, 2, 3):
        q = pg + k
        if q > rng[iss][1]:
            back.append((q, '—', 0))
        else:
            c, n = main_city((iss, q))
            back.append((q, c or '全省页', n))
    fc = next((t for t in front if t[1] not in ('全省页', '—')), None)
    bc = next((t for t in back if t[1] not in ('全省页', '—')), None)
    if fc and bc and fc[1] == bc[1]:
        ifc, verdict = fc[1], "是"
        rows_ok += prov
    else:
        ifc, verdict = "", "AMBIGUOUS"
        rows_amb += prov
    seq = " ‖ ".join(["前:" + " ".join("p%s=%s" % (t[0], t[1]) for t in front),
                      "后:" + " ".join("p%s=%s" % (t[0], t[1]) for t in back)])
    out.append(dict(期次=iss, 页=pg, 全省行=prov, 列数=r["列数"], 判定=r["判定"],
                    推断城市=ifc, 前后一致=verdict, 前页城市=fc[1] if fc else "",
                    后页城市=bc[1] if bc else "", 依据=seq))
    stat[verdict] += 1

print("前后一致 %d 页 / %d 行；AMBIGUOUS %d 页 / %d 行"
      % (stat["是"], rows_ok, stat["AMBIGUOUS"], rows_amb))
cc = Counter(x["推断城市"] for x in out if x["推断城市"])
print("推断城市分布：", dict(cc.most_common()))

p = os.path.join(GATE, "L3L4_页序城市推断.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    fh.write("\n# 20,818 加总表（field:value）\n")
    bal = [("L3县市表页数", 7), ("L3全省行", 199), ("L4页数", 451), ("L4全省行", 15177),
           ("全省表页数", 13), ("全省表全省行", 372),
           ("其余页数(7列/无词流)", 151), ("其余全省行", 5070),
           ("候选集页数", 471), ("候选集全省行", 15748),
           ("合计页数", 622), ("合计全省行", 20818)]
    for k, v in bal:
        fh.write("%s,%s\n" % (k, v))
    fh.write("check,%d\n" % (199 + 15177 + 372 + 5070))
print("->", p)
