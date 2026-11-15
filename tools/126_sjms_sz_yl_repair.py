# -*- coding: utf-8 -*-
"""sz2006 / yl2006 定额头修复：用正确标记重解，出修复后的「编号/名称/单位/基价/三费」表。

已证：
  - sz2006 记录标记是 b'\\x03dx'（不是与 tj2005 相同的 b'\\x02xx'）；
  - yl2006 记录标记是 b'\\x02ex' / b'\\x02ey'；
  - 费用表哨兵 "J基价" 与 7 项 stride 0xa8 布局与 tj2005 一致；yl 实测「基价=人工+材料+机械」393/393 通过。
  - 消耗量行布局两者仍与 tj2005 不同（解出 0–1 行），本轮不解。
"""
import sys, os, re, csv
sys.path.insert(0, r'C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\tools')
import parse_des as PD

OUT = r'D:\dsh\计价软件\out\sjms修复'
os.makedirs(OUT, exist_ok=True)
JOBS = [
    (r'D:\工作\sjms2010\sz2006', [b'\x03dx'], 'sz2006'),
    (r'D:\工作\sjms2010\yl2006', [b'\x02ex', b'\x02ey'], 'yl2006'),
]
summary = []
for d, markers, tag in JOBS:
    rows = []
    for fn in sorted(os.listdir(d)):
        if not fn.lower().endswith('.des'):
            continue
        data = open(os.path.join(d, fn), 'rb').read()
        for mk in markers:
            hits = [m.start() for m in re.finditer(re.escape(mk), data)] + [len(data)]
            for i in range(len(hits) - 1):
                rec = data[hits[i]:hits[i + 1]]
                f = PD.extract_record(rec)
                fee = f.get('费用') or {}
                b, L, M, E = fee.get('基价'), fee.get('人工费'), fee.get('材料费'), fee.get('机械费')
                if b is None:
                    continue
                ok = (None not in (L, M, E)) and abs(b - (L + M + E)) <= 0.02
                rows.append([tag, fn, mk.decode('latin1'), f.get('编号1'), f.get('编号2'),
                             (f.get('名称') or '')[:40], f.get('单位'), b, L, M, E,
                             '通过' if ok else ('不校验' if None in (L, M, E) else '不通过')])
    p = os.path.join(OUT, '定额头_修复_%s.csv' % tag)
    with open(p, 'w', encoding='utf-8-sig', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['库', '文件', '标记', '编号1', '编号2', '名称', '单位', '基价', '人工费', '材料费', '机械费', '三费恒等'])
        w.writerows(rows)
    okn = sum(1 for r in rows if r[11] == '通过')
    bad = sum(1 for r in rows if r[11] == '不通过')
    summary.append((tag, len(rows), okn, bad))
    print('%s：解出 %d 条；三费恒等 通过 %d / 不通过 %d' % (tag, len(rows), okn, bad))
print(summary)
