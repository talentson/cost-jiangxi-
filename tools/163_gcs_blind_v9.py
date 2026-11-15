# -*- coding: utf-8 -*-
"""gcs 盲解 v9：修正单位偏移(+277)，并在同一文件内解析表-04 费用块（447B 定长，金额@+179），
   用「Σ分部分项 = 直接工程费」「Σ措施 = 技术措施费」做无 xls 的内部验收。"""
import struct, json, os, re, sys
from collections import Counter, defaultdict

OUT = r'D:\dsh\计价软件\out\real_xingfeng'

O_CODE, O_DISP, O_NAME, O_SCALE, O_UNIT = 46, 67, 108, 269, 277
O_PRICE, O_QTY, O_TOTAL = 492, 500, 508
O_RG, O_CL, O_JX = 516, 524, 532
CODE_RE = re.compile(r'^[A-Z]?\d{1,2}-\d{1,3}')
FEE_NAMES = ['直接工程费', '技术措施费', '组织措施费', '其他项目费', '规费', '税金',
             '工程费用', '工程总造价', '人工费', '材料费', '机械费', '综合单价']


def s_at(d, off, maxlen=200):
    if not (0 <= off < len(d)):
        return ''
    ln = d[off]
    if not (0 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


def dbl(d, off):
    if off < 0 or off + 8 > len(d):
        return 0.0
    v = struct.unpack_from('<d', d, off)[0]
    return v if v == v else 0.0


def parse_rows(d):
    rows = []
    for i in range(len(d) - 3):
        if d[i] != 2:
            continue
        b1, b2 = d[i + 1], d[i + 2]
        if not (97 <= b1 <= 122 and 97 <= b2 <= 122):
            continue
        code = s_at(d, i + O_CODE, 30)
        if not CODE_RE.match(code):
            continue
        total = dbl(d, i + O_TOTAL)
        if abs(total) < 1e-9:
            continue
        scale = dbl(d, i + O_SCALE)
        rows.append(dict(tag=chr(b1) + chr(b2),
                         code=s_at(d, i + O_DISP, 30) or code, code2=code,
                         name=s_at(d, i + O_NAME, 220),
                         unit=(('%g' % scale) if abs(scale - 1) > 1e-9 else '') + s_at(d, i + O_UNIT, 12),
                         price=round(dbl(d, i + O_PRICE), 6), qty=round(dbl(d, i + O_QTY), 6),
                         total=round(total, 2), rg=round(dbl(d, i + O_RG), 2),
                         cl=round(dbl(d, i + O_CL), 2), jx=round(dbl(d, i + O_JX), 2), off=i))
    return rows


def parse_fees(d):
    """表-04：447 字节定长记录，标签为 u8-len GBK，金额在标签偏移 +179。
    以 '直接工程费' 首次出现为锚，向前后按 447 步长扩，收齐 label→金额。"""
    fees = {}
    hits = []
    for name in FEE_NAMES:
        nb = name.encode('gbk')
        start = 0
        while True:
            j = d.find(nb, start)
            if j < 0:
                break
            if j > 0 and d[j - 1] == len(nb):          # 长度前缀匹配
                hits.append((j - 1, name))
            start = j + 1
    for off, name in hits:
        v = dbl(d, off + 179)
        if abs(v) > 1e-6 and name not in fees:
            fees[name] = round(v, 2)
        if abs(v) > 1e-6 and name + '@' + str(off) not in fees:
            fees[name + '@'] = fees.get(name + '@', 0)
    return fees


if __name__ == '__main__':
    GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
    d = open(GCS, 'rb').read()
    rows = parse_rows(d)
    by = defaultdict(float)
    cnt = Counter()
    for r in rows:
        by[r['tag']] += r['total']
        cnt[r['tag']] += 1
    print('兴丰5#基础以上建筑：%d 行，Σ %.2f' % (len(rows), sum(r['total'] for r in rows)))
    for t in sorted(by):
        print('   标签 %s: %d 行 Σ %.2f' % (t, cnt[t], by[t]))
    x = sum(v for t, v in by.items() if t[1] == 'x')
    y = sum(v for t, v in by.items() if t[1] == 'y')
    print('   x 类（分部分项）Σ %.2f   y 类（措施）Σ %.2f' % (x, y))

    # 表-04 校准：已知 893231.85@7,640,903 -> 记录起 7,640,724
    print('\n表-04 已知锚 7,640,724 记录（447B）hex 头 200 字节：')
    base = 7640724
    for o in range(base, base + 200, 16):
        ch = d[o:o + 16]
        print('  %8d  %-47s %s' % (o, ' '.join('%02x' % b for b in ch),
                                   ''.join(chr(b) if 32 <= b < 127 else '.' for b in ch)))

    fees = parse_fees(d)
    print('\n表-04 标签→金额（len 前缀匹配 + @+179）：')
    for k, v in fees.items():
        print('   %-12s %.2f' % (k, v))
    json.dump(rows, open(os.path.join(OUT, 'gcs_盲解v9_兴丰.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
