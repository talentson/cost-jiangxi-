# -*- coding: utf-8 -*-
"""换算/组价四块的摸底：
 A) std_conv 去重口径与 descr 结构（作用对象/系数/条件）
 B) 配比线索：material 里混凝土/砂浆强度等级
 C) 清单→定额 映射线索：多专业模板对应表、指引库、bq_rule 结构
"""
import sqlite3, re, os, collections, glob

DB = r"D:\dsh\计价软件\out\gld.sqlite"
GLD = r"D:\Program Files\Glodon\数据库30.0\江西"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

# ---------- A ----------
rows = [dict(r) for r in con.execute('SELECT * FROM std_conv')]
print('A) std_conv %d 行' % len(rows))
tuples = collections.Counter((r['series'], r['book'], r['rec_id'], r['name'], r['descr'], r['coef']) for r in rows)
print('   完全去重后 %d 行；重复组 %d；最大组 %d' % (len(tuples), sum(1 for v in tuples.values() if v > 1), max(tuples.values())))
by_rec = collections.Counter((r['series'], r['book'], r['rec_id']) for r in rows)
print('   (series,book,rec_id) 组 %d；平均每组 %.2f 行；最大 %d' % (len(by_rec), len(rows)/len(by_rec), max(by_rec.values())))
# 同 rec_id 不同 descr 的（真实多条换算）
multi = collections.defaultdict(set)
for r in rows:
    multi[(r['series'], r['book'], r['rec_id'])].add((r['name'], r['descr'], r['coef']))
diff = {k: v for k, v in multi.items() if len(v) > 1}
print('   同子目含多种不同换算的 %d 组，例:' % len(diff))
for k, v in list(diff.items())[:3]:
    print('     ', k, list(v)[:3])

pat = re.compile(r'(人工|材料|机械|人工费|材料费|机械费|管理费|利润|综合|基价|含量|单价|台班|整项|子目)')
targets = collections.Counter()
for r in rows:
    m = re.findall(r'([\u4e00-\u9fff]{1,4})\s*\*\s*([\d.]+)', r['descr'] or '')
    if m:
        for t, c in m:
            targets[t] += 1
print('\n   descr 中「X*n」的作用对象 top15:', targets.most_common(15))
nosep = sum(1 for r in rows if not re.search(r'[\*×]', r['descr'] or ''))
print('   descr 里没有 *系数 的行: %d' % nosep)
print('   descr 样例 8 条:')
for r in rows[:8]:
    print('     %-40s | coef=%s' % ((r['descr'] or '')[:40], r['coef']))

# ---------- B ----------
print('\nB) 配比线索')
mats = [dict(r) for r in con.execute('SELECT series,book,code,name,tail4 FROM material')]
grad = re.compile(r'(C\d{2,3}|M\d{2,3}|CL\d|CF\d|干混|预拌|现浇|砌筑|抹灰|砂浆|混凝土)')
hit = [m for m in mats if m['name'] and grad.search(m['name'])]
print('   材料名含强度/配比关键词: %d / %d' % (len(hit), len(mats)))
print('   样例 10:', [(m['code'], m['name']) for m in hit[:10]])
names = collections.Counter(m['name'] for m in mats if m['name'])
print('   同名多编码的材料（可替换候选）: %d 种，例:' % sum(1 for v in names.values() if v > 1))
for n, v in names.most_common(8):
    print('     %-24s x%d' % (n[:24], v))

# ---------- C ----------
print('\nC) 清单→定额 映射线索')
pat2 = os.path.join(GLD, '**', '*对应表*.xml')
hits = glob.glob(pat2, recursive=True)
print('   多专业模板对应表 命中 %d 个:' % len(hits))
for h in hits[:10]:
    print('     ', h.replace(GLD, '.'), os.path.getsize(h))
for r in con.execute('SELECT standard,lib,COUNT(*) n FROM bq_rule GROUP BY standard,lib'):
    print('   bq_rule:', dict(r))
print('   bq_rule 样例 3:')
for r in con.execute('SELECT code,name,unit,element_type,qty_name,qty_expr FROM bq_rule LIMIT 3'):
    print('     ', dict(r))
