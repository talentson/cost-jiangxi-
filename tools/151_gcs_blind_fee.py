# -*- coding: utf-8 -*-
"""gcs 盲解 v1：结构识别
 A) 表-04 费用块：447 字节定长记录、金额在 +179；找最长连续块并取名（最近的 GBK 标签）。
 B) 表-01 行：找定额编号串 → 名称/单位 → 向后扫 [单价, 数量, 总价] 三元组（p*q≈t）。
 C) 校验：Σ行总价 vs 表-04(直接工程费+技术措施费) 合计；表-04 取费恒等（工程费用=一~九+AW）。
"""
import struct, re, sys, json, csv, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
d = open(GCS, 'rb').read()
STRIDE = 447
VALOFF = 179


def gbk_str(off, maxlen=80):
    if off >= len(d):
        return '', off
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return '', off
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return '', off
    return t, off + 1 + ln


def cjk(t):
    return t and any('\u4e00' <= c <= '\u9fff' for c in t)


# ---------- A 费用块 ----------
def find_fee_block():
    best = []
    # 找所有满足「连续 ≥8 条 447 步长、+179 处是合理 double」的起点
    for base in range(7_400_000, len(d) - STRIDE * 9, 8):
        vals = []
        ok = True
        for k in range(12):
            p = base + k * STRIDE + VALOFF
            if p + 8 > len(d):
                ok = False
                break
            v = struct.unpack_from('<d', d, p)[0]
            if not (v == v and -1e9 < v < 1e9):
                ok = False
                break
            vals.append(round(v, 2))
        if ok:
            best.append((base, vals))
    return best


cands = find_fee_block()
print('费用块候选起点数', len(cands))
for base, vals in cands[:3]:
    print('  base=%d 前 12 值 %s' % (base, vals))
if not cands:
    sys.exit(1)
base, vals = cands[0]
# 取名：每条记录起始前的 GBK 标签
print('\n费用块（base=%d）前 16 条:' % base)
fee = []
for k in range(16):
    p = base + k * STRIDE
    # 记录内找最后一个长度前缀 GBK 串（名称）
    name = ''
    for off in range(p, min(p + VALOFF, len(d) - 2)):
        t, _ = gbk_str(off)
        if cjk(t) and 2 <= len(t) <= 30:
            name = t
            break
    v = struct.unpack_from('<d', d, base + k * STRIDE + VALOFF)[0]
    fee.append((k, name, round(v, 2)))
    print('  %2d %-14s %12.2f' % (k, name[:14], v))
json.dump(fee, open(os.path.join(OUT, 'gcs_费用块.json'), 'w', encoding='utf-8'), ensure_ascii=False)
