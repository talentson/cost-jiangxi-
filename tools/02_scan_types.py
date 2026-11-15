# -*- coding: utf-8 -*-
"""扫描江西数据库全部 GSP/TBL/Index/dat：判定明文 XML / 二进制容器 / .dat 流。
输出 out/scan_types.tsv
"""
import os, sys, io, csv

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西"
OUT = r"D:\dsh\计价软件\out"

def kind_of(p):
    with open(p, 'rb') as f:
        head = f.read(256)
    if head.startswith(b'\xef\xbb\xbf'):
        return 'BOM-XML?'
    if head[:5] == b'<?xml':
        return 'XML-utf8'
    if head[:4] == b'\x00\x00\x00\x01':
        ident = head[4:20]
        try:
            s = ident.decode('ascii')
            printable = all(32 <= ord(c) < 127 for c in s)
        except Exception:
            printable = False
        return 'GSP-bin ident=' + (s if printable else ident.hex())
    if head[:2] == b'PK':
        return 'ZIP'
    if head[:2] == b'<G':
        return 'XML-tag'
    if head[:4] == b'\x00\x00\x00\x02':
        return 'GSP-bin2'
    return 'other ' + head[:8].hex()

rows = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    for fn in filenames:
        p = os.path.join(dirpath, fn)
        rel = os.path.relpath(p, ROOT)
        ext = os.path.splitext(fn)[1].lower()
        if ext not in ('.gsp', '.tbl', '.index', '.dat', '.datex', '.rpt', '.ini', '.html', '.xml'):
            continue
        try:
            k = kind_of(p)
        except Exception as e:
            k = 'ERR ' + str(e)
        rows.append((rel, os.path.getsize(p), k))

rows.sort()
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'scan_types.tsv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f, delimiter='\t')
    w.writerow(['relpath', 'size', 'kind'])
    w.writerows(rows)

# 汇总
from collections import Counter
c = Counter()
for rel, size, k in rows:
    tag = k.split(' ident=')[0] if k.startswith('GSP-bin') else k.split(' ')[0]
    c[tag] += 1
print('files:', len(rows))
for k, v in c.most_common():
    print('  %-14s %d' % (k, v))
print('GSP-bin idents:')
for rel, size, k in rows:
    if k.startswith('GSP-bin'):
        print('   %-8d %-70s %s' % (size, rel, k))
