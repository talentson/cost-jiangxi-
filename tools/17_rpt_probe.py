# -*- coding: utf-8 -*-
"""报表 .RPT 模板：ZIP 容器探测。列出条目、内层文件头、可读文本片段。"""
import os, zipfile, io, collections

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\报表"
OUT = r"D:\dsh\计价软件\out"

def fix_name(info):
    name = info.filename
    try:
        raw = name.encode('cp437')
    except Exception:
        return name
    for enc in ('utf-8', 'gbk'):
        try:
            s = raw.decode(enc)
            return s
        except Exception:
            continue
    return name

all_rpt = []
for dp, dn, fn in os.walk(ROOT):
    for f in fn:
        if f.lower().endswith('.rpt'):
            all_rpt.append(os.path.join(dp, f))

buf = io.StringIO()
buf.write('RPT 模板总数: %d\n' % len(all_rpt))
enc_stat = collections.Counter()
ext_stat = collections.Counter()
detail = []
for p in all_rpt:
    try:
        z = zipfile.ZipFile(p)
    except Exception as e:
        buf.write('\n!! 非 ZIP: %s (%r)\n' % (p, e)); continue
    names = [fix_name(i) for i in z.infolist()]
    for n in names:
        ext_stat[os.path.splitext(n)[1].lower()] += 1
    detail.append((p, names))

buf.write('条目扩展名分布: %s\n' % dict(ext_stat))
buf.write('\n== 前 6 个模板详情 ==\n')
for p, names in detail[:6]:
    buf.write('\n-- %s (%d bytes, %d 条目)\n' % (os.path.relpath(p, ROOT), os.path.getsize(p), len(names)))
    z = zipfile.ZipFile(p)
    for i in z.infolist():
        nm = fix_name(i)
        b = z.read(i.filename)
        head = b[:48]
        kind = '?'
        if head[:5] == b'<?xml': kind = 'XML'
        elif head[:2] == b'PK': kind = 'ZIP'
        elif head[:4] == b'\x00\x00\x00\x01': kind = 'GSP-bin'
        elif b'\x00' not in head[:16]: kind = 'TEXT?'
        buf.write('   %-52s %8d  %-8s %s\n' % (nm[:52], len(b), kind, head.hex(' ')))

# 找 .RPT 内层是否 XML 化（<Report/ 报表模板）
buf.write('\n== 内层为 XML 的条目示例 ==\n')
cnt = 0
for p, names in detail:
    z = zipfile.ZipFile(p)
    for i in z.infolist():
        b = z.read(i.filename)
        if b[:5] == b'<?xml' and cnt < 3:
            buf.write('\n-- %s :: %s\n%s\n' % (os.path.relpath(p, ROOT), fix_name(i), b[:1200].decode('utf-8', 'replace')))
            cnt += 1

txt = buf.getvalue()
open(os.path.join(OUT, 'rpt_probe.txt'), 'w', encoding='utf-8').write(txt)
print(txt[:7000])
