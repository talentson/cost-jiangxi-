# -*- coding: utf-8 -*-
"""A 轨补充：读 85 个 GBQ 的 ZIP 归档注释（zip comment）= 工程明文元数据，合并进 工程元数据.csv。"""
import os, zipfile, csv, json, re
from collections import Counter

SRC = r"D:\dsh\计价软件\samples\GBQ样本"
ANA = os.path.join(SRC, '_analysis')

def parse_ini(text):
    d = {}; sec = ''
    for line in text.replace('\r\n', '\n').split('\n'):
        line = line.strip()
        if not line or line[0] in ';#':
            continue
        if line.startswith('[') and line.endswith(']'):
            sec = line[1:-1]; continue
        if '=' in line:
            k, v = line.split('=', 1)
            d.setdefault(sec + '/' + k.strip(), v.strip())
    return d

files = sorted(f for f in os.listdir(SRC) if re.search(r'\.gbq[4-7]$', f, re.I))
out = {}
for fn in files:
    z = zipfile.ZipFile(os.path.join(SRC, fn))
    raw = z.comment
    txt = raw.decode('gbk', 'replace')
    out[fn] = parse_ini(txt)

allkeys = Counter()
for d in out.values():
    allkeys.update(d.keys())
print('归档注释字段统计（85 工程）:')
for k, v in allkeys.most_common(40):
    print('  %-32s %d' % (k, v))

print('\n样例全文（第一个 GBQ4）:')
first = files[0]
print(' 文件:', first)
print(zipfile.ZipFile(os.path.join(SRC, first)).comment.decode('gbk', 'replace'))

# 合并到 工程元数据.csv
rows = list(csv.DictReader(open(os.path.join(ANA, '工程元数据.csv'), encoding='utf-8-sig')))
cols = list(rows[0].keys())
for c in ('注释Version', '注释Region', '注释清单规范', '注释定额库', '注释专业',
          '注释建筑面积', '注释ProjectAmount', '注释计税方式', '注释GBQFileType', '注释Description'):
    if c not in cols:
        cols.append(c)
for r in rows:
    d = out.get(r['文件'], {})
    r['注释Version'] = d.get('General/Version', '')
    r['注释Region'] = d.get('General/Region', '')
    r['注释清单规范'] = d.get('General/BQAccordingAs', '')
    r['注释定额库'] = d.get('General/AccordingAs', '')
    r['注释专业'] = d.get('General/Trade', '')
    r['注释建筑面积'] = d.get('General/ConstructionArea', '')
    r['注释ProjectAmount'] = d.get('General/ProjectAmount', '')
    r['注释计税方式'] = d.get('General/TaxMethod', '')
    r['注释GBQFileType'] = d.get('General/GBQFileType', '')
    r['注释Description'] = d.get('General/Description', '')
    if not r.get('Version'):
        r['Version'] = r['注释Version']
    if not r.get('Region'):
        r['Region'] = r['注释Region']
    if not r.get('ProjectAmount'):
        r['ProjectAmount'] = r['注释ProjectAmount']
    if not r.get('Description'):
        r['Description'] = r['注释Description']
with open(os.path.join(ANA, '工程元数据.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader(); w.writerows(rows)

json.dump({'comment_meta': {k: v for k, v in out.items()}},
          open(os.path.join(ANA, '归档注释元数据.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# 版本分布
vers = Counter(r['Version'] for r in rows)
print('\n版本分布:', dict(vers))
print('工程数:', len(rows))
