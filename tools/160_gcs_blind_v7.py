# -*- coding: utf-8 -*-
"""gcs 盲解 v7：STR 'ax' 为行记录锚，固定字段偏移直取
   编号+47(len@+46) 名称+109(len@+108) 单位倍率+269 单位串+277(len@+276)
   单价+492 数量+500 总价+508 人工+516 材料+524 机械+532
输出：盲解行 -> out\real_xingfeng\gcs_盲解v7_兴丰.json，并与 xls 真值逐行对账。"""
import struct, json, os, re, sys

SAMPLE = r'D:\dsh\计价软件\samples\兴丰和园5#'
GCS = os.path.join(SAMPLE, '兴丰和园5#基础以上部分建筑.gcs')
OUT = r'D:\dsh\计价软件\out\real_xingfeng'

O_CODE, O_NAME, O_SCALE, O_UNIT = 46, 108, 269, 276
O_PRICE, O_QTY, O_TOTAL = 492, 500, 508
O_RG, O_CL, O_JX = 516, 524, 532


def s_at(d, off):
    if not (0 <= off < len(d)):
        return ''
    ln = d[off]
    if not (0 <= ln <= 120) or off + 1 + ln > len(d):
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


def anchors(d):
    out, i = [], 0
    while True:
        j = d.find(b'\x02ax', i)
        if j < 0:
            break
        out.append(j)
        i = j + 3
    return out


def chapters(d):
    """章节锚：u8 len + GBK '第..章'，且位于行区（>1MB）"""
    cn = '一二三四五六七八九十'
    res = []
    for i in range(len(d) - 60):
        ln = d[i]
        if 6 <= ln <= 40:
            t = s_at(d, i)
            if t.startswith('第') and '章' in t[1:8]:
                res.append((i, t))
    return res


def parse(path):
    d = open(path, 'rb').read()
    ch = [c for c in chapters(d) if c[0] > 1000000]
    rows = []
    for a in anchors(d):
        code = s_at(d, a + O_CODE)
        if not code:
            continue
        name = s_at(d, a + O_NAME)
        unit = s_at(d, a + O_UNIT)
        scale = dbl(d, a + O_SCALE)
        qty = dbl(d, a + O_QTY)
        price = dbl(d, a + O_PRICE)
        total = dbl(d, a + O_TOTAL)
        # 章节归属
        seg = ''
        for off, t in ch:
            if off < a:
                seg = t
            else:
                break
        rows.append(dict(seg=seg, code=code, name=name,
                         unit=(('%g' % scale) if abs(scale - 1) > 1e-9 else '') + unit,
                         qty=round(qty, 6), price=round(price, 6), total=round(total, 2),
                         rg=round(dbl(d, a + O_RG), 2), cl=round(dbl(d, a + O_CL), 2),
                         jx=round(dbl(d, a + O_JX), 2), off=a))
    return d, rows, ch


if __name__ == '__main__':
    d, rows, ch = parse(GCS)
    print('文件 %s  %.2f MB' % (os.path.basename(GCS), len(d) / 1048576))
    print('章节锚 %d 个；ax 行记录 %d 条；Σ总价 %.2f' % (len(ch), len(rows), sum(r['total'] for r in rows)))
    for r in rows[:5]:
        print('  %-10s %-12s %-6s q=%-10s p=%-10s t=%-12s | %s' %
              (r['code'], r['name'][:12], r['unit'], r['qty'], r['price'], r['total'], r['seg']))

    truth = json.load(open(os.path.join(OUT, 'gcs_行布局.json'), encoding='utf-8'))['rows']
    print('\n真值行 %d，Σ真值 %.2f；盲解 Σ %.2f，差 %.2f' %
          (len(truth), sum(t['total_gcs'] for t in truth), sum(r['total'] for r in rows),
           sum(t['total_gcs'] for t in truth) - sum(r['total'] for r in rows)))

    # 按总价+编号匹配
    by_total = {}
    for r in rows:
        by_total.setdefault(round(r['total'], 2), []).append(r)
    hit, miss = 0, []
    for t in truth:
        cand = by_total.get(round(t['total_gcs'], 2), [])
        best = None
        for c in cand:
            if c['code'] == t['code'] or not best:
                best = c
        if best:
            hit += 1
        else:
            miss.append(t)
    print('逐行命中（按总价）%d/%d' % (hit, len(truth)))
    for t in miss:
        print('  未命中: %-10s %-20s total=%.2f off=%d' % (t['code'], t['name'][:20], t['total_gcs'], t['off']))

    # 恒等式：总价 = 数量 × 单价（常规行）
    ok = bad = 0
    for r in rows:
        if r['qty'] and abs(r['qty'] * r['price'] - r['total']) > max(0.02, abs(r['total']) * 1e-4):
            bad += 1
        else:
            ok += 1
    print('恒等式 总价=数量×单价：通过 %d，不通过 %d（换行为预期不通过）' % (ok, bad))
    # 恒等式：总价 = 人工+材料+机械
    ok2 = bad2 = 0
    for r in rows:
        s = r['rg'] + r['cl'] + r['jx']
        if abs(s - r['total']) <= max(0.05, abs(r['total']) * 1e-3):
            ok2 += 1
        else:
            bad2 += 1
    print('恒等式 总价=人工+材料+机械：通过 %d，不通过 %d' % (ok2, bad2))
    for r in rows:
        s = r['rg'] + r['cl'] + r['jx']
        if abs(s - r['total']) > max(0.05, abs(r['total']) * 1e-3):
            print('   例外 %-10s t=%.2f rg=%.2f cl=%.2f jx=%.2f Σ=%.2f' %
                  (r['code'], r['total'], r['rg'], r['cl'], r['jx'], s))
            break

    json.dump(rows, open(os.path.join(OUT, 'gcs_盲解v7_兴丰.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
