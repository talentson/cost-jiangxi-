# -*- coding: utf-8 -*-
"""查配比材料/可替换材料在明文层有没有可用线索。"""
import sqlite3, re, collections

c = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
BOOK = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
rows = c.execute("SELECT code, name FROM material WHERE book=?", (BOOK,)).fetchall()
print("房建2017 人材机索引 =", len(rows))
pat_conc = re.compile(r"(C\d{2,3}|砼|混凝土).*(强度|等级)?")
pat_mortar = re.compile(r"(M\d{1,2}(\.\d)?|砂浆)")
pat_ratio = re.compile(r"\d+\s*[:：]\s*\d+")
grp = collections.Counter()
samples = collections.defaultdict(list)
for code, name in rows:
    if pat_ratio.search(name):
        grp["配比式(1:2 等)"] += 1; samples["配比式(1:2 等)"].append((code, name))
    elif pat_mortar.search(name):
        grp["砂浆类"] += 1; samples["砂浆类"].append((code, name))
    elif pat_conc.search(name):
        grp["混凝土类"] += 1; samples["混凝土类"].append((code, name))
print("分类计数:", dict(grp))
print("")
for k, v in samples.items():
    print("【%s】%d 条，样例 6：" % (k, grp[k]))
    for code, name in v[:6]:
        print("   %-12s %s" % (code, name[:44]))
    print("")
c.close()
