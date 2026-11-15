# -*- coding: utf-8 -*-
"""gcs 盲解 v8（终版）：行记录标签 = u8(len=2) + 两个小写字母（ax/ay/bx/by/...），
   各标签内部字段偏移一致：
     编号 +47(len@+46) 显示编号 +68(len@+67) 名称 +109(len@+108)
     单位倍率 +269 单位串 +277(len@+276)
     单价 +492 数量 +500 总价 +508 人工 +516 材料 +524 机械 +532
验收：与 xls 真值（gcs_行布局.json 58 行）逐行对账 + Σ = 1,246,638.02 + 表-04 恒等。"""
import struct, json, os, re

OUT = r'D:\dsh\计价软件\out\real_xingfeng'
GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'

O_CODE, O_DISP, O_NAME, O_SCALE, O_UNIT = 46, 67, 108, 269, 276
O_PRICE, O_QTY, O_TOTAL = 492, 500, 508
O_RG, O_CL, O_JX = 516, 524, 532
CODE_RE = re.compile(r'^[A-Z]?\d{1,2}-\d{1,3}')


def s_at(d, off, maxlen=140):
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
    v = struct.unpack_from('<d', d, off)[0] if 0 <= off and off + 8 <= len(d) else 0.0
    return v if v == v else 0.0


def find_tags(d):
    """返回 [(offset, tag)]：len=2 + 两个小写字母"""
    res = []
    for i in range(0, len(d) - 3):
        if d[i] == 2:
            b1, b2 = d[i + 1], d[i + 2]
            if 97 <= b1 <= 122 and 97 <= b2 <= 122:
                res.append((i, chr(b1) + chr(b2)))
    return res


def parse(path):
    d = open(path, 'rb').read()
    rows, bad = [], []
    for off, tag in find_tags(d):
        code = s_at(d, off + O_CODE, 30)
        if not CODE_RE.match(code):
            continue
        name = s_at(d, off + O_NAME, 200)
        total = dbl(d, off + O_TOTAL)
        if abs(total) < 1e-9:
            bad.append((off, tag, code))
            continue
        scale = dbl(d, off + O_SCALE)
        rows.append(dict(tag=tag, code=s_at(d, off + O_DISP, 30) or code,
                         code2=code, name=name,
                         unit=(('%g' % scale) if abs(scale - 1) > 1e-9 else '') + s_at(d, off + O_UNIT, 12),
                         price=round(dbl(d, off + O_PRICE), 6), qty=round(dbl(d, off + O_QTY), 6),
                         total=round(total, 2), rg=round(dbl(d, off + O_RG), 2),
                         cl=round(dbl(d, off + O_CL), 2), jx=round(dbl(d, off + O_JX), 2),
                         off=off))
    return rows, bad


if __name__ == '__main__':
    rows, bad = parse(GCS)
    from collections import Counter
    c = Counter(r['tag'] for r in rows)
    print('标签分布:', dict(c))
    print('可解析行 %d，Σ总价 %.2f；标签命中但无总价 %d 条' % (len(rows), sum(r['total'] for r in rows), len(bad)))

    truth = json.load(open(os.path.join(OUT, 'gcs_行布局.json'), encoding='utf-8'))['rows']
    tsum = sum(t['total_gcs'] for t in truth)
    # 按 总价 匹配（同总价多处时优先编号一致）
    pool = {}
    for r in rows:
        pool.setdefault(round(r['total'], 2), []).append(r)
    hit, miss = [], []
    used = set()
    for t in truth:
        cands = [c for c in pool.get(round(t['total_gcs'], 2), []) if id(c) not in used]
        best = None
        for c in cands:
            if c['code'] == t['code']:
                best = c
                break
        if best is None and cands:
            best = cands[0]
        if best is not None:
            used.add(id(best))
            hit.append((t, best))
        else:
            miss.append(t)
    print('\n逐行对账：命中 %d/%d  Σ命中 %.2f / 真值 %.2f' % (len(hit), len(truth),
          sum(b['total'] for _, b in hit), tsum))
    for t in miss:
        print('  未命中 %-14s %-22s total=%.2f off=%d' % (t['code'], t['name'][:22], t['total_gcs'], t['off']))

    # 编号/名称/单位一致性
    okc = sum(1 for t, b in hit if b['code'] == t['code'])
    okn = sum(1 for t, b in hit if b['name'] and (b['name'][:6] == t['name'][:6] or b['name'][:6] in t['name']))
    oku = sum(1 for t, b in hit if b['unit'] == t['unit'])
    print('\n字段一致：编号 %d/%d、名称前缀 %d/%d、单位 %d/%d' % (okc, len(hit), okn, len(hit), oku, len(hit)))
    for t, b in hit:
        if b['unit'] != t['unit']:
            print('   单位差异 %-12s gcs=%-8s truth=%-8s' % (t['code'], b['unit'], t['unit']))
            break

    # 未被真值取用的多余行
    extra = [r for r in rows if id(r) not in used]
    print('\n多余行 %d 条，Σ %.2f' % (len(extra), sum(r['total'] for r in extra)))
    for r in extra[:12]:
        print('   %-14s %-20s t=%.2f tag=%s' % (r['code'], r['name'][:20], r['total'], r['tag']))

    # 恒等式
    eq1 = sum(1 for r in rows if abs((r['rg'] + r['cl'] + r['jx']) - r['total']) <= max(0.05, abs(r['total']) * 1e-3))
    print('\n恒等式 总价=人工+材料+机械：%d/%d 通过（全部可解析行）' % (eq1, len(rows)))
    json.dump(rows, open(os.path.join(OUT, 'gcs_盲解v8_兴丰.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
