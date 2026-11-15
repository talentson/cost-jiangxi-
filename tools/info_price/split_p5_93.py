# -*- coding: utf-8 -*-
"""P5 试点 93 行「可取回单位」的构成拆解：究竟缺单位还是缺价格。
若 hard_error 只含 H1/H2（价格类），单位本就在库，回填单位无意义。"""
import csv, sqlite3, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
CSV = r"D:\dsh\计价软件\out\信息价\_gate\p5_pilot_202106_v2.csv"
con = sqlite3.connect(r"file:D:\dsh\计价软件\out\信息价\info_price.sqlite?mode=ro", uri=True)
c = con.cursor()

rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"))
        if r["判定"].startswith("可回填") and r["带内单位"].strip()]
print("候选（判定可回填且有带内单位）:", len(rows))

def cls(he, unit):
    he = he or ""
    hasH3 = ("H3" in he)
    hasH12 = ("H1" in he or "H2" in he)
    if hasH3 and hasH12:
        return "H3+H12 组合"
    if hasH3:
        return "仅H3（单位类，真可回填）"
    if hasH12:
        return ("仅H12 且单位已非空（回填无意义）" if (unit or "").strip()
                else "仅H12 且单位也空")
    return "无硬错误"

cnt = collections.Counter()
detail = collections.defaultdict(list)
unit_same = 0
for r in rows:
    i = int(r["id"])
    c.execute("select hard_error, unit, price from info_price where id=?", (i,))
    he, unit, price = c.fetchone()
    k = cls(he, unit)
    cnt[k] += 1
    detail[k].append((i, r["页"], r["名称"][:18], r["带内单位"], unit, price, he))
    if (unit or "").strip() and (unit or "").strip().lower() != r["带内单位"].strip().lower():
        unit_same += 1

for k, v in cnt.most_common():
    print(f"  {k:34s} {v}")
print("\n带内单位与库内单位不同的行数:", unit_same)
for k in detail:
    print(f"\n--- {k} 样例（前 5）---")
    for d in detail[k][:5]:
        print("  ", d)
con.close()
