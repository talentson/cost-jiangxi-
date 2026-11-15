# -*- coding: utf-8 -*-
"""yl2006 修复验证：用 marker=b'ex' 重解 ylde01.des，抽消耗量算基价，与记录内基价比对。"""
import sys, os, struct, re, csv, json
sys.path.insert(0, r'C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\tools')
import parse_des as PD

YD = r'D:\工作\sjms2010\yl2006'
OUT = r'D:\dsh\计价软件\out\sjms修复'
os.makedirs(OUT, exist_ok=True)

files = [f for f in os.listdir(YD) if f.endswith('.des')]
print('yl2006 文件:', files)

rows = []
for fn in files:
    d = open(os.path.join(YD, fn), 'rb').read()
    for mk in (b'ex', b'ey'):
        hits = [m.start() for m in re.finditer(re.escape(b'\x02' + mk), d)] + [len(d)]
        for i in range(len(hits) - 1):
            rec = d[hits[i]:hits[i + 1]]
            f = PD.extract_record(rec)
            fee = f.get('费用') or {}
            base = fee.get('基价')
            cons = PD.extract_consumption(rec, f.get('_fee_start'))
            recalc = None
            if cons:
                vals = []
                for c in cons:
                    v = c['数值']
                    # 合价候选：0x93 / 0xa3 中非空的那个
                    cand = [x for x in (v[2], v[3]) if x is not None]
                    if cand:
                        vals.append(cand[0])
                if vals:
                    recalc = round(sum(vals), 2)
            if base is None and recalc is None:
                continue
            rows.append([fn, mk.decode(), f.get('编号1'), f.get('编号2'), (f.get('名称') or '')[:30],
                         f.get('单位'), base, recalc, len(cons),
                         round((recalc or 0) - (base or 0), 2) if (recalc is not None and base is not None) else None])

ok = [r for r in rows if r[8] is not None and r[5] is not None and abs(r[8]) <= max(0.02, abs(r[6] or 0) * 0.0005)]
print('解出 %d 条；有基价 %d；有重算 %d；两者都有且通过 %d'
      % (len(rows), sum(1 for r in rows if r[6] is not None), sum(1 for r in rows if r[7] is not None), len(ok)))
for r in rows[:8]:
    print('  ', r)

with open(os.path.join(OUT, 'yl2006_重解.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['文件', '标记', '编号1', '编号2', '名称', '单位', '基价', '重算基价', '消耗量行数', '差额'])
    w.writerows(rows)
print('写', os.path.join(OUT, 'yl2006_重解.csv'))
