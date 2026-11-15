# -*- coding: utf-8 -*-
"""现状核查：gld.sqlite 表/大小、table_registry、导出目录、extract_gld 保护是否在位。"""
import os, sqlite3, json, glob

ROOT = r"D:\dsh\计价软件"
OD = os.path.join(ROOT, "out")
DB = os.path.join(OD, "gld.sqlite")
EXPORT = os.path.join(OD, "gld_derived_export")

print("== 1) gld.sqlite")
print("   存在:", os.path.exists(DB), " 大小:", os.path.getsize(DB) if os.path.exists(DB) else "-")
c = sqlite3.connect(DB)
cur = c.cursor()
tabs = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("   表数:", len(tabs))
for t in tabs:
    n = cur.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
    print("      %-30s %d" % (t, n))

print("")
print("== 2) table_registry")
try:
    rows = list(cur.execute("SELECT name,status,replaced_by FROM table_registry"))
    print("   行数:", len(rows))
    for r in rows:
        print("      ", r)
except Exception as e:
    print("   读失败/不存在:", e)

print("")
print("== 3) conv_coverage 表存在?", cur.execute(
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='conv_coverage'").fetchone()[0])
c.close()

print("")
print("== 4) out\\gld_derived_export")
if os.path.isdir(EXPORT):
    fs = sorted(glob.glob(os.path.join(EXPORT, "*")))
    print("   存在，文件数:", len(fs))
    for f in fs:
        print("      %-40s %d B" % (os.path.basename(f), os.path.getsize(f)))
    mf = os.path.join(EXPORT, "_manifest.json")
    if os.path.exists(mf):
        m = json.load(open(mf, encoding="utf-8"))
        print("   manifest 表数:", len(m.get("tables", {})),
              " 行数合计:", sum(v["rows"] for v in m["tables"].values()))
else:
    print("   不存在")

print("")
print("== 5) extract_gld.py 保护在位?")
src = open(os.path.join(ROOT, "tools", "extract_gld.py"), encoding="utf-8", errors="replace").read()
for kw in ["重建前导出派生表", "export_derived_tables", "5.9"]:
    print("   %-24s %s" % (kw, "✔" if kw in src else "✘"))
print("   建表语句:", sorted(set(__import__("re").findall(
    r"CREATE TABLE (\w+)", src))))

print("")
print("== 6) 是否有 out\\gld_derived.sqlite")
for p in [os.path.join(OD, "gld_derived.sqlite"), os.path.join(OD, "data", "gld_derived.sqlite")]:
    print("   ", p, os.path.exists(p))
