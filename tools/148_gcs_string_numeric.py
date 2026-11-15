# -*- coding: utf-8 -*-
"""gcs 盲解第 1 步：定位字符串表（定额编号/名称/章节）与数值行偏移，看两表关系。"""
import struct, re, sys, json, csv, os

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
d = open(GCS, 'rb').read()
LAYOUT = r'D:\dsh\计价软件\out\real_xingfeng\gcs_行布局.json'
j = json.load(open(LAYOUT, encoding='utf-8'))
rows = j['rows']
print('数值行 %d；偏移范围 %d..%d' % (len(rows), rows[0]['off'], rows[-1]['off']))


def find_all(needle, limit=10):
    out = []
    i = 0
    while True:
        k = d.find(needle, i)
        if k < 0:
            break
        out.append(k)
        i = k + 1
        if len(out) >= limit:
            break
    return out


# 1) 定额编号字符串
print('\n== 定额编号字符串 ==')
for code in [r['code'] for r in rows[:6]] + ['A11-9×j1.4换', 'A12-21×j1.04换']:
    b = code.encode('gbk')
    offs = find_all(b, 6)
    print('  %-14s 出现 %d 次 %s' % (code, len(offs), offs[:4]))

# 2) 章节名
print('\n== 章节名 ==')
for kw in ['第三章、砌筑工程', '第十二章、垂直运输工程', '实体工程项目', '合    计']:
    b = kw.encode('gbk')
    offs = find_all(b, 6)
    print('  %-12s 出现 %d 次 %s' % (kw, len(offs), offs[:4]))

# 3) 全部定额编号串的位置（按 GBK 正则：字母+数字-数字）
print('\n== 全文件 定额编号样式串（前 20 条，带偏移）==')
pat = re.compile(rb'[A-Z]{1,2}\d{1,2}-\d{1,3}(?:[^\x00-\x20]{0,6})?')
found = []
for m in pat.finditer(d):
    try:
        t = m.group(0).decode('gbk')
    except Exception:
        continue
    if re.match(r'^[A-Z]{1,2}\d{1,2}-\d{1,3}', t):
        found.append((m.start(), t))
print('  共', len(found))
for off, t in found[:20]:
    print('   %8d %r' % (off, t))
json.dump(found[:5000], open(r'D:\dsh\计价软件\out\real_xingfeng\gcs_编号串.json', 'w', encoding='utf-8'), ensure_ascii=False)

# 4) 数值行附近是否有 u16/u32 小整数（可能是字符串索引）
print('\n== 数值行 总价-32..+8 区间的小整数 ==')
for r in rows[:5]:
    off = r['off']
    vals = []
    for k in range(-32, 9):
        p = off + k
        if 0 <= p < len(d) - 4:
            v = struct.unpack_from('<I', d, p)[0]
            if 1 <= v <= 100000:
                vals.append((k, v))
    print('  @%d %s 小整数: %s' % (off, r['code'], vals[:10]))
