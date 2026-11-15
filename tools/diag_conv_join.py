# -*- coding: utf-8 -*-
"""诊断：std_conv.rec_id 与 norm_item.rec_id 是否同一 ID 空间；否则用名称关联。"""
import sqlite3, collections

c = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
print("== 各册 rec_id 空间对照")
print("| 分册 | std_conv 行 | conv rec_id 唯一 | norm rec_id 唯一 | 交集 | 交集率 | 名称可配对数 |")
print("|---|---|---|---|---|---|---|")
rows = c.execute("SELECT book, COUNT(*), COUNT(DISTINCT rec_id) FROM std_conv GROUP BY book").fetchall()
tot_int = 0
for book, n, nuniq in rows:
    conv_ids = set(r[0] for r in c.execute("SELECT DISTINCT rec_id FROM std_conv WHERE book=?", (book,)))
    norm_ids = set(r[0] for r in c.execute("SELECT rec_id FROM norm_item WHERE book=?", (book,)))
    inter = conv_ids & norm_ids
    # 名称配对：std_conv.name 与 norm_item.name 归一后相等
    norm_names = collections.Counter(r[0] for r in c.execute("SELECT name FROM norm_item WHERE book=?", (book,)))
    nm = sum(1 for (cn,) in c.execute("SELECT name FROM std_conv WHERE book=?", (book,)) if cn in norm_names)
    print("| %s | %d | %d | %d | %d | %.1f%% | %d |" % (
        book[:22], n, nuniq, len(norm_ids), len(inter),
        100.0 * len(inter) / nuniq if nuniq else 0, nm))
    tot_int += len(inter)
print("")
print("交集合计 =", tot_int)
c.close()
