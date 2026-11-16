# -*- coding: utf-8 -*-
"""校验 sjms_quota.sqlite：对象清单、行数、恒等式、禁建影表断言。只读。"""
import json, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
c = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by 1")]
views = [r[0] for r in c.execute("select name from sqlite_master where type='view' order by 1")]
print("库 %.1f MB" % (os.path.getsize(DB) / 1e6))
print("表（%d）：" % len(tabs))
for t in tabs:
    print("   %-20s %d" % (t, c.execute("select count(*) from %s" % t).fetchone()[0]))
print("视图（%d）：" % len(views))
for v in views:
    print("   %-20s %d" % (v, c.execute("select count(*) from %s" % v).fetchone()[0]))

bad = [x for x in ("sjms_norm", "sjms_consumption") if x in tabs]
print("\n禁建影表断言：%s" % ("PASS（不存在 %s）" % bad if not bad else "FAIL：仍存在 %s" % bad))

meta = dict(c.execute("select key,value from quota_meta"))
print("\nmeta 关键项：")
for k in ("series", "source_of_truth", "already_ingested", "diff_norm_vs_quota",
          "match_rate", "identity_base_price", "identity_price_qty", "fee_check_zero_rows"):
    print("  %-22s %s" % (k, str(meta.get(k))[:120]))

print("\n视图抽样（含常量列）：")
for r in c.execute('select "库","编号","名称",series,provenance from v_sjms_norm limit 2'):
    print("  ", r[0], r[1], r[2], "|", r[3], "|", r[4][:40])
c.close()
