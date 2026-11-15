# -*- coding: utf-8 -*-
"""单位推断抽检 30 条：按「价格串找框」定位行带，再从行带里读取单位词，与推断单位比对。

定位方式：
  - 2023–26：PDF 文本层 `page.get_text("words")`，按价格串找词，取其 y 带；
  - 2021：`ocr2021_blocks/upright_YYYYMM.jsonl` 的词框，按价格串找词，取其 y 带。
判读：行带内出现与推断单位一致的词 → 通过；出现单位词但不一致 → 不一致；找不到行带 → 无法定位。
输出：_gate/_unitcheck/result.csv + result.md
"""
import csv, difflib, json, os, re, sys
from collections import defaultdict
sys.path.insert(0, r"D:\dsh\计价软件\tools\info_price")
sys.stdout.reconfigure(encoding="utf-8")
import fitz
from thesaurus import norm_unit

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\_unitcheck"
BLOCKS = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
PDFROOT = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
os.makedirs(OUT, exist_ok=True)

PDF_INDEX = {}
for dp, _, fs in os.walk(PDFROOT):
    for f in fs:
        if f.lower().endswith(".pdf"):
            PDF_INDEX.setdefault(f, os.path.join(dp, f))

UNIT_WORDS = {"t", "kg", "m", "m2", "m3", "l", "个", "套", "块", "千块", "张", "根", "樘",
              "吨", "米", "立方米", "平方米", "千克", "公斤", "株", "芽", "丛", "节", "支",
              "箱", "棵", "束", "盆", "袋", "包", "筒", "盘", "捆", "副", "对", "片", "座",
              "kwh", "度", "千", "百", "台", "组", "只"}
NORM_ALIAS = {"吨": "t", "米": "m", "立方米": "m3", "平方米": "m2", "千克": "kg", "公斤": "kg",
              "千": "千块", "度": "kWh", "只": "个"}


def uni(w):
    w = w.strip().replace(" ", "")
    w = NORM_ALIAS.get(w, w)
    u = norm_unit(w)
    return u


def price_tokens(p):
    if p is None:
        return []
    s = ("%.2f" % float(p)).rstrip("0").rstrip(".")
    out = {s, "%.2f" % float(p), str(int(float(p))) if float(p) == int(float(p)) else s}
    return [x for x in out if x]


import sqlite3
con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
rows = [dict(r) for r in con.execute("""select id,issue,page,name,ifnull(spec,'') spec,price,
        ifnull(unit,'') unit,ifnull(unit_norm,'') un, ifnull(src_pdf,'') src_pdf
        from info_price where unit_src='推断·同名唯一'""")]
by = defaultdict(list)
for r in rows:
    by["2021" if r["issue"].startswith("2021") else "2023-26"].append(r)


def pick(arr, n):
    arr = sorted(arr, key=lambda x: x["id"])
    step = max(1, len(arr) // n)
    return arr[::step][:n]


sample = pick(by["2021"], 20) + pick(by["2023-26"], 10)

block_cache = {}
def words_ocr(issue, page):
    key = (issue, page)
    if key in block_cache:
        return block_cache[key]
    ym = issue.replace("-", "")[:6]
    p = os.path.join(BLOCKS, "upright_%s.jsonl" % ym)
    ws = []
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                if d.get("page") in (page, page + 1, page - 1):
                    ws.append(d)
    block_cache[key] = ws
    return ws


def words_pdf(r):
    path = PDF_INDEX.get(r["src_pdf"])
    if not path:
        return []
    doc = fitz.open(path)
    if not (1 <= r["page"] <= doc.page_count):
        doc.close(); return []
    pg = doc[r["page"] - 1]
    out = []
    for x0, y0, x1, y1, t, *_ in pg.get_text("words"):
        out.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, text=t))
    doc.close()
    return out


recs = []
for i, r in enumerate(sample, 1):
    ws = words_pdf(r) if not r["issue"].startswith("2021") else words_ocr(r["issue"], r["page"])
    toks = price_tokens(r["price"])
    cands = [w for w in ws if w["text"].replace(",", "") in toks]
    verdict, found_unit, band = "无法定位行", "-", 0
    if cands and ws:
        w0 = cands[0]
        yc = (w0["y0"] + w0["y1"]) / 2
        h = max(8.0, (w0["y1"] - w0["y0"]))
        bandw = [w for w in ws if abs((w["y0"] + w["y1"]) / 2 - yc) <= h * 0.9]
        band = len(bandw)
        units = sorted({uni(w["text"]) for w in bandw if w["text"].strip() in UNIT_WORDS})
        if units:
            found_unit = "|".join(units)
            verdict = "一致" if r["un"] in units else "不一致"
        else:
            verdict = "行内无单位词"
    recs.append(dict(序=i, 期次=r["issue"], 页=r["page"], 名称=r["name"], 规格=r["spec"],
                     原单位=r["unit"], 推断单位=r["un"], 价格=r["price"],
                     行带词数=band, 行带单位词=found_unit, 判读=verdict,
                     来源=("PDF文本层" if not r["issue"].startswith("2021") else "OCR词框")))

ok = sum(1 for x in recs if x["判读"] == "一致")
no = sum(1 for x in recs if x["判读"] == "不一致")
na = len(recs) - ok - no
print("抽检 %d 条：一致 %d、不一致 %d、未定 %d → 通过率(按可判) %.1f%%"
      % (len(recs), ok, no, na, 100.0 * ok / max(1, ok + no)))
for x in recs:
    print("  %02d %-8s p%-4s %-18s 推断%-4s 行带词%-3d 单位词%-6s %s"
          % (x["序"], x["期次"][:8], x["页"], x["名称"][:18], x["推断单位"],
             x["行带词数"], x["行带单位词"], x["判读"]))
with open(os.path.join(OUT, "result.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()))
    w.writeheader(); w.writerows(recs)
lines = ["# 单位推断抽检 30 条（按价格串找框）", "",
         "一致 %d｜不一致 %d｜未定 %d｜通过率（按可判）= %.1f%%" % (ok, no, na, 100.0 * ok / max(1, ok + no)),
         "", "| 序 | 期次 | 页 | 名称 | 推断单位 | 行带单位词 | 判读 |", "|---|---|---|---|---|---|---|"]
for x in recs:
    lines.append("| %d | %s | %s | %s | %s | %s | %s |" % (x["序"], x["期次"], x["页"], x["名称"],
                                                          x["推断单位"], x["行带单位词"], x["判读"]))
open(os.path.join(OUT, "result.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("-> _gate/_unitcheck/result.csv/.md")
con.close()
