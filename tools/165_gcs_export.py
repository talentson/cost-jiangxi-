# -*- coding: utf-8 -*-
r"""gcs 盲解 v10（交付版）：
   行记录：u8(len=2)+两小写字母标签(ax/ay/bx/by)，字段偏移固定
     编号+47 显示编号+68 名称+109 单位倍率+269 单位串+278(len@+277)
     单价+492 数量+500 总价+508 人工+516 材料+524 机械+532
   费用块：447B 定长，标签裸 GBK@+0，金额 double@+179；〖X部分〗为块头（块头 = 直接工程费记录 -447）
   验收（无 xls）：块内 Σ分部分项 = 直接工程费、Σ措施 = 技术措施费
用法：python 165_gcs_export.py  [--dir DIR] ...  默认跑 samples\40# 与 samples\兴丰和园5#
输出：out\gcs_export\<文件>.csv 与 out\gcs_export\_汇总.json
"""
import struct, json, os, re, sys, csv, io
from collections import Counter, defaultdict

ROOT = r'D:\dsh\计价软件'
OUTDIR = os.path.join(ROOT, 'out', 'gcs_export')
DIRS = [os.path.join(ROOT, 'samples', '40#'), os.path.join(ROOT, 'samples', '兴丰和园5#')]

O_CODE, O_DISP, O_NAME, O_SCALE, O_UNIT = 46, 67, 108, 269, 277
O_PRICE, O_QTY, O_TOTAL = 492, 500, 508
O_RG, O_CL, O_JX = 516, 524, 532
CODE_RE = re.compile(r'^[A-Z]?\d{1,2}-\d{1,3}')


def s_at(d, off, maxlen=220):
    if off < 0 or off >= len(d):
        return ''
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


def raw_lbl(d, off, n=64):
    b = d[off:off + n]
    z = b.find(b'\x00')
    if z > 0:
        b = b[:z]
    try:
        t = b.decode('gbk')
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
    n = len(d)
    for i in range(n - 3):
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


FEE_KEYS = ['直接工程费', '技术措施费', '价', '企业管理费', '利', '规', '税', '工程费用',
            '让利', '造价合计', '人工价差']


def parse_fees(d):
    """返回 [(header, 记录起始, {label:value})]：以『直接工程费』记录为锚，块头在 -447 附近。
    校验：±447 邻居也必须是可解码的费用记录（排除正文/公式里的同名字串），并按 447 去重。"""
    blocks, used = [], []
    j = 0
    while True:
        j = d.find('直接工程费'.encode('gbk'), j)
        if j < 0:
            break
        v = dbl(d, j + 179)
        ok = (1 < abs(v) < 1e9
              and raw_lbl(d, j).startswith('直接工程费')
              and raw_lbl(d, j + 447) != ''
              and raw_lbl(d, j - 447) != '')
        if not ok:
            j += 2
            continue
        if any(abs(j - u) < 447 for u in used):
            j += 2
            continue
        used.append(j)
        head = ''
        for back in (447, 894, 1341):
            if j - back < 0:
                break
            L = raw_lbl(d, j - back)
            if L.startswith('〖'):
                head = L.strip('〖〗')
                break
        rec = {}
        for k in range(0, 30):
            o = j + k * 447
            L = raw_lbl(d, o)
            if not L:
                continue
            if L.startswith('〖'):
                break
            val = round(dbl(d, o + 179), 2)
            key = re.sub(r'[\s　]+', '', L)
            key = re.sub(r'(其中：|工程部分|清单计价合计|等四项|等六项)+', '', key)
            for canon in ('直接工程费', '技术措施费', '人工价差', '企业管理费', '利润',
                          '社保等四项', '规费', '税金', '工程费用', '让利', '造价合计', '价差'):
                kv = re.sub(r'[\s　]+', '', canon)
                if key.startswith(kv[:4]) or key.startswith(kv):
                    key = canon
                    break
            if key and key not in rec:
                rec[key] = val
        blocks.append((head or '块%d' % (len(blocks) + 1), j, rec))
        j += 2
    return blocks


