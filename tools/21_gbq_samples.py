# -*- coding: utf-8 -*-
"""A 轨：85 个真实 GBQ 工程的容器层 + 明文元数据（Overview.ini / Config.ini / InfoPriceDesc.xml / Comment.json）。

输出到 samples/_analysis/：
  容器清单.csv        每个文件、每个条目的 大小/压缩/类型/头特征
  工程元数据.csv      每个工程一行的 Overview/Config 关键字段
  明文原文/<工程名>/  抽取出来的明文条目（只读引用，便于人工核对）
"""
import os, zipfile, io, csv, json, re

SRC = r"D:\dsh\计价软件\samples\GBQ样本"
ANA = os.path.join(SRC, '_analysis')
OUT_TXT = os.path.join(ANA, '明文原文')
os.makedirs(ANA, exist_ok=True)

def kind(b):
    if b[:4] == b'\x00\x00\x00\x01':
        ident = b[4:20]
        try:
            s = ident.decode('ascii')
            tag = s if all(32 <= ord(c) < 127 for c in s) else ident.hex()
        except Exception:
            tag = ident.hex()
        return 'GSP-0001', tag
    if b[:13] == b'\rGSPModel File':
        return 'GSPModelFile', ''
    if b[:14] == b'7zipfilestream':
        return '7z-stream', ''
    if b[:5] == b'<?xml':
        return 'XML', ''
    if b[:2] == b'PK':
        return 'ZIP', ''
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
    d = {}
    sec = ''
    for line in text.replace('\r\n', '\n').split('\n'):
        line = line.strip()
        if not line or line.startswith(';') or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            sec = line[1:-1]
            continue
        if '=' in line:
            k, v = line.split('=', 1)
            d[(sec + '/' if sec else '') + k.strip()] = v.strip()
    return d

rows = []
meta_rows = []
plain_dump = []

files = sorted(f for f in os.listdir(SRC) if f.lower().endswith(('.gbq4', '.gbq6', '.gbq7', '.gbq5')))
for fn in files:
    p = os.path.join(SRC, fn)
    proj = os.path.splitext(fn)[0]
    rec = {'文件': fn, '大小': os.path.getsize(p)}
    try:
        z = zipfile.ZipFile(p)
    except Exception as e:
        rows.append([fn, '(非ZIP)', '', '', '', 'ERR ' + str(e)])
        continue
    ov, cfg = {}, {}
    info = {'文件': fn, '版本': '', '文件类型': '', '地区': '', '计税方式': '',
            '税率调整': '', '项目金额': '', '描述': '', '清单规范': '', '条目数': len(z.infolist())}
    for i in z.infolist():
        if i.is_dir():
            continue
        b = z.read(i.filename)
        k, tag = kind(b)
        rows.append([fn, i.filename, i.file_size, i.compress_size, k, tag[:32]])
        low = i.filename.lower()
        if low.endswith('overview.ini'):
            ov = parse_ini(b.decode('gbk', 'replace'))
            plain_dump.append((fn, i.filename, b))
        elif low.endswith('.ini') and 'config' in low:
            cfg = parse_ini(b.decode('gbk', 'replace'))
            plain_dump.append((fn, i.filename, b))
        elif low.endswith('infopricedesc.xml') or (k == 'XML' and 'price' in low):
            plain_dump.append((fn, i.filename, b))
        elif low.endswith('.json') or k == 'TEXT':
            plain_dump.append((fn, i.filename, b))
    # 汇总元数据
    g = lambda d, *keys: next((d[x] for x in keys if x in d), '')
    info['版本'] = g(ov, 'General/Version')
    info['文件类型'] = g(ov, 'General/GBQFileType')
    info['地区'] = g(ov, 'General/Region')
    info['计税方式'] = g(ov, 'General/TaxMethod')
    info['税率调整'] = g(ov, 'General/TaxAdjust')
    info['项目金额'] = g(ov, 'General/ProjectAmount')
    info['描述'] = g(ov, 'General/Description')
    info['清单规范'] = g(cfg, '[BidTemplate]/ClassificationID', 'BidTemplate/ClassificationID')
    info['条目数'] = len([i for i in z.infolist() if not i.is_dir()])
    info['BidHash'] = g(cfg, '[BidTemplate]/BidHashValue', 'BidTemplate/BidHashValue')
    info['Region(Config)'] = g(cfg, '[BidTemplate]/Region', 'BidTemplate/Region')
    info['明文字段数'] = len(ov) + len(cfg)
    meta_rows.append(info)

# 落盘
os.makedirs(ANA, exist_ok=True)
with open(os.path.join(ANA, '容器清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['工程文件', '条目', '原始大小', '压缩大小', '类型', '头标识(16字节)'])
    w.writerows(rows)

with open(os.path.join(ANA, '工程元数据.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    cols = ['文件', '版本', '文件类型', '地区', '计税方式', '税率调整', '项目金额', '描述',
            '清单规范', '条目数', 'BidHash', 'Region(Config)', '明文字段数']
    w.writerow(cols)
    for m in meta_rows:
        w.writerow([m.get(c, '') for c in cols])

# 明文原文
for fn, name, b in plain_dump:
    d = os.path.join(OUT_TXT, os.path.splitext(fn)[0], name.replace('/', '_'))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    with open(d, 'wb') as f2:
        f2.write(b)

json.dump({'projects': meta_rows}, open(os.path.join(ANA, '工程元数据.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# 控制台摘要
from collections import Counter
c = Counter(r[4] for r in rows)
print('工程数: %d  条目总数: %d' % (len(files), len(rows)))
print('条目类型分布:', dict(c))
print('明文条目数:', len(plain_dump))
print('\n前 8 个工程元数据:')
for m in meta_rows[:8]:
    print('  ', {k: m[k] for k in ('文件', '版本', '文件类型', '地区', '计税方式', '项目金额', '清单规范', '条目数')})
