# -*- coding: utf-8 -*-
"""gcs 行布局标定：用 xls 表-01 的 58 行总价定位，反推行内槽位，再独立提取校验。

产出：
  out\\real_xingfeng\\gcs_行布局.json   （每行的 gcs 偏移与 qty/price/total 槽位）
  out\\real_xingfeng\\gcs_提取_基础以上建筑.csv
  out\\real_xingfeng\\报告_gcs实测.md
"""
import struct, sys, os, json, csv
sys.path.insert(0, r'D:\dsh\计价软件\tools')
import importlib.util

spec = importlib.util.spec_from_file_location('xl', r'D:\dsh\计价软件\tools\136_xls_read.py')
xl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xl)

GCS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
OUT = r'D:\dsh\计价软件\out\real_xingfeng'
os.makedirs(OUT, exist_ok=True)
d = open(GCS, 'rb').read()

book = xl.read_xls(XLS)
g1 = next(g for n, g in book.items() if any('表-01' in ' '.join(str(x) for x in r) for r in g))
xrows = []
for r in g1:
    c = [str(x).strip() for x in r]
    if len(c) < 8 or not c[0].isdigit() or not c[1] or not isinstance(r[7], float):
        continue
    xrows.append(dict(code=c[1], name=c[2], unit=c[3], qty=r[4], price=r[5],
                      wage_price=r[6] if isinstance(r[6], float) else None, total=r[7],
                      wage_total=r[8] if len(r) > 8 and isinstance(r[8], float) else None))

# 1) 总价→偏移（7.0-8.0MB）
tot_idx = {}
for off in range(7_000_000, min(len(d), 8_000_000) - 7):
    v = struct.unpack_from('<d', d, off)[0]
    tot_idx.setdefault(round(v, 2), []).append(off)

mapped = []
for x in xrows:
    offs = tot_idx.get(round(x['total'], 2), [])
    if not offs:
        mapped.append(dict(x=x, off=None))
        continue
    # 取第一个偏移，反推 qty/price 槽位（尝试 -8/-16/-24）
    off = offs[0]
    cand = {}
    for back in (8, 16, 24, 32):
        if off - back >= 0:
            cand[back] = round(struct.unpack_from('<d', d, off - back)[0], 6)
    mapped.append(dict(x=x, off=off, offs=offs, back=cand))

# 2) 判定槽位：看哪个 back 值等于 qty / price
slot_q = slot_p = None
votes_q, votes_p = {}, {}
for m in mapped:
    if not m.get('off'):
        continue
    x = m['x']
    for back, v in m['back'].items():
        if x['qty'] is not None and abs(v - x['qty']) <= 0.0005:
            votes_q[back] = votes_q.get(back, 0) + 1
        if x['price'] is not None and abs(v - x['price']) <= 0.0005:
            votes_p[back] = votes_p.get(back, 0) + 1
if votes_q:
    slot_q = max(votes_q, key=votes_q.get)
if votes_p:
    slot_p = max(votes_p, key=votes_p.get)
print('数量槽位(相对总价 offset -N):', votes_q, '=>', slot_q)
print('单价槽位:', votes_p, '=>', slot_p)

rows = []
for m in mapped:
    if not m.get('off'):
        continue
    off = m['off']; x = m['x']
    q = struct.unpack_from('<d', d, off - slot_q)[0] if slot_q else None
    p = struct.unpack_from('<d', d, off - slot_p)[0] if slot_p else None
    rows.append(dict(code=x['code'], name=x['name'], unit=x['unit'],
                     qty_gcs=round(q, 6) if q is not None else None,
                     price_gcs=round(p, 6) if p is not None else None,
                     total_gcs=round(x['total'], 2),
                     qty_xls=x['qty'], price_xls=x['price'], total_xls=x['total'],
                     off=off))
ok = sum(1 for r in rows if r['qty_gcs'] is not None and abs(r['qty_gcs'] - r['qty_xls']) <= 1e-4
         and abs(r['price_gcs'] - r['price_xls']) <= 0.005)
print('qty+price 与 xls 一致 %d / %d' % (ok, len(rows)))
print('Σ总价(gcs) = %.2f；xls = %.2f' % (sum(r['total_gcs'] for r in rows), sum(r['total_xls'] for r in rows)))

# 3) 偏移是否单调（文档顺序）
offs = [r['off'] for r in rows]
mono = all(offs[i] < offs[i + 1] for i in range(len(offs) - 1))
print('偏移单调递增:', mono, '首末', offs[0], offs[-1])

json.dump(dict(rows=rows, slot_q=slot_q, slot_p=slot_p, mono=mono),
          open(os.path.join(OUT, 'gcs_行布局.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
with open(os.path.join(OUT, 'gcs_提取_基础以上建筑.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print('写出 json/csv')
