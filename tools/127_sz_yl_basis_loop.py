# -*- coding: utf-8 -*-
"""用「修复后的 sz2006/yl2006 定额头」×「sjms 消耗量（sz2006/yl2006 行）」跑 2004 闭环。"""
import csv, os, collections

OUT = r'D:\dsh\计价软件\out\sjms修复'
SJ = r'C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out'


def load_repair(tag):
    p = os.path.join(OUT, '定额头_修复_%s.csv' % tag)
    rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    d = {}
    for r in rows:
        code = (r['编号1'] or '').strip()
        if not code:
            continue
        d.setdefault(code, r)
    return d


def load_cons(lib):
    d = collections.defaultdict(float)
    n = 0
    for r in csv.DictReader(open(os.path.join(SJ, '消耗量.csv'), encoding='utf-8-sig')):
        if r['库'] != lib:
            continue
        try:
            je = float(r['合价'])
        except ValueError:
            je = 0.0
        d[r['定额编号']] += je
        n += 1
    return d, n


for tag, lib in (('sz2006', 'sz2006'), ('yl2006', 'yl2006')):
    rep = load_repair(tag)
    cons, n = load_cons(lib)
    print('\n==', tag, '修复头', len(rep), '条；消耗量行', n, '；消耗量定额编号', len(cons))
    common = [c for c in rep if c in cons]
    print('   编号可对上', len(common), '/', len(rep))
    ok = bad = 0
    diffs = []
    for c in common:
        base = float(rep[c]['基价'])
        recalc = round(cons[c], 2)
        diff = round(recalc - base, 2)
        if abs(diff) <= max(0.02, abs(base) * 0.0005):
            ok += 1
        else:
            bad += 1
            diffs.append((c, rep[c]['名称'][:16], base, recalc, diff))
    print('   闭环通过 %d / 可对 %d = %.1f%%' % (ok, len(common), 100.0 * ok / len(common) if common else 0))
    for x in sorted(diffs, key=lambda y: -abs(y[4]))[:4]:
        print('    差:', x)
