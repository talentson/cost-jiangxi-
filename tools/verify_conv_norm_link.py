# -*- coding: utf-8 -*-
"""验 gld.sqlite.conv_norm_link 的关联是否真实：抽 sid=651 看它挂到哪个子目。"""
import sqlite3

c = sqlite3.connect(r"file:D:\dsh\计价软件\out\gld.sqlite?mode=ro", uri=True)
cur = c.cursor()
BOOK = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
print("== conv_norm_link 样本（房建2017）")
for r in cur.execute("""SELECT idx_id, byte_off, sid, norm_rec_id, norm_code, norm_name
                        FROM conv_norm_link WHERE book=? ORDER BY id LIMIT 6""", (BOOK,)):
    print("   ", r)
print("")
print("== 关键判定：sid=651 的那条换算规则，挂到的 norm_code 是什么？")
row = cur.execute("""SELECT norm_code, norm_name FROM conv_norm_link
                     WHERE book=? AND sid=651 LIMIT 1""", (BOOK,)).fetchone()
print("   →", row)
print("   （若为 5-242 设备基础组合钢模板，则该关联是假的）")
print("")
print("== 统计：link 里 norm_code 前缀分布")
import collections
pref = collections.Counter()
n = 0
for (code,) in cur.execute("SELECT norm_code FROM conv_norm_link WHERE book=?", (BOOK,)):
    n += 1
    pref[(code or "")[:1]] += 1
print("   行=%d 前缀 top: %s" % (n, pref.most_common(6)))
print("")
print("== 对比：同册 sid 与 rec_id 的交集规模（前已测 454/625）")
sids = set(r[0] for r in cur.execute("SELECT DISTINCT sid FROM std_conv_struct WHERE book=?", (BOOK,)))
recs = set(r[0] for r in cur.execute("SELECT rec_id FROM norm_item WHERE book=?", (BOOK,)))
print("   sid 唯一=%d, norm rec_id 唯一=%d, 交集=%d" % (len(sids), len(recs), len(sids & recs)))
c.close()
