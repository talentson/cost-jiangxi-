# -*- coding: utf-8 -*-
"""字节级探测计价书是否含表-09（只读，不改 NAS）。

判定：在 GBK / UTF-8 / UTF-16LE 三种编码下命中「表-09」或「综合单价分析」任一即视为候选。
用法：python nas_t09_probe.py [in.csv] [out.csv] [--limit N]
"""
import csv, os, sys, time
sys.stdout.reconfigure(encoding="utf-8")

IN = r"D:\dsh\计价软件\_tmp\nas_books.csv"
OUT = r"D:\dsh\计价软件\_tmp\nas_t09_probe.csv"
LIMIT = 0
args = [a for a in sys.argv[1:] if not a.startswith("--")]
for i, a in enumerate(sys.argv):
    if a == "--limit" and i + 1 < len(sys.argv):
        LIMIT = int(sys.argv[i + 1])
if args:
    IN = args[0]
if len(args) > 1:
    OUT = args[1]

PATS = []
for txt, enc in (("表-09", "gbk"), ("表-09", "utf-8"), ("表-09", "utf-16le"),
                 ("综合单价分析", "gbk"), ("综合单价分析", "utf-8"), ("综合单价分析", "utf-16le")):
    PATS.append((txt, enc, txt.encode(enc)))

rows = list(csv.DictReader(open(IN, encoding="utf-8-sig")))
if LIMIT:
    rows = rows[:LIMIT]
out = []
t0 = time.time()
for i, r in enumerate(rows, 1):
    hits = []
    try:
        with open(r["path"], "rb") as fh:
            data = fh.read()
    except OSError as e:
        out.append([r["path"], r["ext"], r["size"], "", "READ_ERR:%s" % e.__class__.__name__])
        continue
    for txt, enc, pat in PATS:
        if pat in data:
            hits.append("%s/%s" % (txt, enc))
    out.append([r["path"], r["ext"], r["size"], "是" if hits else "否", ";".join(hits)])
    if i % 50 == 0:
        print("  %d/%d（%.0fs）" % (i, len(rows), time.time() - t0), flush=True)

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["path", "ext", "size", "含表09", "命中编码"])
    w.writerows(out)
n = sum(1 for x in out if x[3] == "是")
print("命中 %d / %d -> %s（%.0fs）" % (n, len(out), OUT, time.time() - t0))
