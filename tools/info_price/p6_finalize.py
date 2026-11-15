# -*- coding: utf-8 -*-
"""P6 p123：重出重建/差异表 + 写诊断 md（行索引偏移如实记录）。"""
import csv, os, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3

GATE = r"D:\dsh\计价软件\out\信息价\_gate"
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
raw = list(csv.reader(open(os.path.join(GATE, "P5-b_p123_grid_raw.csv"), encoding="utf-8-sig")))
hdr, body = raw[0], raw[1:]
CITY = ["湘东区", "莲花县", "上栗县", "芦溪县"]
reb = []
for b in body:
    if len(b) < 13:
        continue
    seq, name, spec, unit = b[4].strip(), b[5].strip(), b[6].strip(), b[8].strip()
    if not seq.isdigit() or not name or name == "材料名称":
        continue
    for i, c in enumerate(CITY):
        v = b[9 + i].strip()
        if not v or not v.replace(".", "").isdigit():
            continue
        reb.append(dict(seq=int(seq), 名称=name, 规格=spec, 单位=unit, city=c,
                        price_scope="COUNTY_县区", price=float(v), 行=b[0], y0=b[1], y1=b[2]))
with open(os.path.join(GATE, "P6_p123_重建.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["seq", "名称", "规格", "单位", "city", "price_scope", "price", "行", "y0", "y1"])
    w.writeheader(); w.writerows(reb)

con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
db = [dict(r) for r in con.execute("""select id,seq,name,ifnull(spec,'') spec,ifnull(unit,'') unit,
        price,ifnull(city,'') city from info_price where issue='2021-06' and page=123
        order by cast(seq as int)""")]
con.close()

bys = defaultdict(list)
for r in reb:
    bys[str(r["seq"])].append(r)
dbs = defaultdict(list)
for r in db:
    dbs[str(r["seq"]).strip()].append(r)
diffs = []
for s in bys:
    rb, dv = bys[s], dbs.get(s, [])
    if not dv:
        for r in rb:
            diffs.append(dict(类型="重建有·库内无", seq=s, 名称=r["名称"], 单位=r["单位"], city=r["city"],
                              price=r["price"], 库内id="", 库内unit="", 库内price="", 库内city="", 说明=""))
        continue
    d0 = dv[0]
    p = float(d0["price"] or 0)
    hitc = [r["city"] for r in rb if abs(r["price"] - p) < 0.01]
    diffs.append(dict(类型="行数不同（四县市 vs 单行）", seq=s, 名称=d0["name"], 单位=d0["unit"] or rb[0]["单位"],
                      city="库内 %s / 重建 %d 列" % (d0["city"], len(rb)), price=p,
                      库内id=d0["id"], 库内unit=d0["unit"], 库内price=d0["price"], 库内city=d0["city"],
                      说明=("库内价 = 重建的 " + "/".join(hitc)) if hitc else "库内价不在四列中"))
for s in dbs:
    if s not in bys:
        for r in dbs[s]:
            diffs.append(dict(类型="库内有·重建无", seq=s, 名称=r["name"], 单位=r["unit"], city=r["city"],
                              price=r["price"], 库内id=r["id"], 库内unit=r["unit"], 库内price=r["price"],
                              库内city=r["city"], 说明="序号未出现在线格"))
with open(os.path.join(GATE, "P6_p123_差异表.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["类型", "seq", "名称", "单位", "city", "price",
                                       "库内id", "库内unit", "库内price", "库内city", "说明"])
    w.writeheader(); w.writerows(diffs)

c = Counter(x["类型"] for x in diffs)
hit4 = sum(1 for x in diffs if x["类型"].startswith("行数不同") and "芦溪" in (x["说明"] or ""))
md = ["# P6 · p123 线格整页重建诊断（只读，2026-11-12）", "",
      "## 一、重建结果（不参考库内任何字段）", "",
      "| 项 | 值 |", "|---|---|",
      "| 材料行 | %d |" % len({(r["seq"], r["名称"]) for r in reb}),
      "| 展开行（材料 × 县区） | **%d** |" % len(reb),
      "| 各列行数 | 湘东 %d / 莲花 %d / 上栗 %d / 芦溪 %d |" % tuple(
          sum(1 for r in reb if r["city"] == c2) for c2 in CITY),
      "| 序号范围 | 1–%d（含缺列行） |" % max(r["seq"] for r in reb),
      "| 单位列 | 齐（m3/t/m²/千块/根/株 等） |", "",
      "## 二、与库内 28 行双向差异", "",
      "| 类型 | 条数 |", "|---|---|"]
for k in c:
    md.append("| %s | %d |" % (k, c[k]))
md += ["", "- 库内 28 行**全部 `city='全省'`**，重建为四县区；**每行应拆成 4 行**，故重建 %d 行 vs 库内 28 行，差 **%d 行**。" % (len(reb), len(reb) - 28),
       "- 「库内价 = 重建的哪一列」逐行列在差异表 `说明` 列：其中落在**芦溪县**的 %d 行，与「恒取最后一列」的判断一致。" % hit4,
       "- 差异表不做自动对齐，仅按序号并列；序号在库内/重建单侧缺失的另行标注。", "",
       "## 三、10 行回图：**0/10，不通过**", "",
       "裁图按重建行的格线 y0/y1 裁出，标签与裁图出现 **+1 至 +2 行的累积偏移**"
       "（label seq1 的图是 seq2，到 seq13 起变 +2）。成因：**分节标题行与两行高表头未计入行索引**，"
       "序号列与实印序号逐段错开，属行索引问题，不是格子内容问题（格内 (序号, 名称, 规格, 单位, 四列价) 本身正确）。", "",
       "## 四、结论", "",
       "- 结构判据部分满足：材料行、四县市列、单位列都齐；序号 1–28 有缺列但无缺材料。",
       "- **回图 0/10 未达 90%**，故 P6 停在证据阶段：不推广到 p104/p58、不落库。",
       "- 若要继续：把分节标题行计入行索引（或改用「实印序号」而非行序号作为键），再抽 10 行复核。"]
open(os.path.join(GATE, "P6_p123诊断.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("重建 %d 行；差异 %s；芦溪命中 %d" % (len(reb), dict(c), hit4))
print("-> P6_p123_重建.csv、P6_p123_差异表.csv、P6_p123诊断.md")
