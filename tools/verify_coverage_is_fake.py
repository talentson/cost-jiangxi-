# -*- coding: utf-8 -*-
"""验证 conversion_coverage 的覆盖率是不是靠假键算出来的。"""
import sqlite3

JX = sqlite3.connect(r"file:D:\dsh\计价软件\out\engine\jx_v2.sqlite?mode=ro", uri=True)
c = JX.cursor()
BOOK = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
print("== jx_v2.conversion_coverage 该册")
for r in c.execute("SELECT * FROM conversion_coverage WHERE book=?", (BOOK,)):
    print("   ", r)
print("")
print("== quota_conversion 该册")
n = c.execute("SELECT COUNT(*) FROM quota_conversion WHERE book=?", (BOOK,)).fetchone()[0]
sids = [r[0] for r in c.execute("SELECT DISTINCT sid FROM quota_conversion WHERE book=?", (BOOK,))]
recs = [r[0] for r in c.execute("SELECT DISTINCT rec_id FROM quota_conversion WHERE book=?", (BOOK,))]
print("   行=%d  sid 唯一=%d  rec_id 唯一=%d" % (n, len(sids), len(recs)))
print("   sid 前 8:", sids[:8], "范围", min(sids), max(sids))
print("   rec_id 前 8:", recs[:8], "范围", min(recs), max(recs))
for r in c.execute("SELECT sid, rec_id, byte_off, conv_name, target, coef FROM quota_conversion WHERE book=? LIMIT 4", (BOOK,)):
    print("   样本:", r)
print("")
print("== 对照 gld.sqlite.norm_item（同册前 8 个 rec_id / code）")
G = sqlite3.connect(r"file:D:\dsh\计价软件\out\gld.sqlite?mode=ro", uri=True)
g = G.cursor()
for r in g.execute("SELECT rec_id, code, name FROM norm_item WHERE book=? ORDER BY rec_id LIMIT 8", (BOOK,)):
    print("   ", r)
print("")
lo, hi = min(g.execute("SELECT MIN(rec_id) FROM norm_item WHERE book=?", (BOOK,)).fetchone()[0],
             min(recs)), max(g.execute("SELECT MAX(rec_id) FROM norm_item WHERE book=?", (BOOK,)).fetchone()[0],
                             max(recs))
print("   norm_item.rec_id 范围:", g.execute("SELECT MIN(rec_id), MAX(rec_id) FROM norm_item WHERE book=?", (BOOK,)).fetchone())
# 覆盖率复算：distinct sid 中有多少恰好落在 norm rec_id 集合里
norm_ids = set(r[0] for r in g.execute("SELECT rec_id FROM norm_item WHERE book=?", (BOOK,)))
inter = [s for s in sids if s in norm_ids]
print("   quota_conversion 的 sid 落在 norm_item.rec_id 集合里的个数 = %d / %d" % (len(inter), len(sids)))
print("   → 若 with_conv 接近此数，说明覆盖率是按「编号巧合」算的，不是真关联")
JX.close(); G.close()
