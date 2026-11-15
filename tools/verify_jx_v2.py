# -*- coding: utf-8 -*-
"""只读复核 out\engine\jx_v2.sqlite 的种子数据：vendor、ID、规则、口径包、借价闸。"""
import os, sqlite3

DB = r"D:\dsh\计价软件\out\engine\jx_v2.sqlite"
if not os.path.exists(DB):
    print("不存在:", DB); raise SystemExit
con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
c = con.cursor()
print("大小 = %d B" % os.path.getsize(DB))
tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("表 =", tabs)
print("")
for t in tabs:
    try:
        print("  %-18s %d" % (t, c.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]))
    except Exception as e:
        print("  %-18s ERR %s" % (t, e))

def cols(t):
    return [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)]

print("")
print("== quota_book 列 =", cols("quota_book"))
if "source_vendor" in cols("quota_book"):
    for v, n in c.execute("SELECT source_vendor, COUNT(*) FROM quota_book GROUP BY source_vendor"):
        print("   行数 %-8s %d" % (v, n))
# 找 ID 列并检查坏值
for col in ("NormDBSerialID", "norm_db_serial_id", "LibraryID", "library_id"):
    if col in cols("quota_book"):
        vals = c.execute("SELECT %s FROM quota_book WHERE %s IS NOT NULL AND %s<>''" % (col, col, col)).fetchall()
        bad = [v[0] for v in vals if str(v[0]).strip() == "111"]
        print("   %s 非空 %d 个，其中坏值 111 = %d %s" % (col, len(vals), len(bad), bad))
        print("   前 8 值:", [v[0] for v in vals[:8]])

print("")
print("== boq_standard")
for r in c.execute("SELECT * FROM boq_standard"):
    print("  ", r)

print("")
print("== caliber_profile（检查是否跨 vendor 混装）")
cp_cols = cols("caliber_profile")
print("   列 =", cp_cols)
for r in c.execute("SELECT * FROM caliber_profile"):
    print("  ", r)

print("")
print("== borrow_caliber")
bc = cols("borrow_caliber")
print("   列 =", bc)
for r in c.execute("SELECT * FROM borrow_caliber LIMIT 6"):
    print("  ", r)
try:
    print("   按处置分组:", c.execute("SELECT 1").fetchall() and
          [r for r in c.execute("SELECT * FROM borrow_caliber")][:0])
except Exception:
    pass

print("")
print("== boq_rule")
for r in c.execute("SELECT COUNT(*) FROM boq_rule"):
    print("   总行 =", r[0])
try:
    for r in c.execute("SELECT standard_id, COUNT(*) FROM boq_rule GROUP BY standard_id"):
        print("   ", r)
except Exception as e:
    print("   按 standard_id 分组失败:", e)
con.close()
