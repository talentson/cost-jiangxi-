# -*- coding: utf-8 -*-
import sqlite3, os, csv

DB = r'D:\dsh\计价软件\out\信息价\info_price.sqlite'
c = sqlite3.connect(DB)
print('== tables ==')
for name, sql in c.execute("select name, sql from sqlite_master where type='table'"):
    print(name)
    print(sql)
    print('---')

print('== v3 csv head ==')
p = r'D:\dsh\计价软件\out\信息价\_gate\L3L4_列名城市映射_v3.csv'
with open(p, encoding='utf-8-sig', newline='') as f:
    r = csv.reader(f)
    rows = list(r)
print(len(rows))
for row in rows[:6]:
    print(row)
print('...')
print(rows[-2])
