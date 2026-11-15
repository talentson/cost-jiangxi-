# -*- coding: utf-8 -*-
"""P5 试点回图抽检：从 p5_pilot_202106_v2.csv 的「可回填」行里抽 10 条（跨页），
按 OCR 块坐标定 y 带、200dpi 裁原行，供人工比对带内单位是否与原图一致。"""
import csv, json, os, sys, collections
import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
CSV = r"D:\dsh\计价软件\out\信息价\_gate\p5_pilot_202106_v2.csv"
JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
PDF_DIR = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_p5check"
os.makedirs(OUT, exist_ok=True)

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("总行:", len(rows), "判定分布:", collections.Counter(r["判定"] for r in rows))

cand = [r for r in rows if r["判定"].startswith("可回填") and r["带内单位"].strip()]
print("可回填且有单位:", len(cand))

# 每页最多取 1 条，跨 10 页
bypage = collections.OrderedDict()
for r in cand:
    p = r["页"]
    if p not in bypage:
        bypage[p] = r
sample = list(bypage.values())[:10]
print("抽样页:", [r["页"] for r in sample])

blocks = collections.defaultdict(list)
for line in open(JSONL, encoding="utf-8"):
    b = json.loads(line)
    blocks[b["page"]].append(b)

pdf = [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")][0]
doc = pymupdf.open(os.path.join(PDF_DIR, pdf))

for r in sample:
    pid, page_no, name = r["id"], int(r["页"]), r["名称"]
    key = name[:4]
    hits = [b for b in blocks[page_no] if key in b["text"]]
    if not hits:
        print(f"[{pid}] p{page_no} 名称块未命中：{name}")
        continue
    b = min(hits, key=lambda x: len(x["text"]))
    y0, y1 = int(b["y0"]) - 20, int(b["y1"]) + 20
    page = doc[page_no - 1]
    pm = page.get_pixmap(dpi=200)
    full = os.path.join(OUT, f"{pid}_p{page_no}_full.png")
    pm.save(full)
    from PIL import Image
    im = Image.open(full)
    W, H = im.size
    box = (0, max(0, y0), W, min(H, y1))
    out = os.path.join(OUT, f"{pid}_p{page_no}.png")
    if box[3] - box[1] < 10:
        print(f"[{pid}] p{page_no} 带高异常 {box}，跳过")
        continue
    im.crop(box).save(out)
    os.remove(full)
    print(f"[{pid}] p{page_no} {name} 带内单位={r['带内单位']} 判定={r['判定']} → {os.path.basename(out)}")
doc.close()
