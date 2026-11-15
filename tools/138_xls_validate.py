# -*- coding: utf-8 -*-
"""兴丰和园 5# / 40# 的 .xls 解析与恒等式校验（神机妙算导出表：表-01/03/04）。

校验项：
  R1 表-01 逐行：总价 = 数量 × 单价
  R2 表-01：Σ明细总价 = 表-01「合  计」
  R3 表-03 逐行：合价 = (市场价-定额价) × 数量
  R4 表-03：Σ明细合价 = 表-03「合  计」
  R5 表-04：工程费用 = 一+二+三+四+五+六+七+八+九+AW
  R6 表-04：规费 = 社保(3) + 上级费(4)
  R7 表-04：FW = AW + 临时设施费
  R8 表-04：合计 = 十(工程费用) + 十一(让利)
  R9 表-04：总计 = 各部分造价合计之和
  R10 跨表：表-01 合计 ≈ 表-04 (一 + 二)
  R11 跨表：表-03 合计 ≈ 表-04 四(价差) 之和
输出 out\\real_xingfeng\\*_校验.json + 校验报告.md + 差异清单.csv
"""
import os, sys, json, csv, re
sys.path.insert(0, r'D:\dsh\计价软件\tools')
import importlib.util
spec = importlib.util.spec_from_file_location('xl', r'D:\dsh\计价软件\tools\136_xls_read.py')
xl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xl)

SRC = r'D:\dsh\计价软件\samples\兴丰和园5#'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
os.makedirs(OUT, exist_ok=True)
TOL = 0.02


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(',', '')
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_fee_blocks(grid):
    """返回 [{部分, fee:{名称:金额}, 合计行}]"""
    blocks = []
    cur = None
    for r in grid:
        cells = [str(x).strip() for x in r]
        joined = ' '.join(cells)
        if '表-04' in joined:
            if cur:
                blocks.append(cur)
            cur = dict(part='', fee={}, total=None, rows=[])
            continue
        if cur is None:
            continue
        m = re.search(r'〖(.+?)〗', joined)
        if m:
            cur['part'] = m.group(1)
            continue
        name = cells[1] if len(cells) > 1 else ''
        val = num(r[4]) if len(r) > 4 else None
        seq = cells[0] if cells else ''
        if seq:
            cur.setdefault('seq', {})[seq] = val
        if name:
            cur['fee'][name] = val
            cur['rows'].append((name, cells[2] if len(cells) > 2 else '', num(r[3]) if len(r) > 3 else None, val))
        if '合计' in name and val is not None:
            cur['total'] = val
    if cur:
        blocks.append(cur)
    return blocks


def parse_boq(grid):
    rows, subtotal = [], None
    for i, r in enumerate(grid):
        cells = [str(x).strip() for x in r]
        if len(cells) < 8:
            continue
        c0, c1 = cells[0], cells[1]
        name = cells[2]
        if re.fullmatch(r'\d+', c0) and c1 and num(r[7]) is not None:
            qty, price, total = num(r[4]), num(r[5]), num(r[7])
            if total is not None:
                rows.append(dict(code=c1, name=name, unit=cells[3], qty=qty, price=price, total=total,
                                 wage_price=num(r[6]), wage_total=num(r[8]) if len(r) > 8 else None))
        if '合' in name and '计' in name:
            v = num(r[7]) if len(r) > 7 else None
            if v is not None:
                subtotal = v
    return rows, subtotal


def parse_diff(grid):
    rows, subtotal = [], None
    for r in grid:
        cells = [str(x).strip() for x in r]
        if len(cells) < 9:
            continue
        c0, c1, name = cells[0], cells[1], cells[2]
        if re.fullmatch(r'\d+', c0) and c1 and num(r[8]) is not None:
            rows.append(dict(code=c1, name=name, unit=cells[3], qty=num(r[4]),
                             base_price=num(r[5]), market_price=num(r[6]),
                             diff=num(r[7]), amount=num(r[8])))
        if '合' in name and '计' in name:
            v = num(r[8])
            if v is not None:
                subtotal = v
    return rows, subtotal


def fee(blocks, name):
    for b in blocks:
        for k, v in b['fee'].items():
            if k.replace(' ', '') == name:
                return v
    return None


