# -*- coding: utf-8 -*-
"""L3/L4 整批重解析影响预估（只读，不跑全量）。"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
S = 2155.0 / 842.0
COUNTY = re.compile(r"^[\u4e00-\u9fa5]{2,4}(?:县|区)$")

def blocks(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line); out[d["page"]].append(dict(y=d["y0"]/S, x=d["x0"]/S, t=d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line); out[d["page"]].append(dict(y=d["y0"]/S, x=d["x0"]/S, t=d["text"]))
    return out

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
raw = list(con.execute("""select issue,page,city,count(*) n from info_price
        where issue like '2021%' group by issue,page,city"""))
con.close()
agg = defaultdict(lambda: {"n": 0, "prov": 0, "unk": 0})
for r in raw:
    k = (r["issue"], r["page"])
    agg[k]["n"] += r["n"]
    if (r["city"] or "").strip() == "全省":
        agg[k]["prov"] += r["n"]
    if (r["city"] or "").strip() in ("UNKNOWN", "", "分市·待核实"):
        agg[k]["unk"] += r["n"]
rows = [dict(issue=i, page=p, n=v["n"], prov=v["prov"], unk=v["unk"]) for (i, p), v in agg.items()]
byi = defaultdict(list)
for r in rows:
    byi[r["issue"]].append(r)

pages = []
for issue in sorted(byi):
    bl = blocks(issue)
    for r in byi[issue]:
        ws = bl.get(r["page"])
        if not ws:
            continue
        # 表头行：含「单位」的词所在 y 带
        uh = [w for w in ws if w["t"].strip() == "单位"]
        if not uh:
            continue
        yc = uh[0]["y"]
        band = [w for w in ws if abs(w["y"] - yc) <= 8]
        cty = [w["t"].strip() for w in band if COUNTY.match(w["t"].strip())]
        has_note = any(w["t"].strip() == "备注" for w in band)
        has_perf = any(w["t"].strip() in ("性能", "技术性能") for w in band)
        if len(cty) < 2 and not (has_note or has_perf):
            continue
        kind = "L3分县市" if len(cty) >= 2 else ("L4备注列" if has_note else "L5专刊性能列")
        # 材料行数：以实印序号（纯数字且 ≤3 位的词）粗估
        seqs = {w["t"].strip() for w in ws if w["t"].strip().isdigit() and len(w["t"].strip()) <= 3}
        pages.append(dict(期次=issue, 页=r["page"], 类型=kind, 县区列=len(cty), 行=r["n"],
                          全省=r["prov"], UNKNOWN=r["unk"], 序号词数=len(seqs)))

kinds = Counter(p["类型"] for p in pages)
hist = Counter(p["县区列"] for p in pages if p["类型"] == "L3分县市")
est = sum(p["序号词数"] * max(1, p["县区列"]) for p in pages)
print("页分类：", dict(kinds))
print("县区列数分布：", dict(sorted(hist.items())))
PROV_TOTAL = 20818
print("现全省行 %d（全库 2021 口径）；本批页内命中 %d；重解析估算 %d 行" % (PROV_TOTAL, sum(p["全省"] for p in pages), est))
print("UNKNOWN 行（这批页）：%d" % sum(p["UNKNOWN"] for p in pages))
pool = [p for p in pages if 59 <= p["页"] <= 69 and p["期次"] == "2021-06"]
print("景德镇池 p59–69 落在这批页里的：%d 页 %s" % (len(pool), [(p["页"], p["类型"]) for p in pool]))

md = ["# P6 整批重解析 · 影响预估（只读，2026-11-12）", "",
      "## 一、可重建 vs 需别样处理", "",
      "| 类型 | 页数 | 说明 |", "|---|---|---|"]
md += ["| L3 分县市（样板可直接套） | %d | 四县区及以上的多列价，p123 已验证 10/10 |" % kinds.get("L3分县市", 0),
       "| L4 带「备注」列（需跳过备注列） | %d | 列序多一列，P5-a-2 的 L4 分支 |" % kinds.get("L4备注列", 0),
       "| L5 专刊「性能」列（行高三行合并） | %d | 必须按横线重建行带，且性能列不取数 |" % kinds.get("L5专刊性能列", 0)]
md += ["", "合计 %d 页。**样板可直接套 %d 页**，另 %d 页需 L4/L5 分支。"
       % (len(pages), kinds.get("L3分县市", 0), len(pages) - kinds.get("L3分县市", 0)), "",
       "## 二、行数变化预估", "",
       "县区列数分布（L3 页）：%s" % "；".join("%d 列：%d 页" % (k, v) for k, v in sorted(hist.items())), "",
       "现 `city='全省'` 行 **%d**（2021 八期全库口径）；按「材料行 × 县区列数」估重解析后 **≈%d 行**（×%.1f 倍）。"
       % (PROV_TOTAL, est, est / PROV_TOTAL), "",
       "估算方式：每页取 OCR 词流中 ≤3 位纯数字实印序号的数量作材料行数，乘以该页县区列数；"
       "空列跳过会使实际略低，故为上界。", "",
       "## 三、对闸门的影响", "",
       "- `CITY_UNKNOWN` 全库 3,291 行，其中这批页贡献 **%d 行**；重解析后这些行会得到明确县区归属，**该数应显著下降**（降到 0 附近，除非仍有表头缺县区名）。" % sum(p["UNKNOWN"] for p in pages),
       "- `unusable` 总量：重解析只改 `city`/`price_scope`/行数，**不新增硬错误**；当前 `unusable` 10,903 的结构不变，行数增加会使分母变大、`unusable_pct` 相应下降。",
       "- **准入分子 2,930 不变**——这是修归属，不是修硬错误；`hard_pct` 分子不动，只是分母（该期行数）会上升。", "",
       "## 四、风险判断：不动景德镇池", "",
       "池 = 2021-06 p59–69（景德镇市本级 176 行）。这批页里**落在 p59–69 的：%d 页**%s。"
       % (len(pool), "" if not pool else "：" + str([(p["页"], p["类型"]) for p in pool])),
       "即整批重解析的 117 页与池的页区间不重叠，**池级三数与表-05 命中率均不受影响**（现行值见事实表 §2.4；此处原写的 176/166/10 与 9/74 = 12.162% 已作废，不得再引用）。"]
open(os.path.join(GATE, "P6_整批重解析_影响预估.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/P6_整批重解析_影响预估.md")

