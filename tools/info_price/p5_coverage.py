# -*- coding: utf-8 -*-
"""P5 可行性：看 8 期 OCR 块覆盖了哪些页，与「单位空/价格空」行所在页比对。"""
import json, os, sqlite3, sys
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
has = {}
for f in os.listdir(BLK):
    if f.startswith("upright_") and f.endswith(".jsonl"):
        ym = f[8:14]
        pages = defaultdict(int)
        with open(os.path.join(BLK, f), encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                pages[d["page"]] += 1
        has[ym] = set(pages)
con = sqlite3.connect(DB)
need = defaultdict(set)
for iss, page in con.execute("""select issue, page from info_price where issue like '2021%'
        and usable=0 and ifnull(hard_error,'')<>''"""):
    need[iss.replace("-", "")[:6]].add(page)
con.close()
print("期       OCR 覆盖页数   需修页数   已覆盖   缺")
for ym in sorted(need):
    cov = has.get(ym, set())
    nd = need[ym]
    print("  %s   %5d        %5d     %5d  %5d" % (ym, len(cov), len(nd), len(nd & cov), len(nd - cov)))
