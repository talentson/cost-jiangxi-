# -*- coding: utf-8 -*-
"""补余额：20,818 行『全省』的完整归因（只读）。

口径：
  A = 471 个候选页（线格列数≥8）→ v3 三档
  X = 其余含『全省』行的页（线格<8 列 / 无矢量线格 / 无 OCR 词流 / 表头空）
输出 _gate\L3L4_页序城市推断.csv 的『加总表』部分 → 先单独打印，再落 CSV。
"""
import csv, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"

# 1) 库内 2021 全省行总量 + 逐页
con = sqlite3.connect(DB)
tot = con.execute("select count(*) from info_price where issue like '2021%' and trim(city)='全省'").fetchone()[0]
per = defaultdict(int)
for iss, pg, n in con.execute("""select issue,page,count(*) from info_price
        where issue like '2021%' and trim(city)='全省' group by issue,page"""):
    per[(iss, str(pg))] += n
con.close()
print("库内 2021 全省行合计：%d，涉及页 %d" % (tot, len(per)))

# 2) v3（471 候选页）
v3 = list(csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射_v3.csv"), encoding="utf-8-sig")))
v3key = {(r["期次"], r["页"]): r for r in v3}
print("v3 候选页 %d，v3 全省行合计 %d" % (len(v3), sum(int(r["全省行"]) for r in v3)))

# 3) 全量页表（colmap 首版，含所有含全省行的页 + 原因）
old = list(csv.DictReader(open(os.path.join(GATE, "L3L4_列名城市映射.csv"), encoding="utf-8-sig")))
print("colmap 全量页 %d，全省行合计 %d" % (len(old), sum(int(r["全省行"]) for r in old)))

# 4) 差额页
rest = [r for r in old if (r["期次"], r["页"]) not in v3key]
print("不在候选集的页 %d，全省行 %d" % (len(rest), sum(int(r["全省行"]) for r in rest)))
print("  列数分布:", dict(Counter(r.get("列数") or "(空)" for r in rest)))
print("  原因分布:", dict(Counter(r.get("原因") or "(无)" for r in rest)))
print("  期次分布:", dict(Counter(r["期次"] for r in rest)))

# 5) 与库内逐页核对，找差异
diffs = []
for r in old:
    k = (r["期次"], r["页"])
    if int(r["全省行"]) != per.get(k, 0):
        diffs.append((k, int(r["全省行"]), per.get(k, 0)))
print("页级全省行不吻合：%d 条" % len(diffs))
for d in diffs[:10]:
    print("   ", d)
miss = [k for k in per if k not in {(r["期次"], r["页"]) for r in old}]
print("库内有全省行但页表缺：%d 页 %s" % (len(miss), miss[:10]))
