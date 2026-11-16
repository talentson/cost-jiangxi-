# -*- coding: utf-8 -*-
"""L3 分县市表 影响面（只读）：
  ① 2021 八期扫 L3 页（有 OCR blocks 的页用几何+表头判定；无 blocks 的页用库内签名标「疑似」）
  ② p123 库内 28 行 × 等于第几列（1/2/3/4）
产物：_gate\\L3_分县市表_影响面.md、_gate\\p123_列对应.csv
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
ROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
S = 2155.0 / 842.0

PDFI = {}
for dp, _, fs in os.walk(ROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDFI.setdefault(f, os.path.join(dp, f))


def blocks_for(issue):
    ym = issue.replace("-", "")[:6]
    out = defaultdict(list)
    p1 = os.path.join(BLK, "upright_%s.jsonl" % ym)
    if os.path.exists(p1):
        for line in open(p1, encoding="utf-8"):
            d = json.loads(line)
            out[d["page"]].append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S, text=d["text"]))
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    d = json.loads(line)
                    out[d["page"]].append(dict(x0=d["x0"] / S, y0=d["y0"] / S, x1=d["x1"] / S, y1=d["y1"] / S, text=d["text"]))
    return out


con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city,ifnull(price_scope,'') scope,hard_error from info_price
        where issue like '2021%'""" )]
con.close()
byissue = defaultdict(list)
for r in rows:
    byissue[r["issue"]].append(r)

COUNTY = re.compile(r"^[\u4e00-\u9fa5]{2,4}(区|县)$")
summary, l3_pages = [], []
for issue in sorted(byissue):
    bl = blocks_for(issue)
    pages = sorted({r["page"] for r in byissue[issue]})
    l3 = []
    for p in pages:
        ws = bl.get(p)
        if not ws:
            continue
        # 表头行：含「单位」的词所在行带
        uh = [w for w in ws if w["text"].strip() == "单位"]
        if not uh:
            continue
        yc = (uh[0]["y0"] + uh[0]["y1"]) / 2
        band = [w for w in ws if abs((w["y0"] + w["y1"]) / 2 - yc) <= 8]
        county = [w["text"].strip() for w in band if COUNTY.match(w["text"].strip())]
        if len(county) >= 2:
            l3.append((p, county))
    sig = [p for p in pages if sum(1 for r in byissue[issue] if r["page"] == p
                                   and r["city"] == "全省") >= 5]
    l3_pages += [(issue, p, c) for p, c in l3]
    prov = sum(1 for r in byissue[issue] if r["city"] == "全省")
    summary.append((issue, len(byissue[issue]), len(l3), sorted(set(sig) - {x[0] for x in l3}), prov))

print("期次      行数  几何确认L3页  疑似(库内全省≥5行)页  全省行数")
for s in summary:
    print("%-9s %5d      %2d          %-24s %5d" % (s[0], s[1], s[2], str(s[3])[:24], s[4]))
print("\n几何确认的 L3 页：", [(i, p, c) for i, p, c in l3_pages])

# ② p123 列对应
p123 = [r for r in byissue.get("2021-06", []) if r["page"] == 123]
grid = list(csv.reader(open(os.path.join(GATE, "P5-b_p123线格抽取.csv"), encoding="utf-8-sig")))
hdr, body = grid[0], grid[1:]
cols = {}
for b in body:
    if len(b) < 13:
        continue
    cols[(b[2].strip(), b[3].strip())] = [b[9], b[10], b[11], b[12]]
out = []
for r in p123:
    key = None
    for k in cols:
        if k[0] and (k[0][:4] in r["name"] or r["name"][:4] in k[0]):
            key = k
            break
    vals = cols.get(key, ["", "", "", ""])
    p = "%.2f" % (r["price"] or 0)
    hit = [i + 1 for i, v in enumerate(vals) if v.strip() and abs(float(v) - (r["price"] or 0)) < 0.01]
    out.append(dict(id=r["id"], 序号=r["seq"], 名称=r["name"], 规格=r["spec"], 库内价=r["price"],
                    库内城市=r["city"], 库内口径=r["scope"],
                    列1_湘东=vals[0], 列2_莲花=vals[1], 列3_上栗=vals[2], 列4_芦溪=vals[3],
                    等于第几列=(",".join(map(str, hit)) if hit else "未命中")))
with open(os.path.join(GATE, "p123_列对应.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)
c = Counter(x["等于第几列"] for x in out)
print("\np123 库内 %d 行 → 列对应：%s" % (len(out), dict(c)))
for x in out[:6]:
    print("   %s %-10s 价%-9s 列=%s" % (x["id"], x["名称"][:10], x["库内价"], x["等于第几列"]))

md = ["# L3 分县市表 · 影响面（只读，2026-11-12）", "",
      "## 一、扫描结果（2021 八期）", "",
      "| 期次 | 行数 | 几何确认 L3 页 | 疑似 L3 页（库内『全省』≥5 行且无 blocks） | 全省行数 |",
      "|---|---|---|---|---|"]
for s in summary:
    md.append("| %s | %d | %d | %s | %d |" % (s[0], s[1], s[2], "、".join(map(str, s[3])) or "-", s[4]))
md += ["", "几何确认的 L3 页（表头行含 ≥2 个县区词）：", ""]
for i, p, c in l3_pages:
    md.append("- %s p%s：%s" % (i, p, "、".join(c)))
md += ["", "## 二、p123 列对应", "",
       "库内 %d 行按价格比对四列（湘东/莲花/上栗/芦溪）：**%s**"
       % (len(out), "；".join("%s → %d 行" % (k, v) for k, v in c.most_common())), "",
       "| id | 序号 | 名称 | 库内价 | 列1 湘东 | 列2 莲花 | 列3 上栗 | 列4 芦溪 | 等于第几列 |",
       "|---|---|---|---|---|---|---|---|---|"]
for x in out:
    md.append("| %s | %s | %s | %s | %s | %s | %s | %s | **%s** |"
              % (x["id"], x["序号"], x["名称"][:12], x["库内价"], x["列1_湘东"], x["列2_莲花"],
                 x["列3_上栗"], x["列4_芦溪"], x["等于第几列"]))
md += ["", "## 三、定性", "",
       "p123 是萍乡**分县市表**（湘东区/莲花县/上栗县/芦溪县），库内 28 行全部 `city='全省'`、"
       "`price_scope='PROVINCE_全省'`，价格恒等于**第 4 列（芦溪县）**——四县市价被压成一列，且取最后一列。",
       "`H3_UNIT_MISSING` 的成因也随之清楚：`spec` 把单位吞了（如 `HPB235Φ10以内综合 t`），单位列为空是**同一次错位的两个症状**。",
       "", "## 四、改法（待用户拍板，本轮不改库）", "",
       "不是补单位，而是**按县市拆行 + 恢复城市归属**：一行材料拆成 4 行、`city` 分别写四县区、"
       "`price_scope='COUNTY_县区'`；同时把 `spec` 里的单位还原到 `unit`。",
       "影响面：p123 一页 28 行 → 约 104 行；牵动行数、`unusable`、`CITY_UNKNOWN`、以及池级口径（市本级池不含县区，暂不受影响；现行三数见事实表 §2.4，旧值 176/166/10 已作废）。"]
open(os.path.join(GATE, "L3_分县市表_影响面.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("-> _gate/L3_分县市表_影响面.md、p123_列对应.csv")
