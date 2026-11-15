# -*- coding: utf-8 -*-
"""用补 OCR 的 35 页块，与库内 2021-06 硬错误行逐行比对，产出回填候选。

输入：out\信息价\ocr2021_06_repair\*.ocr.jsonl（35 页）
对照：info_price where issue='2021-06' and hard_error 含 H1/H2/H3
输出：out\信息价\_gate\ocr2021_06_repair.csv
      列：page,seq,name,spec,db_unit,db_price,new_unit,new_price,unit_changed,price_changed,conf_unit,conf_price
"""
import csv
import importlib.util
import json
import os
import sqlite3
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
TOOLS = r"D:\dsh\计价软件\tools\info_price"
JSONL = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair\江西省材料价格参考信息2021年第6期.ocr.jsonl"
DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
OUT = r"D:\dsh\计价软件\out\信息价\_gate\ocr2021_06_repair.csv"

spec = importlib.util.spec_from_file_location("pip_ocr", os.path.join(TOOLS, "parse_info_price_ocr.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

per_page = mod.load_blocks(JSONL)
print("OCR 页数", len(per_page), "块数", sum(len(v) for v in per_page.values()))

# 重解析这些页
rows, state = [], {"section": "", "table_page": None}
for pno in sorted(per_page):
    mod.parse_page(per_page[pno], "2021-06", pno, "repair", rows, state)
print("重解析行数", len(rows))

# 建索引：优先 (page, seq)，其次 (page, name, spec) 唯一时才用
idx_seq = {}
idx_ns = defaultdict(list)
for r in rows:
    s = (r.get("序号") or "").strip()
    if s:
        idx_seq.setdefault((r["页码"], s), r)
    idx_ns[(r["页码"], r["材料名称"], r["规格型号"])].append(r)

con = sqlite3.connect(DB, uri=True)
dbrows = list(con.execute("""
select page, seq, name, spec, unit, price, hard_error
from info_price where issue='2021-06' and usable=0
  and (hard_error like '%H1_%' or hard_error like '%H2_%' or hard_error like '%H3_%')
order by page, seq"""))
con.close()

out, hit = [], 0
for page, seq, name, dspec, dunit, dprice, herr in dbrows:
    cand = []
    key = (page, name, dspec or "")
    if len(idx_ns.get(key, [])) == 1:
        cand = idx_ns[key]
    if not cand:
        out.append({"page": page, "seq": seq, "name": name, "spec": dspec,
                    "db_unit": dunit, "db_price": dprice, "new_unit": "", "new_price": "",
                    "unit_changed": "", "price_changed": "", "conf_unit": "", "conf_price": "",
                    "note": "未能唯一定位（序号/名称+规格不唯一或未找到）"})
        continue
    r = cand[0]
    hit += 1
    nu, np_ = r.get("单位", ""), r.get("价格", "")
    uc = "Y" if (nu or "") != (dunit or "") else ""
    pc = "Y" if str(np_) != ("" if dprice is None else str(int(dprice)) if float(dprice).is_integer() else str(dprice)) else ""
    out.append({"page": page, "seq": seq, "name": name, "spec": dspec,
                "db_unit": dunit, "db_price": dprice, "new_unit": nu, "new_price": np_,
                "unit_changed": uc, "price_changed": pc, "conf_unit": "", "conf_price": "",
                "note": ""})

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

u_only = sum(1 for r in out if r["unit_changed"] == "Y")
p_only = sum(1 for r in out if r["price_changed"] == "Y")
both = sum(1 for r in out if r["unit_changed"] == "Y" and r["price_changed"] == "Y")
none = sum(1 for r in out if r["unit_changed"] != "Y" and r["price_changed"] != "Y")
unfound = sum(1 for r in out if r["note"])
print(f"比对 {len(out)} 行｜找到 {hit}｜单位变 {u_only}｜价格变 {p_only}｜两者都变 {both}｜未变 {none}｜未找到 {unfound}")
print("→", OUT)
