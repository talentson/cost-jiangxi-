# -*- coding: utf-8 -*-
"""核对广联达 2024 索引的编码分布，验证 470 条房建装饰是否与 01 章对齐。"""
import sqlite3, collections

con = sqlite3.connect(r"D:\dsh\计价软件\out\jiangxi_bq.db")
rows = [r[0] for r in con.execute("SELECT code FROM bq_index WHERE lib='2024'")]
print('广联达2024 总编码', len(rows))
print('前2位分布:', collections.Counter(x[:2] for x in rows).most_common(14))
sub = [x for x in rows if x[:2] == '01']
print('前2位=01 条数:', len(sub))
print('前3位(01x)分布:', collections.Counter(x[:3] for x in sub).most_common(14))
std = [r[0] for r in con.execute("SELECT code FROM std2024_item")]
print('国标抽取编码', len(std), '其中 01 开头', sum(1 for x in std if x[:2] == '01'))
print('国标编码前2位分布:', collections.Counter(x[:2] for x in std).most_common(14))
