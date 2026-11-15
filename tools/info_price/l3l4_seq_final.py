# -*- coding: utf-8 -*-
"""20,818 行『全省』的完整归因（只读，最终版）。

两步：
  A. 逐页取标题（全页词流，『序号』上方、排除页眉「价格信息」），从标题抽城市/县区/新增
  B. 无标题页 = 分节续页 → 向前找**同期最近的带标题页**作分节头，继承其城市
产物：
  _gate\L3L4_页序城市推断.csv  逐页（含分节头、距离、归属、依据）
  _gate\L3L4_页序推断_回图5页.md
"""
import csv, json, os, re, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
OUTD = os.path.join(GATE, "_l3l4")
os.makedirs(OUTD, exist_ok=True)
CITY11 = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]

con = sqlite3.connect(DB)
pagemeta = {}
for iss, pg, n, prov in con.execute("""select issue,page,count(*),
        sum(case when trim(city)='全省' then 1 else 0 end)
        from info_price where issue like '2021%' group by issue,page"""):
    pagemeta[(iss, int(pg))] = (n, prov)
counties = sorted({(c or '').strip() for (c,) in con.execute(
    "select distinct city from info_price where issue like '2021%'")} - {'', '全省', '分市·待核实'} - set(CITY11),
    key=len, reverse=True)
con.close()

def load(issue):
    y, m = issue.split("-")
    tag = "%s年第%d期" % (y, int(m))
    for f in os.listdir(BLK):
        if f.endswith(".ocr.jsonl") and tag in f:
            d = defaultdict(list)
            for line in open(os.path.join(BLK, f), encoding="utf-8"):
                o = json.loads(line)
                d[o["page"]].append(o)
            return d
    return {}

def title_of(ws):
    """标题 = 首个『序号』行上方 ≥40pt 的连续词块（表头碎片如『增值税』『信息参考价』离序号行仅 15–25pt，必须排除）。"""
    yy = [w["y0"] for w in ws if w["text"].strip() == "序号"]
    if not yy:
        return ""
    lim = min(yy) - 40
    cand = [w for w in ws if 100 < w["y0"] < lim and w["text"].strip() != "价格信息"]
    cand.sort(key=lambda w: (w["y0"], w["x0"]))
    t = "".join(w["text"].strip() for w in cand)[:120]
    if not ("年" in t or "表" in t):
        return ""
    return t

issues = sorted({i for (i, p) in pagemeta})
titles = {}
allpages = {}
for iss in issues:
    st = load(iss)
    allpages[iss] = sorted(st)
    for pg, ws in st.items():
        titles[(iss, pg)] = title_of(ws)

def classify(t):
    city = next((c for c in CITY11 if c in t), "")
    cty = next((c for c in counties if c and c in t), "")
    if not t:
        return "", "", "无标题", ""
    if not city:
        return "全省", cty, "全省表", "全省"
    if "新增" in t:
        return city, cty, "某市新增地材", "L4"
    if ("各（县" in t) or ("各县" in t):
        return city, cty, "分县市多县区列", "L3"
    if "汇总表" in t:
        return city, cty, "某市汇总表", "CITY"
    return city, cty, "某市专表", "CITY"

rows = []
for (iss, pg), (n, prov) in sorted(pagemeta.items()):
    if not prov:
        continue
    t = titles.get((iss, pg), "")
    city, cty, kind, tier = classify(t)
    head_pg, head_t, dist = (pg, t, 0)
    if not t:
        # 向前找同期最近的带标题页
        cands = [p for p in allpages.get(iss, []) if p < pg and titles.get((iss, p))]
        if cands:
            head_pg = max(cands); head_t = titles[(iss, head_pg)]; dist = pg - head_pg
            city, cty, kind, tier = classify(head_t)
            if kind == "无标题":
                city, kind, tier = "全省", "全省表", "全省"
        else:
            city, kind, tier = "", "无标题且无前页", ""
    else:
        head_pg, head_t, dist = pg, t, 0
    rows.append(dict(期次=iss, 页=pg, 行数=n, 全省行=prov, 标题=t,
                     分节头页=head_pg, 分节头标题=head_t, 距离=dist,
                     城市归属=city, 县区=cty, 分节类型=kind, 档=tier,
                     依据=("标题" if dist == 0 and t else ("前向第%d页标题" % dist if t == "" and kind != "无标题且无前页" else "无"))))

p = os.path.join(GATE, "L3L4_页序城市推断.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    fh.write("\n# 20,818 加总（field,value）\n")
    bal = [("全省表_页", sum(1 for r in rows if r["档"] == "全省")),
           ("全省表_行", sum(r["全省行"] for r in rows if r["档"] == "全省")),
           ("某市_页", sum(1 for r in rows if r["档"] in ("L4", "CITY"))),
           ("某市_行", sum(r["全省行"] for r in rows if r["档"] in ("L4", "CITY"))),
           ("分县市多县区列_页", sum(1 for r in rows if r["档"] == "L3")),
           ("分县市多县区列_行", sum(r["全省行"] for r in rows if r["档"] == "L3")),
           ("未归属_页", sum(1 for r in rows if not r["档"])),
           ("未归属_行", sum(r["全省行"] for r in rows if not r["档"])),
           ("合计_页", len(rows)), ("合计_行", sum(r["全省行"] for r in rows))]
    for k, v in bal:
        fh.write("%s,%s\n" % (k, v))
    fh.write("check,%d\n" % (sum(r["全省行"] for r in rows if r["档"] == "全省")
                              + sum(r["全省行"] for r in rows if r["档"] in ("L4", "CITY"))
                              + sum(r["全省行"] for r in rows if r["档"] == "L3")
                              + sum(r["全省行"] for r in rows if not r["档"])))

print("== 按分节类型（页 / 全省行）==")
a = defaultdict(lambda: [0, 0])
for r in rows:
    x = a[r["分节类型"]]; x[0] += 1; x[1] += r["全省行"]
for k, v in sorted(a.items(), key=lambda kv: -kv[1][1]):
    print("  %-14s %3d 页 %6d 行" % (k, v[0], v[1]))
print("  合计 %d 页 %d 行" % (len(rows), sum(r["全省行"] for r in rows)))
print("\n== 按城市归属（页 / 行）==")
b = defaultdict(lambda: [0, 0])
for r in rows:
    x = b[r["城市归属"] or "(未归属)"]; x[0] += 1; x[1] += r["全省行"]
for k, v in sorted(b.items(), key=lambda kv: -kv[1][1]):
    print("  %-10s %3d 页 %6d 行" % (k, v[0], v[1]))
print("\n距离分布:", dict(sorted(Counter(r["距离"] for r in rows).items())))
print("最大距离:", max(r["距离"] for r in rows))
print("->", p)

# 回图抽样建议：分节头页（标题页）5 个，跨期次、跨城市
heads = []
seen = set()
for r in rows:
    if r["距离"] == 0 and r["城市归属"] and r["城市归属"] != "全省" and r["期次"] not in seen:
        seen.add(r["期次"]); heads.append(r)
print("\n回图候选（分节头页）：")
for r in heads:
    print("  %s p%-4s %s | %s" % (r["期次"], r["页"], r["城市归属"], r["标题"][:50]))
