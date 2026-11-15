# -*- coding: utf-8 -*-
"""标准消耗量表导出（2004 序列，五专业）+ 覆盖率 + 市政 214 条不通过分类。"""
import csv, os, collections, io

SJ = r'C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out'
OUT = r'D:\dsh\计价软件\out\标准消耗量表'
os.makedirs(OUT, exist_ok=True)
PROF = {'tj2005': '土建', 'az2005': '安装', 'zs2005': '装饰', 'sz2006': '市政', 'yl2006': '园林'}

# 1) 消耗量表
n = 0
by_lib = collections.Counter()
codes = collections.defaultdict(set)
with open(os.path.join(OUT, '标准消耗量_2004.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['专业', '库', '文件', '定额编号', '材料编码', '名称', '单位', '单价', '数量', '合价'])
    for r in csv.DictReader(open(os.path.join(SJ, '消耗量.csv'), encoding='utf-8-sig')):
        lib = r['库']
        if lib not in PROF:
            continue
        w.writerow([PROF[lib], lib, r['文件'], r['定额编号'], r['材料编码'], r['名称'],
                    r['单位'], r['单价'], r['数量'], r['合价']])
        n += 1
        by_lib[lib] += 1
        codes[lib].add((r['文件'], r['定额编号']))
print('消耗量表行数', n, '按专业', dict(by_lib))

# 2) 覆盖率：定额库有效定额 vs 有消耗量
valid = collections.Counter()
vkeys = collections.defaultdict(set)
for r in csv.DictReader(open(os.path.join(SJ, '定额库.csv'), encoding='utf-8-sig')):
    lib = r['库']
    if lib not in PROF:
        continue
    if r['编号'] and r['基价'] not in ('', '0.0') and r['名称'] not in ('J基价', '基价', ''):
        valid[lib] += 1
        vkeys[lib].add((r['文件'], r['编号']))
import csv as _csv
rep_valid = {}
for tag in ('sz2006', 'yl2006'):
    p2 = os.path.join(r'D:\dsh\计价软件\out\sjms修复', '定额头_修复_%s.csv' % tag)
    if os.path.exists(p2):
        rows2 = list(_csv.DictReader(open(p2, encoding='utf-8-sig')))
        rep_valid[tag] = len({(r['文件'], r['编号1']) for r in rows2 if r['编号1']})
cov = []
for lib, name in PROF.items():
    v = rep_valid.get(lib, valid.get(lib, 0))
    c = len(codes.get(lib, set()))
    cov.append((name, lib, v, c, round(100.0 * c / v, 1) if v else None, by_lib.get(lib, 0)))
    print('%-4s %-7s 有效定额 %6d 有消耗量 %6d 覆盖 %s 行 %d' % (name, lib, v, c,
          ('%.1f%%' % (100.0 * c / v)) if v else '—', by_lib.get(lib, 0)))

# 3) 市政 214 条不通过分类
sz_csv = r'D:\dsh\计价软件\out\sjms修复\sz2006_闭环_行解析.csv'
cls = collections.Counter()
ex = []
if os.path.exists(sz_csv):
    for r in csv.DictReader(open(sz_csv, encoding='utf-8-sig')):
        if r['判定'] == '通过':
            continue
        try:
            base = float(r['基价'])
            s = float(r['Σ(单价×数量)'])
        except ValueError:
            continue
        diff = s - base
        if base <= 0:
            cls['基价异常'] += 1
        elif diff < -0.5 * base:
            cls['漏行(Σ<50%基价)'] += 1
        elif diff > max(0.02, base * 0.005):
            cls['超算(Σ>基价+0.5%)'] += 1
        else:
            cls['小幅差异(其余)'] += 1
        if len(ex) < 8:
            ex.append((r['编号'], r['名称'][:16], base, s, round(diff, 2)))
print('市政不通过分类', dict(cls))
for e in ex:
    print('  ', e)

rep = io.StringIO()
rep.write('# 标准消耗量表导出（2004 序列，2026-11-10）\n\n')
rep.write('- 文件：`out\\标准消耗量表\\标准消耗量_2004.csv`，**%d 行**（五专业）\n' % n)
rep.write('- 列：专业/库/文件/定额编号/材料编码/名称/单位/单价/数量/合价\n\n')
rep.write('## 覆盖率（有效定额 → 有消耗量）\n\n| 专业 | 库 | 有效定额 | 有消耗量 | 覆盖率 | 消耗量行 |\n|---|---|---|---|---|---|\n')
for name, lib, v, c, rate, rows in cov:
    rep.write('| %s | %s | %d | %d | %s | %d |\n' % (name, lib, v, c,
              ('%.1f%%' % rate) if rate is not None else '—', rows))
rep.write('\n## 市政 sz2006 不通过分类（%d 条）\n\n| 类别 | 条数 |\n|---|---|\n' % sum(cls.values()))
for k, v in cls.most_common():
    rep.write('| %s | %d |\n' % (k, v))
rep.write('\n样例：\n')
for e in ex:
    rep.write('- `%s %s` 基价 %.2f / Σ %.2f / 差 %.2f\n' % e)
rep.write('\n> 说明：市政不通过集中在「换算变体/主材不计基价/重复记录」，本轮按差额比例分三类计数；\n')
rep.write('> 逐条明细见 `out\\sjms修复\\sz2006_闭环_行解析.csv`。\n')
open(os.path.join(OUT, '报告_标准消耗量表.md'), 'w', encoding='utf-8').write(rep.getvalue())
print('报告写出')
