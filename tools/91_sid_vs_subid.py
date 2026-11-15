# -*- coding: utf-8 -*-
"""P0 关键检验：标准换算索引.Index 的 sid 是否落在同册「子目索引.Index 的内部ID」集合里。

两文件都从内部ID=2 起（实测），怀疑同一 ID 空间。若交集高 → sid→子目 可行（P0 破）。
文法（沿用 07/20 已验证）：
  子目索引.Index：u32 内部ID | u8 l1 | 编号(l1) | u8 l2 | 名称(l2) | 4B | u8 0x0C | 12B base64
  标准换算索引.Index：u32 sid | u32 偏移  （8 字节/条）
"""
import os, struct, collections

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"


def sub_index(path):
    d = open(path, 'rb').read()
    n = len(d); pos = 0; recs = []
    while pos + 5 <= n:
        sid = struct.unpack_from('<I', d, pos)[0]
        p = pos + 4
        l1 = d[p]; code = d[p + 1:p + 1 + l1]
        q = p + 1 + l1
        if q >= n:
            break
        l2 = d[q]; name = d[q + 1:q + 1 + l2]
        r = q + 1 + l2
        if r + 5 > n:
            break
        l3 = d[r + 4]
        if l3 != 12:
            break
        recs.append((sid, code.decode('gbk', 'replace'), name.decode('gbk', 'replace')))
        pos = r + 5 + l3
    return recs, pos, n


def pairs(path):
    d = open(path, 'rb').read()
    return [struct.unpack_from('<II', d, i) for i in range(0, len(d) - 7, 8)]


for b in sorted(os.listdir(BASE)):
    d = os.path.join(BASE, b, '数据')
    if not os.path.isdir(d):
        continue
    si = os.path.join(d, '子目索引.Index')
    ci = os.path.join(d, '标准换算索引.Index')
    c2 = os.path.join(d, '标准换算索引2.Index')
    if not (os.path.exists(si) and os.path.exists(ci)):
        continue
    subs, used, size = sub_index(si)
    sub_ids = set(x[0] for x in subs)
    conv = pairs(ci)
    cids = [a for a, _ in conv]
    ov = len(set(cids) & sub_ids)
    if not cids:
        print('%-24s 子目%5d 换算 0 条（无标准换算）' % (b[:24], len(subs)))
        continue
    line = '%-24s 子目%5d(内部ID %d..%d) 换算%5d(sid %d..%d) 交集%5d 子目覆盖%d' % (
        b[:24], len(subs), min(sub_ids), max(sub_ids),
        len(cids), min(cids), max(cids), ov, len(set(cids)))
    if os.path.exists(c2):
        c2ids = [a for a, _ in pairs(c2)]
        line += ' | 索引2 %d 条 交集%d' % (len(c2ids), len(set(c2ids) & sub_ids))
    print(line)
