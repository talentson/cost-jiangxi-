# -*- coding: utf-8 -*-
"""city 可靠性抽检 10 行（横版 5 + 竖版 5）：
  横版：核该行在「城市列 x 区间」内的词是否等于库内 price（列位对应）；
  竖版：核页标题城市是否等于库内 city（城市来源）。
输出：_gate/city抽检10行.csv + 控制台判定。
"""
import csv, glob, os, random, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf
WS = r"D:\dsh\计价软件"
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
SRC = os.path.join(WS, "out", "信息价", "csv_v3")
CITY = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]


def find_pdf(issue):
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith(issue[:10]))
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


rows = []
for p in sorted(glob.glob(os.path.join(SRC, "*.csv"))):
    issue = os.path.basename(p)[:-4]
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        rows.append((issue, r))
h = [x for x in rows if x[1].get("布局") == "横版全省"]
v = [x for x in rows if x[1].get("布局") == "竖版单市"]
rnd = random.Random(20261111)
sample = rnd.sample(h, 5) + rnd.sample(v, 5)
doc_cache = {}
out = []
for issue, r in sample:
    if issue not in doc_cache:
        doc_cache[issue] = pymupdf.open(find_pdf(issue))
    doc = doc_cache[issue]
    page = doc[int(r["页码"]) - 1]
    words = page.get_text("words")
    ok, why = False, ""
    if r.get("布局") == "竖版单市":
        title = " ".join(w[4] for w in sorted(words, key=lambda w: w[1])[:6])
        got = r["城市"]
        ok = (got in title)
        why = "页标题前段=%r，库内 city=%s" % (title[:30], got)
    else:
        # 找表头城市 x 中心
        hdr = {w[4]: (w[0] + w[2]) / 2 for w in words if w[4] in CITY}
        # 找该行（按材料名称）
        nm = (r["材料名称"] or "")[:4]
        hit = next((w for w in words if nm and nm in w[4] and w[1] > 90), None)
        if hit and r["城市"] in hdr:
            yc = (hit[1] + hit[3]) / 2
            band = [w for w in words if abs((w[1] + w[3]) / 2 - yc) < 8]
            xs = sorted(hdr.items(), key=lambda kv: kv[1])
            names = [k for k, _ in xs]
            poss = [v for _, v in xs]
            i = names.index(r["城市"])
            L = (poss[i - 1] + poss[i]) / 2 if i > 0 else poss[i] - 35
            R = (poss[i] + poss[i + 1]) / 2 if i < len(poss) - 1 else poss[i] + 60
            cell = sorted([w for w in band if L <= (w[0] + w[2]) / 2 <= R], key=lambda w: w[0])
            val = "".join(w[4] for w in cell).strip()
            try:
                ok = abs(float(val.replace(",", "")) - float(r["价格"])) < 0.011
            except ValueError:
                ok = False
            why = "cell[%.0f,%.0f]=%r，库内 price=%s" % (L, R, val[:16], r["价格"])
        else:
            why = "未定位到行或表头"
    out.append(dict(期次=issue[:22], 页码=r["页码"], 材料名称=r["材料名称"], 规格=r["规格型号"],
                    城市=r["城市"], 价格=r["价格"], 布局=r.get("布局"), 判定="一致" if ok else "不一致", 依据=why))
p = os.path.join(WS, "out", "信息价", "_gate", "city抽检10行.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
okn = sum(1 for x in out if x["判定"] == "一致")
print("%d/%d 一致" % (okn, len(out)))
for x in out:
    print("  [%s] %s p%s %-14s city=%-4s price=%-8s %s" % (x["判定"], x["布局"], x["页码"], x["材料名称"][:14],
                                                           x["城市"], x["价格"], x["依据"][:70]))
print("->", p)
