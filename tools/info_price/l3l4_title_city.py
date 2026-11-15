# -*- coding: utf-8 -*-
"""20,818 行『全省』的完整归因 + 标题判城市（只读）。

方法：复用 ocr2021_blocks 的**全页词流**（每期一个 .ocr.jsonl，覆盖全部页码），
取『序号』表头词上方的词作页标题（排除页眉「价格信息」），从标题抽城市/县区/新增，
与 v3 三档交叉，给 20,818 行完整归因。
输出：
  _gate\L3L4_页标题城市.csv   逐页
  _gate\L3L4_页序城市推断.csv 增加「标题城市」列（覆盖写，保留加总尾块）
"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUTD = os.path.join(GATE, "_l3l4")
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]

con = sqlite3.connect(DB)
pageprov = {}
for iss, pg, n, prov in con.execute("""select issue,page,count(*),
        sum(case when trim(city)='全省' then 1 else 0 end)
        from info_price where issue like '2021%' group by issue,page
        having sum(case when trim(city)='全省' then 1 else 0 end)>0"""):
    pageprov[(iss, int(pg))] = (n, prov)
counties = set()
for (c,) in con.execute("select distinct city from info_price where issue like '2021%'"):
    c = (c or '').strip()
    if c and c not in ('全省', '分市·待核实') and c not in CITY11:
        counties.add(c)
con.close()
print("含全省行的页 %d，县区名词表 %d 个" % (len(pageprov), len(counties)))

def load_stream(issue):
    y, m = issue.split("-")
    tag = "%s年第%d期" % (y, int(m))
    # 文件名形如 江西省材料价格参考信息2021年第6期.ocr.jsonl
    for f in os.listdir(BLK):
        if f.endswith(".ocr.jsonl") and tag in f:
            d = defaultdict(list)
            for line in open(os.path.join(BLK, f), encoding="utf-8"):
                o = json.loads(line)
                d[o["page"]].append(o)
            return d
    return {}

cache = {}
def words(issue, pg):
    if issue not in cache:
        cache[issue] = load_stream(issue)
    return cache[issue].get(pg) or []

def title_of(ws):
    yy = [w["y0"] for w in ws if w["text"].strip() in ("序号",)]
    lim = min(yy) - 5 if yy else 330
    cand = [w for w in ws if w["y0"] < lim and w["y0"] > 100
            and w["text"].strip() not in ("价格信息",)]
    cand.sort(key=lambda w: (w["y0"], w["x0"]))
    return "".join(w["text"].strip() for w in cand)

v3k = {}
for r in csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), encoding="utf-8-sig")):
    v3k[(r["期次"], int(r["页"]))] = r

out = []
for (iss, pg), (n, prov) in sorted(pageprov.items()):
    t = title_of(words(iss, pg))
    city = next((c for c in CITY11 if c in t), "")
    cty = next((c for c in sorted(counties, key=len, reverse=True) if c in t), "")
    if not city and cty and cty[:2] in [c[:2] for c in CITY11]:
        pass
    if "新增" in t and city:
        v = "L4某市新增地材"
    elif ("汇总表" in t or "各（县" in t or "各县" in t or cty) and city:
        v = "L3分县市表"
    elif city:
        v = "某市专表"
    elif t:
        v = "全省表"
    else:
        v = "无标题(沿用v3)"
    r3 = v3k.get((iss, pg))
    out.append(dict(期次=iss, 页=pg, 行数=n, 全省行=prov, 标题=t,
                    标题城市=city, 标题县区=cty, 标题判定=v,
                    v3判定=r3["判定"] if r3 else "未入候选集", 列数=r3["列数"] if r3 else "",
                    是否候选="是" if r3 else "否"))

p = os.path.join(GATE, "L3L4_页标题城市.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)

print("\n== 标题判定 × 行（页数 / 全省行）==")
agg = defaultdict(lambda: [0, 0])
for r in out:
    a = agg[r["标题判定"]]; a[0] += 1; a[1] += r["全省行"]
for k, v in sorted(agg.items(), key=lambda kv: -kv[1][1]):
    print("  %-16s %3d 页  %6d 行" % (k, v[0], v[1]))
print("  %-16s %3d 页  %6d 行" % ("合计", sum(v[0] for v in agg.values()), sum(v[1] for v in agg.values())))

print("\n== 标题带城市的页（逐页）==")
for r in out:
    if r["标题城市"]:
        print("  %s p%-4s %-14s %5d 行 | %s" % (r["期次"], r["页"], r["标题判定"], r["全省行"], r["标题"][:55]))

print("\n== 无标题页（前 20）==")
nn = [r for r in out if not r["标题"]]
print("  共 %d 页 / %d 行" % (len(nn), sum(r["全省行"] for r in nn)))
for r in nn[:20]:
    print("    %s p%-4s %5d 行 %s" % (r["期次"], r["页"], r["全省行"], r["v3判定"]))

print("\n== v3 L4 与标题判定交叉 ==")
cross = Counter((r["v3判定"], r["标题判定"]) for r in out)
for k, v in cross.most_common():
    print("  %-22s × %-16s %3d 页" % (k[0], k[1], v))
print("->", p)
