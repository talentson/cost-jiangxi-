# -*- coding: utf-8 -*-
import os, sqlite3, binascii
d = r'out\_验收\闭环_19#钢梯'
print('目录内容：')
for f in sorted(os.listdir(d)):
    p = os.path.join(d, f)
    print('  %-24s %s' % (f, os.path.getsize(p) if os.path.isfile(p) else '<dir>'))
db = os.path.join(d, 'project.db')
head = open(db, 'rb').read(100)
print('\n头 100 字节:', head[:60])
print('hex:', binascii.hexlify(head[:40]).decode())
# 关键：page_count 在头 offset 28..31（大端），write/read version 18/19
print('write_ver=%d read_ver=%d page_count=%d' % (head[18], head[19], int.from_bytes(head[28:32], 'big')))
print('\nSCHEMA 里有没有 pragma：')
src = open(r'tools\cli.py', encoding='utf-8').read()
for kw in ('journal_mode', 'PRAGMA', 'pragma'):
    for i, l in enumerate(src.splitlines(), 1):
        if kw.lower() in l.lower(): print('  %4d %s' % (i, l.strip()[:120]))
