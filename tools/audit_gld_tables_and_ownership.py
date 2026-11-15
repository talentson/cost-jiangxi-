# -*- coding: utf-8 -*-
"""核查 gld.sqlite 表清单/表登记簿/extract_gld.py 建表范围/文档写权声明。"""
import os, re, sqlite3

OD = r"D:\dsh\计价软件\out"
DB = os.path.join(OD, "gld.sqlite")
c = sqlite3.connect(DB)
cur = c.cursor()

print("== 1) gld.sqlite 实际表清单")
tabs = [r[0] for r in cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("   共 %d 张（含 sqlite_sequence 则按实际）：" % len(tabs))
for t in tabs:
    try:
        n = cur.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    except Exception as e:
        n = "ERR:%s" % e
    print("   %-34s %s" % (t, n))

print("")
print("== 2) extract_gld.py / multistandard_tables.py 里 CREATE TABLE 的语句")
for fn in ("extract_gld.py", "multistandard_tables.py"):
    p = os.path.join(r"D:\dsh\计价软件\tools", fn)
    if not os.path.exists(p):
        print("   !! 不存在:", p); continue
    src = open(p, encoding="utf-8", errors="replace").read()
    names = re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"'\[]?(\w+)", src, re.I)
    print("   %s -> %s" % (fn, sorted(set(names))))

print("")
print("== 3) table_registry 全表")
try:
    cols = [d[1] for d in cur.execute("PRAGMA table_info(table_registry)")]
    print("   列:", cols)
    rows = list(cur.execute("SELECT * FROM table_registry"))
    print("   行数:", len(rows))
    for r in rows:
        print("   ", dict(zip(cols, r)))
except Exception as e:
    print("   table_registry 读取失败:", e)

print("")
print("== 4) 是否存在 conv_coverage / conv_coverage_invalid")
for t in ("conv_coverage", "conv_coverage_invalid", "coverage_stat", "coverage_stat_deprecated"):
    hit = cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()[0]
    print("   %-28s 存在=%d" % (t, hit))
c.close()

print("")
print("== 5) 文档写权声明（前 30 行含「写权」「登记」）")
for fn in sorted(os.listdir(r"D:\dsh\计价软件")):
    if not fn.endswith(".md"):
        continue
    p = os.path.join(r"D:\dsh\计价软件", fn)
    head = open(p, encoding="utf-8", errors="replace").read().split("\n")[:30]
    hits = [l for l in head if ("写权" in l or "登记表" in l or "修改请" in l)]
    if hits:
        print("  [%s]" % fn)
        for h in hits:
            print("    ", h.strip()[:200])