def all_fee(blocks, name):
    out = []
    for b in blocks:
        for k, v in b['fee'].items():
            if k.replace(' ', '') == name:
                out.append(v)
    return out


results = []
diffs = []
for fn in sorted(os.listdir(SRC)):
    if not fn.lower().endswith('.xls'):
        continue
    path = os.path.join(SRC, fn)
    try:
        book = xl.read_xls(path)
    except Exception as e:
        results.append(dict(file=fn, error=str(e)))
        continue
    # 取含表-04/01/03 的 sheet
    g4 = next((g for n, g in book.items() if any('表-04' in ' '.join(str(x) for x in r) for r in g)), None)
    g1 = next((g for n, g in book.items() if any('表-01' in ' '.join(str(x) for x in r) for r in g)), None)
    g3 = next((g for n, g in book.items() if any('表-03' in ' '.join(str(x) for x in r) for r in g)), None)
    blocks = parse_fee_blocks(g4) if g4 else []
    boq, boq_total = parse_boq(g1) if g1 else ([], None)
    diff_rows, diff_total = parse_diff(g3) if g3 else ([], None)

    checks = []
    # R1
    bad1 = [b for b in boq if b['qty'] is not None and b['price'] is not None and b['total'] is not None
            and abs(b['qty'] * b['price'] - b['total']) > max(TOL, abs(b['total']) * 0.0005)]
    checks.append(('R1 表-01 总价=数量×单价', len(boq) - len(bad1), len(boq), bad1))
    # R2
    s1 = round(sum(b['total'] for b in boq), 2)
    if boq_total is None and not boq:
        checks.append(('R2 Σ表-01明细=表-01合计', 0, 0, []))
    else:
        checks.append(('R2 Σ表-01明细=表-01合计', 1 if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else 0,
                       1, [] if (boq_total is not None and abs(s1 - boq_total) <= 0.05) else [dict(sum=s1, total=boq_total)]))
    # R3
    pump = [b for b in diff_rows if '泵送' in b['name']]
    cand3 = [b for b in diff_rows if '泵送' not in b['name']]
    bad3 = [b for b in cand3 if None not in (b['qty'], b['base_price'], b['market_price'], b['amount'])
            and abs((b['market_price'] - b['base_price']) * b['qty'] - b['amount']) > max(TOL, abs(b['amount']) * 0.0005)]
    checks.append(('R3 表-03 合价=(市场价-定额价)×数量(排除泵送%d行)' % len(pump),
                   len(cand3) - len(bad3), len(cand3), bad3))
    # R4
    s3 = round(sum(b['amount'] for b in diff_rows), 2)
    if diff_total is None and not diff_rows:
        checks.append(('R4 Σ表-03明细=表-03合计', 0, 0, []))
    else:
        checks.append(('R4 Σ表-03明细=表-03合计', 1 if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else 0,
                       1, [] if (diff_total is not None and abs(s3 - diff_total) <= 0.05) else [dict(sum=s3, total=diff_total)]))

    # 表-04 恒等（按每个部分）
    for bi, b in enumerate(blocks):
        f = {k.replace(' ', ''): v for k, v in b['fee'].items()}
        part = b['part'] or ('块%d' % (bi + 1))
        tot = b['total']
        one, two, three = f.get('直接工程费'), f.get('技术措施费'), f.get('组织措施费')
        four, five, six, seven = f.get('价差'), f.get('企业管理费'), f.get('利润'), f.get('估价及未计价材')
        eight, nine = f.get('规费'), f.get('税金')
        ten, eleven = f.get('工程费用'), f.get('让利')
        aw = f.get('AW')
        if aw is None:
            aw = (b.get('seq') or {}).get('AW')
        # R5
        if None not in (one, two, three, four, five, six, eight, nine):
            calc = (one or 0) + (two or 0) + (three or 0) + (four or 0) + (five or 0) + (six or 0) \
                   + (seven or 0) + (eight or 0) + (nine or 0) + (aw or 0)
            checks.append(('R5 工程费用=一~九+AW [%s]' % part,
                           1 if abs(calc - (ten or 0)) <= 0.05 else 0, 1, [] if abs(calc - (ten or 0)) <= 0.05
                           else [dict(calc=round(calc, 2), listed=ten)]))
        # R6
        s3v, sup = f.get('社保等四项') or f.get('社保等四项') , f.get('上级(行业)管理费')
        if eight is not None and (s3v is not None or sup is not None):
            calc = (s3v or 0) + (sup or 0)
            checks.append(('R6 规费=社保+上级费 [%s]' % part,
                           1 if abs(calc - eight) <= 0.05 else 0, 1, [] if abs(calc - eight) <= 0.05
                           else [dict(calc=round(calc, 2), listed=eight)]))
        # R7
        fw, tmp = f.get('FW'), f.get('临时设施费')
        if fw is not None and aw is not None and tmp is not None:
            calc = aw + tmp
            checks.append(('R7 FW=AW+临时设施费 [%s]' % part,
                           1 if abs(calc - fw) <= 0.05 else 0, 1, [] if abs(calc - fw) <= 0.05
                           else [dict(calc=round(calc, 2), listed=fw)]))
        # R8
        if tot is not None and ten is not None:
            calc = ten + (eleven or 0)
            checks.append(('R8 合计=工程费用+让利 [%s]' % part,
                           1 if abs(calc - tot) <= 0.05 else 0, 1, [] if abs(calc - tot) <= 0.05
                           else [dict(calc=round(calc, 2), listed=tot)]))
    # R9 总计
    tots = [b['total'] for b in blocks if b['total'] is not None]
    grand = None
    for r in (g4 or []):
        cells = [str(x).strip() for x in r]
        if any('总计' in c for c in cells):
            grand = num(r[4]) if len(r) > 4 else None
            if grand is not None:
                break
    if grand is not None and len(tots) >= 2:
        calc = round(sum(tots), 2)
        checks.append(('R9 总计=各部分合计之和', 1 if abs(calc - grand) <= 0.05 else 0, 1,
                       [] if abs(calc - grand) <= 0.05 else [dict(calc=calc, listed=grand)]))
    # R10/R11 跨表
    if boq_total is not None and blocks:
        one = sum(v for v in all_fee(blocks, '直接工程费') if v is not None)
        two = sum(v for v in all_fee(blocks, '技术措施费') if v is not None)
        calc = round(one + two, 2)
        r10_ok = abs(boq_total - calc) <= 0.05
        note = '（主材不计间接费：表-01 含主材、表-04 不含，属口径差）' if ('主材不计' in fn and not r10_ok) else ''
        checks.append(('R10 表-01合计≈表-04(一+二)' + note, 1 if r10_ok else 0, 1,
                       [] if abs(boq_total - calc) <= 0.05 else [dict(boq=boq_total, fee=calc, diff=round(boq_total - calc, 2))]))
    if diff_total is not None and blocks:
        four = sum(v for v in all_fee(blocks, '价差') if v is not None)
        checks.append(('R11 表-03合计≈表-04价差合计', 1 if abs(diff_total - four) <= 2.0 else 0, 1,
                       [] if abs(diff_total - four) <= 0.05 else [dict(diff=diff_total, fee=round(four, 2), d=round(diff_total - four, 2))]))

    passed = sum(1 for c in checks if c[3] == [] and c[1] == c[2] or (c[0].startswith(('R5', 'R6', 'R7', 'R8', 'R9', 'R10', 'R11')) and c[1] == 1))
    results.append(dict(file=fn, sheets=list(book.keys()), boq_rows=len(boq), diff_rows=len(diff_rows),
                        boq_total=boq_total, diff_total=diff_total,
                        blocks=[dict(part=b['part'], total=b['total']) for b in blocks],
                        checks=[dict(name=c[0], ok=c[1], n=c[2], bad=c[3]) for c in checks]))
    for c in checks:
        if c[3]:
            diffs.append([fn, c[0], json.dumps(c[3][:3], ensure_ascii=False)[:200]])
    print('%s：表-01 %d 行 合计 %s；表-03 %d 行 合计 %s；检查 %d 项，失败 %d'
          % (fn, len(boq), boq_total, len(diff_rows), diff_total, len(checks), sum(1 for c in checks if c[3])))

json.dump(results, open(os.path.join(OUT, '兴丰和园_校验.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
with open(os.path.join(OUT, '兴丰和园_差异清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['文件', '校验项', '差异'])
    w.writerows(diffs)
print('写出', os.path.join(OUT, '兴丰和园_校验.json'), '差异', len(diffs))
