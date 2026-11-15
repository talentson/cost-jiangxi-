# -*- coding: utf-8 -*-
"""抽检 30 条「单位推断·同名唯一」：从原 PDF 裁出行带，拼成对照图，供人工核对单位列。

抽样：2021 八期 20 条、2023–26 10 条（按 id 排序等距取），避开已知待回填的 13 行。
2021 用 ocr2021_blocks/upright_YYYYMM.jsonl 的坐标定位行；2023–26 用文本层 search_for 定位。
输出：out\信息价\_gate\_unitcheck\sheet_1..n.png + sample.csv
"""
import csv, json, os, sqlite3, sys
from collections import defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from PIL import Image, ImageDraw, ImageFont

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_unitcheck"
BLOCKS = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
PDFROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
os.makedirs(OUT, exist_ok=True)

PDF_INDEX = {}
for dirpath, _, files in os.walk(PDFROOT):
    for f in files:
        if f.lower().endswith(".pdf"):
            PDF_INDEX.setdefault(f, os.path.join(dirpath, f))
print("PDF 索引 %d 个" % len(PDF_INDEX))

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()
rows = [dict(r) for r in cur.execute("""select id,issue,page,seq,name,ifnull(spec,'') spec,unit,price,
        ifnull(unit_norm,'') un, unit_src, src_pdf
        from info_price where unit_src='推断·同名唯一' and unit_norm<>''""")]
print("推断回填行 %d" % len(rows))
by = defaultdict(list)
for r in rows:
    by["2021" if r["issue"].startswith("2021") else "2023-26"].append(r)


def pick(arr, n):
    arr = sorted(arr, key=lambda x: x["id"])
    if len(arr) <= n:
        return arr
    step = len(arr) / float(n)
    return [arr[int(i * step)] for i in range(n)]


sample = pick(by["2021"], 20) + pick(by["2023-26"], 10)
print("抽样 %d 条（2021 %d / 2023–26 %d）"
      % (len(sample), len(by["2021"]), len(by["2023-26"])))

# 2021 OCR 坐标：按 (期,页) 缓存
cache = {}
def ocr_words(issue, page):
    key = (issue, page)
    if key in cache:
        return cache[key]
    stem = None
    for f in os.listdir(BLOCKS):
        if f.startswith("upright_") and f.endswith(".jsonl"):
            ym = f[8:14]
            if issue.replace("-", "")[:6] == ym:
                stem = os.path.join(BLOCKS, f)
    ws = []
    if stem:
        with open(stem, encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                if d.get("page") == page:
                    ws.append(d)
    cache[key] = ws
    return ws


def band_2021(r):
    ws = ocr_words(r["issue"], r["page"])
    if not ws:
        return None
    key = r["name"].replace(" ", "")[:6]
    hit = [w for w in ws if key and key[:4] in w["text"].replace(" ", "")]
    if not hit:
        return None
    y0 = min(w["y0"] for w in hit) - 6
    y1 = max(w["y1"] for w in hit) + 6
    doc = fitz.open(PDF_INDEX.get(r["src_pdf"], r["src_pdf"]))
    pg = doc[r["page"] - 1]
    zoom = 1500.0 / pg.rect.width
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    y0, y1 = int(y0), int(y1)
    img = img.crop((0, max(0, y0), img.width, min(img.height, y1)))
    doc.close()
    return img


def band_text(r):
    doc = fitz.open(PDF_INDEX.get(r["src_pdf"], r["src_pdf"]))
    pg = doc[r["page"] - 1]
    key = r["name"][:8]
    rects = pg.search_for(key) or pg.search_for(r["name"][:4])
    if not rects:
        doc.close()
        return None
    rect = rects[0]
    zoom = 1500.0 / pg.rect.width
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int((rect.y0 - 4) * zoom)), img.width,
                     min(img.height, int((rect.y1 + 4) * zoom))))
    doc.close()
    return band


try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()

recs, sheets = [], []
for i, r in enumerate(sample, 1):
    img = band_2021(r) if r["issue"].startswith("2021") else band_text(r)
    lab = "%02d p%-4s %-16s | 价%-9s | 推断单位 %-5s | 原单位 %r" % (
        i, r["page"], r["name"][:16], r["price"], r["un"], r["unit"])
    recs.append(dict(序号=i, 期次=r["issue"], 页=r["page"], 名称=r["name"], 规格=r["spec"],
                     原单位=r["unit"], 推断单位=r["un"], 价格=r["price"],
                     裁图=("ok" if img is not None else "定位失败")))
    sheets.append((lab, img))
    print("  %s  %s" % (lab, "" if img is not None else "<<定位失败>>"))

with open(os.path.join(OUT, "sample.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader()
    w.writerows(recs)

# 拼图：每张 10 条
W = 1500
for si in range(0, len(sheets), 10):
    chunk = sheets[si:si + 10]
    hs = [22 + (b.height if b else 40) + 6 for _, b in chunk]
    sheet = Image.new("RGB", (W, sum(hs)), "white")
    d = ImageDraw.Draw(sheet)
    y = 0
    for lab, b in chunk:
        d.text((6, y + 2), lab, fill="black", font=font)
        y += 22
        if b:
            sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, y))
            y += b.height + 6
        else:
            d.text((6, y + 6), "(原图定位失败)", fill="red", font=font)
            y += 46
    p = os.path.join(OUT, "sheet_%d.png" % (si // 10 + 1))
    sheet.save(p)
    print("->", p)
con.close()
