# -*- coding: utf-8 -*-
"""把 752 个 .RPT 双层 ZIP 解到最内层 XML，统计结构，并解析一个汇总表样例的单元格布局。"""
import os, zipfile, io, re, xml.etree.ElementTree as ET, collections

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\报表"
OUT = r"D:\dsh\计价软件\out"
DST = os.path.join(OUT, 'rpt_xml')

def inner_payload(b):
    depth = 0
    while b[:2] == b'PK' and depth < 6:
        try:
            z = zipfile.ZipFile(io.BytesIO(b))
            names = z.namelist()
            if not names:
                break
            b = z.read(names[0])
        except Exception:
            break
        depth += 1
    return b, depth

rp = []
for dp, dn, fn in os.walk(ROOT):
    for f in fn:
        if f.lower().endswith('.rpt'):
            rp.append(os.path.join(dp, f))

stat = collections.Counter()
ok = 0
rows_total = 0
for p in rp:
    b = open(p, 'rb').read()
    inner, depth = inner_payload(b)
    if not inner.startswith(b'<?xml'):
        stat['非XML'] += 1
        continue
    rel = os.path.relpath(p, ROOT)
    tgt = os.path.join(DST, 'unknown')
    os.makedirs(DST, exist_ok=True)
    out = os.path.join(DST, rel + '.xml')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(inner)
    stat['已转XML'] += 1
    ok += 1

print('RPT 总数 %d, 转出 XML %d, 其它 %s' % (len(rp), ok, dict(stat)))

# 解析样例：2017前台清单报表方案\招标控制价\表-04
sample = os.path.join(DST, r'GBQ4\2017前台清单报表方案\招标控制价\表-04 单位工程招标控制价汇总表.RPT.xml')
print('样例存在:', os.path.exists(sample))
if os.path.exists(sample):
    tree = ET.parse(sample)
    root = tree.getroot()
    print('root:', root.tag, dict(root.attrib))
    tags = collections.Counter(e.tag for e in root.iter())
    print('元素统计:', dict(tags))
    # 打印结构骨架（前 60 个元素，含属性）
    n = 0
    for e in root.iter():
        if n >= 45:
            break
        attrs = {k: v for k, v in list(e.attrib.items())[:6]}
        txt = (e.text or '').strip()
        print('  ' * 0 + '%-16s %s %s' % (e.tag, attrs, ('TEXT=' + txt[:40]) if txt else ''))
        n += 1
    # 表格行列
    rows = root.findall('.//Row')
    print('Row 数:', len(rows))
    for r in rows[:12]:
        cells = r.findall('.//Cell')
        vals = []
        for c in cells:
            t = ''.join(c.itertext()).strip()
            sp = c.attrib.get('ColSpan') or c.attrib.get('MergeCol')
            vals.append(t[:18])
        print('  row:', vals, ' cells=', len(cells))
