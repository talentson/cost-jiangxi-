# -*- coding: utf-8 -*-
"""A 轨定稿：85 个真实 GBQ 工程的容器层 + 全部明文字段。
GBQ4 : Overview.ini 只有 PrivateData；元数据靠 Config/GBQ/Config.ini [JobTemplate] + InfoPriceDesc.xml
GBQ6/7: Overview.ini [General] 有完整元数据；Config.ini [n] 段 = 单位工程索引
输出 samples/_analysis/容器清单.csv、工程元数据.csv、工程元数据.json、明文原文/
"""
import os, zipfile, io, csv, json, re
from collections import Counter

SRC = r"D:\dsh\计价软件\samples\GBQ样本"
ANA = os.path.join(SRC, '_analysis')
DUMPS = os.path.join(ANA, '明文原文')
os.makedirs(DUMPS, exist_ok=True)

def kind(b):
    if b[:4] == b'\x00\x00\x00\x01':
        ident = b[4:20]
        try:
            s = ident.decode('ascii')
            tag = s if all(32 <= ord(c) < 127 for c in s) else ident.hex()
        except Exception:
            tag = ident.hex()
        return 'GSP-00000001', tag
    if b[:14] == b'\rGSPModel File':
        ver = int.from_bytes(b[14:18], 'little')
        return 'GSPModelFile', 'ver=%d' % ver
    if b[:14] == b'7zipfilestream':
        return '7zip-stream', ''
    if b[:5] == b'<?xml':
        return 'XML', ''
    if b[:2] == b'PK':
        return 'ZIP', ''
    if b[:1] == b'[':
        return 'INI', ''
    if b[:1] in (b'{', b'['):
        return 'JSON', ''
    try:
        s = b[:200].decode('gbk')
        if s and all(ord(c) >= 32 or c in '\r\n\t' for c in s):
            return 'TEXT', ''
    except Exception:
        pass
    return 'bin', b[:8].hex()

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

rows, meta_rows, dumps = [], [], []
files = sorted(f for f in os.listdir(SRC) if re.search(r'\.gbq[4-7]$', f, re.I))
for fn in files:
    p = os.path.join(SRC, fn)
    ext = os.path.splitext(fn)[1].upper().lstrip('.')
    z = zipfile.ZipFile(p)
    ov, cfgs, price_files, prices_err = {}, {}, [], 0
    ent = 0
    for i in z.infolist():
        if i.is_dir():
            continue
        ent += 1
        b = z.read(i.filename)
        k, tag = kind(b)
        rows.append([fn, ext, i.filename, i.file_size, i.compress_size, k, tag])
        low = i.filename.lower()
        if low.endswith('overview.ini'):
            ov = parse_ini(b.decode('gbk', 'replace'))
        elif low.endswith('.ini') and 'config' in low:
            cfgs.update(parse_ini(b.decode('gbk', 'replace')))
        if low.endswith('infopricedesc.xml'):
            prices_err += 0
            s = b.decode('utf-8', 'replace')
            for m in re.finditer(r'FileName=([^\r\n<]+)', s):
                price_files.append(m.group(1).strip())
        if k in ('XML', 'INI') or low.endswith(('.json', '.ini', '.xml')):
            dumps.append((fn, i.filename, b))

    g = lambda d, *ks: next((d[x] for x in ks if x in d), '')
    secs = sorted(set(k.split('/')[0] for k in cfgs))
    unit_secs = [s for s in secs if s.isdigit()]
    meta = {
        '文件': fn, '格式': ext, '条目数': ent,
        'Version': g(ov, 'General/Version'),
        'SP': g(ov, 'General/SP'),
        'Region': g(ov, 'General/Region') or g(cfgs, 'JobTemplate/Region', 'BidTemplate/Region'),
        'GBQFileType': g(ov, 'General/GBQFileType'),
        'ProjectAmount': g(ov, 'General/ProjectAmount'),
        'Description': g(ov, 'General/Description'),
        'TaxMethod': g(ov, 'General/TaxMethod'),
        'TaxAdjust': g(ov, 'General/TaxAdjust'),
        'TaxAdjustID': g(ov, 'General/TaxAdjustID'),
        'normPkgType': g(ov, 'General/normPkgType'),
        'periodNum': g(ov, 'General/periodNum'),
        'ClassificationID': g(cfgs, 'JobTemplate/ClassificationID', 'BidTemplate/ClassificationID')
                            or next((cfgs[k] for k in cfgs if k.endswith('/ClassificationID')), ''),
        'TemplateHash': g(cfgs, 'JobTemplate/HashValue', 'BidTemplate/BidHashValue'),
        'FuncDataHash': next((cfgs[k] for k in cfgs if k.endswith('/FuncDataHash')), ''),
        '单位工程段数': len(unit_secs),
        '信息价文件': ';'.join(price_files)[:300],
        '明文字段数': len(ov) + len(cfgs),
    }
    meta_rows.append(meta)

print('工程数 %d  条目总数 %d  明文条目 %d' % (len(files), len(rows), len(dumps)))
print('格式分布:', dict(Counter(m['格式'] for m in meta_rows)))
print('容器类型分布:', dict(Counter(r[5] for r in rows)))
print('GBQ4 有元数据(ProjectAmount 非空) 的工程数:', sum(1 for m in meta_rows if m['ProjectAmount']))
print('有 Region 的:', sum(1 for m in meta_rows if m['Region']))
print('有 ClassificationID 的:', sum(1 for m in meta_rows if m['ClassificationID']))

with open(os.path.join(ANA, '容器清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['工程文件', '格式', '条目', '原始大小', '压缩大小', '容器类型', '头标识'])
    w.writerows(rows)
cols = ['文件', '格式', '条目数', 'Version', 'SP', 'Region', 'GBQFileType', 'ProjectAmount',
        'Description', 'TaxMethod', 'TaxAdjust', 'TaxAdjustID', 'normPkgType', 'periodNum',
        'ClassificationID', 'TemplateHash', 'FuncDataHash', '单位工程段数', '信息价文件', '明文字段数']
with open(os.path.join(ANA, '工程元数据.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(cols)
    for m in meta_rows:
        w.writerow([m.get(c, '') for c in cols])
json.dump(meta_rows, open(os.path.join(ANA, '工程元数据.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

for fn, name, b in dumps:
    d = os.path.join(DUMPS, os.path.splitext(fn)[0])
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name.replace('/', '_')), 'wb') as f:
        f.write(b)
print('\n已写:', os.path.join(ANA, '工程元数据.csv'), os.path.join(ANA, '容器清单.csv'))
print('\n样例（GBQ6 与 GBQ4 各一）:')
shown = 0
for m in meta_rows:
    if m['格式'] in ('GBQ6', 'GBQ4') and shown < 2:
        print(' ', {k: m[k] for k in ('文件', '格式', 'Version', 'Region', 'ProjectAmount', 'Description', 'ClassificationID', '单位工程段数')})
        shown += 1
