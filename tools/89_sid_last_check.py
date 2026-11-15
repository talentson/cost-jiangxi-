# -*- coding: utf-8 -*-
"""sid 封档前的最后一检：标准换算索引.Index 里是否带「换算→定额子目」的关联键。

检查三件事：
  A) 索引文件里是否出现 定额编号 形态的 ASCII/GBK 串（如 1-1 / A1-1 / 5-242）
  B) 标准换算数据.dat 记录体内是否有 9 位/带横杠编号
  C) 索引与数据的条数关系（1:1? 是否有重复 sid）
"""
import re, os, glob, collections, struct

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
books = sorted(os.listdir(BASE))
probe = []
for b in books:
    d = os.path.join(BASE, b, '数据')
    if os.path.isdir(d):
        f = os.path.join(d, '标准换算索引.Index')
        g = os.path.join(d, '标准换算数据.dat')
        if os.path.exists(f):
            probe.append((b, f, g))
print('册数', len(probe))

CODE_RE = re.compile(rb'(?<![0-9A-Za-z])[0-9]{1,2}-[0-9]{1,3}(?![0-9])')
CODE2_RE = re.compile(rb'[A-Z]{1,2}[0-9]{1,2}-[0-9]{1,3}')
NINE_RE = re.compile(rb'(?<!\d)\d{9}(?!\d)')

tot_idx = tot_dat = 0
for b, f, g in probe[:4]:
    raw = open(f, 'rb').read()
    dat = open(g, 'rb').read() if os.path.exists(g) else b''
    tot_idx += len(raw); tot_dat += len(dat)
    c1 = CODE_RE.findall(raw); c2 = CODE2_RE.findall(raw); n9 = NINE_RE.findall(raw)
    d1 = CODE_RE.findall(dat); d9 = NINE_RE.findall(dat)
    print('%-28s idx%7d dat%7d | idx 编号码%d 字母码%d 9位%d | dat 编号码%d 9位%d'
          % (b[:28], len(raw), len(dat), len(c1), len(c2), len(n9), len(d1), len(d9)))
    print('    idx 前 160 字节:', raw[:160])
    if c1[:6]:
        print('    idx 编号码样例:', c1[:6], '位置', [m.start() for m in CODE_RE.finditer(raw)][:6])
