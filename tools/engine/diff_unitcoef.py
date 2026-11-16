# -*- coding: utf-8 -*-
"""看 5 行「单位系数」差异 + 36 行的库/文件分布。只读。"""
import csv, io, os, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
c.row_factory = sqlite3.Row
new = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute(
    'select "库","文件","记录号","单位系数","基价","编号","名称" from sjms_norm')}
old = {(r["库"], r["文件"], r["记录号"]): dict(r) for r in c.execute(
    'select "库","文件","记录号","单位系数","基价","编号","名称" from quota')}
c.close()
raw = {}
with io.open(os.path.join(SRC, "定额库.csv"), encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        k = (r["库"], r["文件"], int(r["记录号"]) if r["记录号"].isdigit() else r["记录号"])
        raw[k] = r

print("== 单位系数差异 ==")
for k in sorted(set(new) & set(old)):
    a, b = new[k]["单位系数"], old[k]["单位系数"]
    if (a is None) != (b is None) or (a is not None and abs(a - b) > 1e-6):
        cv = raw.get(k, {}).get("单位系数")
        print("  %-8s %-12s rec%-5s 编号=%-10s 新=%r 旧=%r 语料=%r" %
              (k[0], k[1], k[2], (new[k]["编号"] or "")[:10], a, b, cv))

print("\n== 36 行「七项费用为空」的库/文件分布 ==")
cnt = Counter()
for k in sorted(set(new) & set(old)):
    if new[k]["基价"] is None and old[k]["基价"] == 0.0:
        cnt[(k[0], k[1])] += 1
for kk, v in cnt.most_common():
    print("  %-8s %-12s %d 行" % (kk[0], kk[1], v))
print("  合计", sum(cnt.values()))
print("\n  这批行名称样例：", [raw[k]["名称"] for k, _ in list(cnt.items())[:3]])
