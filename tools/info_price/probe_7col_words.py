# -*- coding: utf-8 -*-
"""探：151 个 7 列页在 OCR 词流里是否有词；若无，查词流覆盖情况。"""
import json, os, sys, csv
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
BLK = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
REPAIR = r"D:\dsh\计价软件\out\信息价\ocr2021_06_repair"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"

rows = list(csv.DictReader(open(os.path.join(GATE, "_l3l4", "balance_pages.csv"), encoding="utf-8-sig")))
need = {}
for r in rows:
    need.setdefault(r["期次"], set()).add(int(r["页"]))

for issue in sorted(need):
    ym = issue.replace("-", "")[:6]
    p = os.path.join(BLK, "upright_%s.jsonl" % ym)
    cnt = Counter()
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            cnt[json.loads(line)["page"]] += 1
    rep = Counter()
    if os.path.isdir(REPAIR):
        for f in os.listdir(REPAIR):
            if f.endswith(".ocr.jsonl") and ym[2:6] in f:
                for line in open(os.path.join(REPAIR, f), encoding="utf-8"):
                    rep[json.loads(line)["page"]] += 1
    pages = sorted(set(cnt) | set(rep))
    hit = sum(1 for pg in need[issue] if cnt.get(pg) or rep.get(pg))
    print("%s 需要 %d 页，词流覆盖 %d 页；词流页范围 %s..%s（%d 页）"
          % (issue, len(need[issue]), hit, pages[0] if pages else '-', pages[-1] if pages else '-', len(pages)))
    print("   需要: %s" % sorted(need[issue])[:20])
    print("   有词: %s" % pages[:20])
