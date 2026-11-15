# -*- coding: utf-8 -*-
"""同义词表能提升多少 level=1：用 pool_level_map_v2.csv 逐行分类估算。

判据（与匹配器 v3 一致）：
  A 档（可计入 level=1）：族 matchable=True 且 单位相容 且 与族内某信息价名称 canonical LCS≥0.60
  B 档（上限，仅族对上）：加总到族级，不要求品目 LCS（含「镀锌钢管」这类族对品目不对的行）
输出：out\\信息价\\level_estimate_thesaurus.json（UTF-8）+ 控制台摘要。
"""
import csv, io, json, os, sys
from collections import Counter, defaultdict

WS = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(WS, 'tools', 'info_price'))
import thesaurus as T

POOL = os.path.join(WS, 'out', '信息价', 'pool_level_map_v2.csv')
OUT = os.path.join(WS, 'out', '信息价', 'level_estimate_thesaurus.json')

# 信息价候选：由 387 个名称的族归属构成（名称/单位从 info_price 库去重）
import sqlite3
con = sqlite3.connect('file:' + os.path.join(WS, 'out', '信息价', 'info_price.sqlite') + '?mode=ro', uri=True)
info_rows = con.execute("""select name, ifnull(spec,''), ifnull(unit,''), count(*) n
                           from info_price group by name, spec, unit""").fetchall()
info_by_fam = defaultdict(list)
for nm, sp, un, n in info_rows:
    info_by_fam[T.info_family_of(nm, sp, un)].append((nm, sp, un, n))
print('信息价去重(名称+规格+单位) %d 组，族 %d 个' % (len(info_rows), len(info_by_fam)))
for f in sorted(info_by_fam, key=lambda k: -len(info_by_fam[k]))[:12]:
    print('   %-10s %d 组' % (f, len(info_by_fam[f])))

rows = []
with io.open(POOL, encoding='utf-8-sig') as f:
    rd = csv.DictReader(f)
    for r in rd:
        rows.append(r)
print('\npool 行 %d；现 level 分布 %s' % (len(rows), dict(Counter(r['level'] for r in rows))))

stat = defaultdict(lambda: defaultdict(float))
detail = []
for r in rows:
    lv = r['level']
    c = T.classify(r['name'], r.get('spec', ''), r.get('unit', ''))
    fam = c['family']
    stat[fam]['rows'] += 1
    stat[fam]['lv' + str(lv)] += 1
    if not c['matchable'] or not info_by_fam.get(fam):
        continue
    # 单位相容：与族内任一候选单位可换
    cands = [x for x in info_by_fam[fam] if T.units_compatible(r.get('unit', ''), x[2])]
    if not cands:
        stat[fam]['unit_bad'] += 1
        continue
    stat[fam]['B'] += 1
    # 品目限定词互斥 + 规格同档过滤
    ok = []
    for nm, sp, un, n in cands:
        if T.exclusive_conflict(r['name'], nm):
            continue
        same, why_item = T.item_compatible(r['name'], nm, fam)
        if not same:
            continue
        good, why = T.spec_compatible(r['name'], r.get('spec', ''), nm, sp)
        if not good:
            continue
        ok.append((nm, T.lcs_ratio(r['name'], nm), why or why_item))
    if not ok:
        stat[fam]['conflict'] += 1
        continue
    best = max(ok, key=lambda x: x[1])
    score = best[1]
    # 族内只有一个品目且两边限定词都空时，canonical 恒等 → LCS=1.0，视为「强命中」
    if score >= 0.60:
        stat[fam]['A'] += 1
        if lv in ('0', '3'):
            detail.append(dict(member_code=r['member_code'], name=r['name'], unit=r.get('unit', ''),
                               family=fam, level=lv, info_name=best[0], score=round(score, 3),
                               flag=best[2]))

tot = len(rows)
lv_now = Counter(r['level'] for r in rows)
A = sum(stat[f]['A'] for f in stat)
B = sum(stat[f]['B'] for f in stat)
A_lv0 = sum(1 for d in detail if d['level'] == '0')
A_lv3 = sum(1 for d in detail if d['level'] == '3')
print('\n== 估算 ==')
print('A 档（族+单位+品目 LCS≥0.60）可命中：%d 行（%.1f%%）' % (A, 100.0 * A / tot))
print('   其中现 level=0：%d 行；现 level=3：%d 行' % (A_lv0, A_lv3))
print('B 档（仅族+单位对上，上限）：%d 行（%.1f%%）' % (B, 100.0 * B / tot))
print('现 level=1：%d 行（%.1f%%）' % (lv_now.get('1', 0), 100.0 * lv_now.get('1', 0) / tot))
print('\n== 分族（行数≥20 且 A+B>0）==')
print('%-10s %6s %6s %6s %6s %6s' % ('族', '行数', 'lv0', 'lv3', 'B档', 'A档'))
for fam in sorted(stat, key=lambda k: -(stat[k]['A'] + stat[k]['B'])):
    s = stat[fam]
    if s['rows'] >= 20 and (s['A'] + s['B']) > 0:
        print('%-10s %6d %6d %6d %6d %6d' % (fam, s['rows'], s['lv0'], s['lv3'], s['B'], s['A']))

json.dump(dict(total=tot, level_now=dict(lv_now), A=int(A), A_lv0=int(A_lv0), A_lv3=int(A_lv3),
               B=int(B), by_family={f: {k: int(v) for k, v in stat[f].items()} for f in stat},
               sample=detail[:50]),
          io.open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\nwritten %s' % OUT)