def run(path):
    d = open(path, 'rb').read()
    rows = parse_rows(d)
    by = defaultdict(float)
    cnt = Counter()
    for r in rows:
        by[r['tag']] += r['total']
        cnt[r['tag']] += 1
    blocks = parse_fees(d)
    # 内部验收：把「每个费用块 直接工程费/技术措施费」与「每个字母系(ax/ay、bx/by)的 Σ」做多重集匹配
    pool = []
    for L in ('a', 'b', 'c', 'd'):
        sx = sum(v for t, v in by.items() if t[0] == L and t[1] == 'x')
        sy = sum(v for t, v in by.items() if t[0] == L and t[1] == 'y')
        if by.get(L + 'x') or by.get(L + 'y'):
            pool.append([L + 'x', round(sx, 2), False])
            pool.append([L + 'y', round(sy, 2), False])
    checks, matched = [], 0
    cand = []
    for head, off, rec in blocks:
        d_, m_ = rec.get('直接工程费'), rec.get('技术措施费')
        for kind, v in (('直接工程费', d_), ('技术措施费', m_)):
            if v is None:
                continue
            hit = None
            for item in pool:
                if not item[2] and abs(item[1] - v) <= 0.02:
                    hit = item
                    break
            ok = hit is not None
            if ok:
                hit[2] = True
                matched += 1
            checks.append(dict(block=head, kind=kind, fee=round(v, 2),
                               rows_sum=hit[1] if hit else None,
                               rows_tag=hit[0] if hit else None, ok=ok))
        if d_ is not None or m_ is not None:
            cand.append(dict(block=head, total=round((d_ or 0.0) + (m_ or 0.0), 2)))
    rowsum = round(sum(r['total'] for r in rows), 2)
    best = min(cand, key=lambda c: abs(c['total'] - rowsum)) if cand else None
    # 项目级汇总块校验：其 直接工程费 = Σ全部 x 类行、技术措施费 = Σ全部 y 类行
    allx = round(sum(v for t, v in by.items() if t[1] == 'x'), 2)
    ally = round(sum(v for t, v in by.items() if t[1] == 'y'), 2)
    if best:
        rec = [r for h, o, r in blocks if h == best['block']]
        if rec:
            dd = rec[0].get('直接工程费')
            mm = rec[0].get('技术措施费')
            checks.append(dict(block=best['block'], kind='项目级Σ(直接=全x类)',
                               fee=round(dd or 0.0, 2), rows_sum=allx, rows_tag='Σx',
                               ok=dd is not None and abs(dd - allx) <= 0.02))
            checks.append(dict(block=best['block'], kind='项目级Σ(措施=全y类)',
                               fee=round(mm or 0.0, 2), rows_sum=ally, rows_tag='Σy',
                               ok=mm is not None and abs(mm - ally) <= 0.02))
    return dict(file=os.path.basename(path), path=path, size=len(d),
                rows=len(rows), total=rowsum,
                fee_candidates=cand,
                fee_match=(best['block'] if best else None),
                fee_total=(best['total'] if best else 0.0),
                total_diff=round(rowsum - (best['total'] if best else 0.0), 2),
                tags=dict(cnt), by_tag={k: round(v, 2) for k, v in by.items()},
                blocks=[dict(header=h, off=o, fees=r) for h, o, r in blocks],
                checks=checks, detail=rows)


if __name__ == '__main__':
    os.makedirs(OUTDIR, exist_ok=True)
    dirs = DIRS
    if '--dir' in sys.argv:
        dirs = [sys.argv[sys.argv.index('--dir') + 1]]
    summary = []
    for dd in dirs:
        for fn in sorted(os.listdir(dd)):
            if not fn.lower().endswith('.gcs'):
                continue
            p = os.path.join(dd, fn)
            try:
                res = run(p)
            except Exception as e:
                summary.append(dict(file=fn, error=repr(e)))
                print('!! %s %r' % (fn, e))
                continue
            checks_ok = all(c['ok'] for c in res['checks']) if res['checks'] else None
            print('%-40s 行 %4d  Σ %13s  对账块 %-10s %13s  差 %10s  块内匹配 %d/%d' % (
                fn, res['rows'], '%.2f' % res['total'],
                (res['fee_match'] or '-')[:10], '%.2f' % res['fee_total'],
                '%.2f' % res['total_diff'],
                sum(1 for c in res['checks'] if c['ok']), len(res['checks'])))
            for c in res['checks']:
                if not c['ok']:
                    print('     ✗ %s %s=%.2f 无对应行Σ' % (c['block'], c['kind'], c['fee']))
            # CSV
            csvp = os.path.join(OUTDIR, os.path.splitext(fn)[0] + '.csv')
            with io.open(csvp, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                w.writerow(['标签', '编号', '名称', '单位', '数量', '单价', '合价', '人工费', '材料费', '机械费', '偏移'])
                for r in res['detail']:
                    w.writerow([r['tag'], r['code'], r['name'], r['unit'], r['qty'], r['price'],
                                r['total'], r['rg'], r['cl'], r['jx'], r['off']])
            res.pop('detail')
            res['csv'] = csvp
            summary.append(res)
    json.dump(summary, io.open(os.path.join(OUTDIR, '_汇总.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('\n汇总写入', os.path.join(OUTDIR, '_汇总.json'))
