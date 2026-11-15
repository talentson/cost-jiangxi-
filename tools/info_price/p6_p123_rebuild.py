# -*- coding: utf-8 -*-
"""P6：p123 线格整页重建 + 与库内 28 行双向差异 + 10 行回图（只读）。"""
import csv, json, os, re, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import fitz
from PIL import Image, ImageDraw, ImageFont

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
OUT = os.path.join(GATE, "_p6")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
PDF = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息\2021-06-30_江西省材料价格参考信息2021年第6期\江西省材料价格参考信息2021年第6期.pdf"
S = 2155.0 / 842.0
os.makedirs(OUT, exist_ok=True)

raw = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))
hdr, body = raw[0], raw[1:]
# 列序：行,y0,y1,行高, 列0..列9
UNIT_NAMES = {9: "湘东区", 10: "莲花县", 11: "上栗县", 12: "芦溪县"}
reb = []
for b in body:
    if len(b) < 13:
        continue
    seq, name, spec, unit = b[4].strip(), b[5].strip(), b[6].strip(), b[8].strip()
    if not name or name == "材料名称" or not seq.isdigit():
        continue
    for ci, cname in UNIT_NAMES.items():
        v = b[ci].strip()
        if not v:
            continue
        try:
            p = float(v)
        except Exception:
            continue
        reb.append(dict(seq=int(seq), 名称=name, 规格=spec, 单位=unit, 城市=cname,
                        price_scope="COUNTY_县区", price=p, 行=b[0], y0=b[1], y1=b[2]))
with open(os.path.join(GATE, "P6_p123_重建.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["seq", "名称", "规格", "单位", "城市", "price_scope", "price", "行", "y0", "y1"])
    w.writeheader(); w.writerows(reb)
seqs = sorted({r["seq"] for r in reb})
print("重建：%d 行（材料 %d 个，序号 %d–%d）｜每列计数 %s"
      % (len(reb), len({(r["seq"], r["名称"]) for r in reb}), min(seqs), max(seqs),
         dict(Counter(r["城市"] for r in reb))))

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city,ifnull(price_scope,'') scope from info_price
        where issue='2021-06' and page=123 order by cast(seq as int)""")]
con.close()
print("库内 p123：%d 行（city=%s）" % (len(db), dict(Counter(r["city"] for r in db))))

# 双向差异
reb_by_seq = {}
for r in reb:
    reb_by_seq.setdefault(str(r["seq"]), []).append(r)
db_by_seq = {}
for r in db:
    db_by_seq.setdefault(str(r["seq"]).strip(), []).append(r)
diffs = []
only_reb = [s for s in reb_by_seq if s not in db_by_seq]
only_db = [s for s in db_by_seq if s not in reb_by_seq]
for s in only_reb:
    for r in reb_by_seq[s]:
        diffs.append(dict(类型="重建有·库内无", seq=s, 名称=r["名称"], 规格=r["规格"], 单位=r["单位"],
                          城市=r["城市"], price=r["price"], 库内id="", 库内单位="", 库内价="", 库内城市=""))
for s in only_db:
    for r in db_by_seq[s]:
        diffs.append(dict(类型="库内有·重建无", seq=s, 名称=r["name"], 规格=r["spec"], 单位=r["unit"],
                          城市="", price="", 库内id=r["id"], 库内单位=r["unit"], 库内价=r["price"],
                          库内城市=r["city"]))
for s in reb_by_seq:
    if s not in db_by_seq:
        continue
    rb, dbv = reb_by_seq[s], db_by_seq[s]
    if len(rb) != len(dbv):
        diffs.append(dict(类型="行数不同", seq=s, 名称=rb[0]["名称"], 规格=rb[0]["规格"],
                          单位=rb[0]["单位"], 城市="%d vs %d" % (len(rb), len(dbv)),
                          price="", 库内id=dbv[0]["id"], 库内单位=dbv[0]["unit"],
                          库内价=dbv[0]["price"], 库内城市=dbv[0]["city"]))
    for k in ("单位",):
        rv = {x["unit"] for x in rb} if False else set()
with open(os.path.join(GATE, "P6_p123_差异表.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["类型", "seq", "名称", "规格", "单位", "城市", "price",
                                       "库内id", "库内单位", "库内价", "库内城市"])
    w.writeheader(); w.writerows(diffs)
print("差异：重建有库内无 %d seq、库内有重建无 %d seq、差异行合计 %d"
      % (len(only_reb), len(only_db), len(diffs)))
print("预计应得：重建 %d − 库内对应 %d = %d 行（清单里体现为『重建有·库内无』的逐行展开）"
      % (len(reb), len(reb) - sum(1 for d in diffs if d["类型"] == "重建有·库内无"), len(reb) - 28))

# 10 行回图
pick = reb[:: max(1, len(reb) // 10)][:10]
doc = fitz.open(PDF); pg = doc[122]
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
except Exception:
    font = ImageFont.load_default()
sheets = []
for r in pick:
    y0, y1 = float(r["y0"]), float(r["y1"])
    pix = pg.get_pixmap(matrix=fitz.Matrix(S, S))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    band = img.crop((0, max(0, int(y0 * S) - 2), img.width, min(img.height, int(y1 * S) + 2)))
    sheets.append(("seq%s %-10s 单位%-4r %s %s" % (r["seq"], r["名称"][:10], r["单位"], r["城市"], r["price"]), band))
W = 1560
sheet = Image.new("RGB", (W, sum(20 + b.height + 2 for _, b in sheets)), "white")
d = ImageDraw.Draw(sheet); yy = 0
for lab, b in sheets:
    d.text((5, yy + 1), lab, fill="black", font=font); yy += 20
    sheet.paste(b.crop((0, 0, min(W, b.width), b.height)), (0, yy)); yy += b.height + 2
p = os.path.join(OUT, "verify10.png"); sheet.save(p)
print("-> %s（%d 行）" % (p, len(sheets)))
doc.close()
print("-> _gate/P6_p123_重建.csv、P6_p123_差异表.csv")
