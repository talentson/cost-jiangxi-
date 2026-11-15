# -*- coding: utf-8 -*-
"""sid 关联假设检验：标准换算索引.Index 的 sid 是否落在「定额库索引.Index 的序号」空间里。

若 换算 sid ⊆ 定额索引序号（同册或全库），则 sid→定额记录→定额编号 可行；
否则封档「无官方关联」。
"""
import os, re, struct, collections, glob

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
books = [b for b in sorted(os.listdir(BASE)) if os.path.isdir(os.path.join(BASE, b, '数据'))]
print('册', len(books))


def read_pairs(path):
    raw = open(path, 'rb').read()
    out = []
    for i in range(0, len(raw) - 7, 8):
        a, b = struct.unpack_from('<II', raw, i)
        out.append((a, b))
    return out


def read_norm_index(path):
    """定额库索引.Index：u32 序号 | u8+编码 | u8+名称 | ...（沿用 07_index_full 文法）"""
    raw = open(path, 'rb').read()
    recs = []
    off = 0
    n = len(raw)
    while off + 5 <= n:
        p = off
        sid = struct.unpack_from('<I', raw, p)[0]; p += 4
        if not (1 <= sid <= 10 ** 7):
            break
        try:
            lc = raw[p]; p += 1
            if not (1 <= lc <= 40):
                break
            code = raw[p:p + lc].decode('gbk', 'replace'); p += lc
            ln = raw[p]; p += 1
            if not (1 <= ln <= 120):
                break
            name = raw[p:p + ln].decode('gbk', 'replace'); p += ln
            # 4 字节未解 + 0x0C + 12 位 base64
            p += 4
            if raw[p] != 0x0C:
                break
            p += 1
            p += 12
            recs.append((sid, code, name))
            off = p
        except Exception:
            break
    return recs, off, n


tot_conv = 0
all_conv_sid = set()
all_norm_sid = set()
detail = []
for b in books:
    d = os.path.join(BASE, b, '数据')
    ci = os.path.join(d, '标准换算索引.Index')
    ni = os.path.join(d, '定额库索引.Index')
    if not (os.path.exists(ci) and os.path.exists(ni)):
        detail.append((b, None, None, None, None, '缺文件'))
        continue
    conv = [a for a, _ in read_pairs(ci)]
    norm, used, size = read_norm_index(ni)
    nsid = set(x[0] for x in norm)
    tot_conv += len(conv)
    all_conv_sid |= set(conv)
    all_norm_sid |= nsid
    ov = len(set(conv) & nsid)
    detail.append((b[:24], len(conv), len(norm), min(conv) if conv else 0, max(conv) if conv else 0, '交集 %d' % ov))
for x in detail:
    print('%-26s 换算%5s 定额%5s sid范围%6s-%6s %s' % (x[0], x[1], x[2], x[3], x[4], x[5]))

print('\n合计换算记录 %d；换算 sid 唯一 %d；定额序号唯一 %d；交集 %d'
      % (tot_conv, len(all_conv_sid), len(all_norm_sid), len(all_conv_sid & all_norm_sid)))
