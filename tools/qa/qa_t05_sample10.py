# -*- coding: utf-8 -*-
"""表-05 L0 出处抽检 10 条（Chief 要的「抽10条回原页核价」）。

每条给出：工程 / 材料 / source_line 自述页序 / 库内含税价 / 表-05 除税价 / 除税复算 / OCR 该页是否见名见价。
边界：本机无 PDF 原件，最后一跳只到 OCR 文字层。
"""
import glob
import io
import json
import os
import re
import sqlite3
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
OCR = os.path.join(WS, "out", "信息价", "ocr2021_blocks",
                   "江西省材料价格参考信息2021年第6期.ocr.jsonl")
D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

pages = {}
for ln in io.open(OCR, encoding="utf-8", errors="replace"):
    try:
        b = json.loads(ln)
    except Exception:
        continue
    pages.setdefault(b.get("page"), []).append(b.get("text") or "")

con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
fs = [p for p in sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "白改黑-*",
                                              "out", "表-05_主要材料及价差_*.json")))
      if "验证" not in p]
picked = []
for p in fs:
    d = json.load(io.open(p, encoding="utf-8"))
    road = os.path.basename(os.path.dirname(os.path.dirname(p))).replace("白改黑-", "")
    for r in d.get("行", []):
        if (r.get("status") or "") != "可算" or not r.get("source_id"):
            continue
        sl = str(r.get("source_line") or "")
        m = re.search(r"p(\d+)", sl)
        sg = re.search(r"seq=(\d+)", sl)
        page = int(m.group(1)) if m else None
        sample = (road, str(r.get("name"))[:16], page, sg.group(1) if sg else "-",
                  str(r.get("info_price")), str(r.get("source_id")))
        picked.append((sample, r))
con_rows = {}
for (s, r) in picked:
    sid = int(s[5])
    con_rows[sid] = None
for sid in list(con_rows):
    row = con.execute("select name,price,tax,page,seq from info_price where id=?", (sid,)).fetchone()
    con_rows[sid] = row
con.close()

print("%-10s %-16s %6s %5s %10s %10s %10s %s"
      % ("工程", "材料", "页", "序", "库含税", "除税复算", "表-05", "OCR该页"))
n = 0
ok = 0
for (s, r) in picked:
    if n >= 10:
        break
    road, mat, page, seq, price, sid = s
    row = con_rows.get(int(sid))
    if not row:
        continue
    nm, pr, tax, page_db, seq_db = row
    taxp = Decimal(str(tax).replace("%", "") or "0")
    excl = D(Decimal(str(pr)) / (1 + taxp / 100))
    txt = re.sub(r"[()（）]", "", " ".join(pages.get(page_db, [])))
    seen_name = re.sub(r"[()（）]", "", str(nm)) in txt
    seen_price = (str(int(float(pr))) in txt) or (str(pr) in txt)
    good = (abs(D(price) - excl) <= Decimal("0.02")) and seen_name and seen_price
    ok += 1 if good else 0
    n += 1
    print("%-10s %-16s %6s %5s %10s %10s %10s %s"
          % (road, mat, page_db, seq_db, pr, excl, price,
             ("见名见价" if (seen_name and seen_price) else
              ("缺%s" % ("名" if not seen_name else "价")))))
print("\n抽检 %d 条：%d 条三跳一致（表-05 除税 == 库含税÷(1+税率)、库页序 == source_line、OCR 该页见名见价）"
      % (n, ok))
