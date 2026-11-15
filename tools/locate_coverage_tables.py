# -*- coding: utf-8 -*-
"""查 coverage_stat / conv_coverage / std_conv_struct 落在哪个库，归谁。"""
import os, sqlite3

CAND = {
    "gld.sqlite": r"D:\dsh\计价软件\out\gld.sqlite",
    "jiangxi.sqlite": r"D:\dsh\计价软件\out\jiangxi.sqlite",
    "jiangxi_bq.db": r"D:\dsh\计价软件\out\jiangxi_bq.db",
    "jx_v2.sqlite": r"D:\dsh\计价软件\out\engine\jx_v2.sqlite",
}
for name, p in CAND.items():
    if not os.path.exists(p):
        print("%-16s 不存在" % name); continue
    try:
        c = sqlite3.connect("file:%s?mode=ro" % p, uri=True)
        tabs = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        print("== %-16s %d 表, %d B" % (name, len(tabs), os.path.getsize(p)))
        hit = [t for t in tabs if any(k in t for k in ("conv", "coverage", "std_conv"))]
        print("   相关表:", hit)
        for t in hit:
            try:
                n = c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
                cols = [r[1] for r in c.execute("PRAGMA table_info(%s)" % t)]
                print("      %-22s 行=%-7d 列=%s" % (t, n, cols[:10]))
                if "with_conv" in cols:
                    tot = c.execute("SELECT SUM(with_conv) FROM %s" % t).fetchone()[0]
                    print("         with_conv 合计 =", tot)
            except Exception as e:
                print("      %s 读取失败 %s" % (t, e))
        c.close()
    except Exception as e:
        print("%-16s 打不开 %s" % (name, e))
