# -*- coding: utf-8 -*-
"""RPT 递归拆 ZIP 层，直到最内层，判定最内层格式；抽样导出可读内容。"""
import os, zipfile, io, collections

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\报表"
OUT = r"D:\dsh\计价软件\out"

def open_zip_bytes(b):
    return zipfile.ZipFile(io.BytesIO(b))

def kind(b):
    if b[:2] == b'PK': return 'ZIP'
    if b[:5] == b'<?xml': return 'XML'
    if b[:4] == b'\x00\x00\x00\x01': return 'GSP-bin'
    if b[:13] == b'\rGSPModel File': return 'GSPModelFile'
    if b[:5] == b'\xef\xbb\xbf<?xm': return 'XML-utf8bom'
    return 'other'

rp = []
for dp, dn, fn in os.walk(ROOT):
    for f in fn:
        if f.lower().endswith('.rpt'):
            rp.append(os.path.join(dp, f))

depth_stat = collections.Counter()
inner_kind = collections.Counter()
samples = {}
fails = 0
for p in rp:
    b = open(p, 'rb').read()
    depth = 0
    while b[:2] == b'PK' and depth < 6:
        try:
            z = open_zip_bytes(b)
        except Exception:
            fails += 1
            break
        names = z.namelist()
        if not names:
            break
        b = z.read(names[0])
        depth += 1
    depth_stat[depth] += 1
    k = kind(b)
    inner_kind[k] += 1
    if k not in samples:
        samples[k] = (p, b)

buf = io.StringIO()
buf.write('RPT 总数 %d, 拆层失败 %d\n' % (len(rp), fails))
buf.write('ZIP 嵌套层数分布: %s\n' % dict(depth_stat))
buf.write('最内层格式: %s\n' % dict(inner_kind))
for k, (p, b) in samples.items():
    buf.write('\n== 最内层示例 (%s) %s  size=%d\n' % (k, os.path.relpath(p, ROOT), len(b)))
    buf.write('  head 96: %s\n' % b[:96].hex(' '))
    if k.startswith('XML'):
        buf.write(b[:3000].decode('utf-8-sig', 'replace'))
    else:
        try:
            buf.write('  gbk 视图: %r\n' % b[:400].decode('gbk', 'replace'))
        except Exception:
            pass

txt = buf.getvalue()
open(os.path.join(OUT, 'rpt_inner.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:7000])
