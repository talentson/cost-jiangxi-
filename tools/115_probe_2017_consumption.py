# -*- coding: utf-8 -*-
"""2017 序列消耗量/基价可得性探测（每序列抽一册）。

查 4 个文件：人材机数据.dat、子目数据.dat、子目数据.datEx、标准换算数据.dat
判据：
  - 熵 / magic / GBK 可打印串数（判断是否加密或编码）
  - 是否出现材料编码/定额编号明文
  - 是否出现 4 字节小整数（内部ID）与可解释 double（数量/单价）
  - .datEx 是否为 ZIP/ZipCrypto（general purpose flag bit0）
"""
import os, re, math, struct, collections, zipfile, sys

LIB = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
TARGETS = [
    ('2001', r'江西2001序列定额', r'全国统一房屋修缮工程预算定额江西省单位估价表(2000)'),
    ('2004', r'江西2004序列定额', r'江西省建筑装饰装修工程消耗量定额及统一基价表(2004)'),
    ('2017', r'江西2017序列定额', r'江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)'),
    ('人防2013', r'江西人防2013序列定额', r'江西省人民防空工程预算定额(2013)'),
]
FILES = ['人材机数据.dat', '子目数据.dat', '子目数据.datEx', '标准换算数据.dat']


def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def gbk_runs(b):
    """统计可打印 GBK 串（长度≥4）数量与样例。"""
    runs = []
    cur = []
    i = 0
    while i < len(b) - 1:
        lo, hi = b[i], b[i + 1]
        ok = (0x81 <= lo <= 0xFE and 0x40 <= hi <= 0xFE) or (0x20 <= lo <= 0x7E)
        if ok:
            cur.append(b[i:i + 2] if 0x81 <= lo <= 0xFE else b[i:i + 1])
            i += 2 if 0x81 <= lo <= 0xFE else 1
        else:
            if len(cur) >= 4:
                runs.append(len(cur))
            cur = []
            i += 1
    try:
        txt = b.decode('gbk', 'ignore')
    except Exception:
        txt = ''
    hits = {k: txt.count(k) for k in ('定额', '人工', '材料', '机械', '基价', '工日', '数量')}
    return len(runs), hits


def int4_stats(b):
    """4 字节小整数（1..100000）出现次数（判断是否存内部ID）。"""
    c = 0
    for i in range(0, len(b) - 3, 4):
        v = struct.unpack_from('<I', b, i)[0]
        if 1 <= v <= 100000:
            c += 1
    return c


def double_stats(b):
    """对齐 double 落在 (1e-6, 1e6) 的个数（判断是否存数量/单价）。"""
    c = 0
    for i in range(0, len(b) - 7, 8):
        v = struct.unpack_from('<d', b, i)[0]
        if 1e-6 < abs(v) < 1e6 and v == v:
            c += 1
    return c


def zip_info(p):
    """返回 (是否ZIP, 条目数, 是否加密, 前几个条目名)。"""
    try:
        z = zipfile.ZipFile(p)
        infos = z.infolist()
        enc = any(i.flag_bits & 0x1 for i in infos)
        names = [i.filename for i in infos[:4]]
        z.close()
        return True, len(infos), enc, names
    except Exception as e:
        return False, 0, None, str(e)[:40]


for series, sdir, book in TARGETS:
    d = os.path.join(LIB, sdir, '定额库', book, '数据')
    print('\n================ %s | %s' % (series, book[:26]))
    if not os.path.isdir(d):
        print('  目录不存在:', d)
        continue
    for f in FILES:
        p = os.path.join(d, f)
        if not os.path.exists(p):
            print('  %-18s 不存在' % f)
            continue
        raw = open(p, 'rb').read()
        h = entropy(raw[:200000])
        runs, hits = gbk_runs(raw[:200000])
        print('  %-18s %9d 熵%.2f 头%r' % (f, len(raw), h, raw[:8].hex(' ')))
        print('       GBK串(前200KB)%5d 命中%s' % (runs, {k: v for k, v in hits.items() if v}))
        if f.endswith('.dat'):
            print('       4字节小整数 %6d/%d；对齐 double(1e-6~1e6) %6d/%d'
                  % (int4_stats(raw[:200000]), len(raw[:200000]) // 4,
                     double_stats(raw[:200000]), len(raw[:200000]) // 8))
        if f.endswith('.datEx'):
            isz, n, enc, names = zip_info(p)
            print('       ZIP=%s 条目=%s 加密=%s 名前4=%s' % (isz, n, enc, names))
