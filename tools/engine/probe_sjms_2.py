# -*- coding: utf-8 -*-
"""探针 2：fee2017.json 结构、消耗量重复键、gld 各 book 唯一编号数。只读。"""
import csv, io, json, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
GLD = r"D:\dsh\计价软件\out\gld.sqlite"

d = json.load(io.open(os.path.join(SRC, "fee2017.json"), encoding="utf-8"))
print("fee2017 keys:", list(d))
t = d["tables"]
print("tables type", type(t).__name__, "len", len(t))
if isinstance(t, dict):
    for k in list(t)[:3]:
        print("  ", k, type(t[k]).__name__, (list(t[k])[:8] if isinstance(t[k], dict) else str(t[k])[:120]))
elif isinstance(t, list):
    print("  first:", json.dumps(t[0], ensure_ascii=False)[:400])
print("texts:", type(d["texts"]).__name__, len(d["texts"]))
if isinstance(d["texts"], list) and d["texts"]:
    print("  text[0]:", json.dumps(d["texts"][0], ensure_ascii=False)[:300])

print("\n== 消耗量 重复键 ==")
key = Counter()
n = 0
with io.open(os.path.join(SRC, "消耗量.csv"), encoding="utf-8-sig", newline="") as f:
    r = csv.DictReader(f)
    for row in r:
        n += 1
        key[(row["库"], row["文件"], row["定额编号"], row["材料编码"])] += 1
dup = sum(v - 1 for v in key.values() if v > 1)
print("  行 %d ｜唯一键 %d ｜重复行 %d" % (n, len(key), dup))

print("\n== gld 唯一编号（按 book）==")
c = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
for b in ("江西省建筑装饰装修工程消耗量定额及统一基价表(2004)",
          "江西省安装工程消耗量定额及单位估价表(2004)",
          "江西省市政工程预算定额及单位估价表(2006)",
          "江西省仿古建筑及园林工程预算定额(2000)"):
    tot = c.execute("select count(*) from norm_item where book=?", (b,)).fetchone()[0]
    dis = c.execute("select count(distinct code) from norm_item where book=?", (b,)).fetchone()[0]
    smp = [r[0] for r in c.execute("select code from norm_item where book=? limit 5", (b,))]
    print("  %-52s 行 %5d 唯一 %5d 样例 %s" % (b, tot, dis, smp))
c.close()
