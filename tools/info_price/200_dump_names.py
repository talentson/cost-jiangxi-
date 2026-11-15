# -*- coding: utf-8 -*-
"""只读：导出 ①info_price 去重名称（规格数/行数/期数）②pool 名称词频 top200。
输出 UTF-8 文本到 out\\信息价\\_names_dump.txt（PowerShell 重定向会写 UTF-16，故由本脚本落盘）。"""
import sqlite3, os, io, collections

WS = r'D:\dsh\计价软件'
db = os.path.join(WS, 'out', '信息价', 'info_price.sqlite')
OUT = os.path.join(WS, 'out', '信息价', '_names_dump.txt')
_buf = []


def P(s=''):
    _buf.append(str(s))


con = sqlite3.connect('file:' + db + '?mode=ro', uri=True)
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
P('TABLES %s' % tabs)
for t in tabs:
    cols = [c[1] for c in con.execute('pragma table_info("%s")' % t)]
    n = con.execute('select count(*) from "%s"' % t).fetchone()[0]
    P('  %-12s %6d  %s' % (t, n, cols))

rows = con.execute("""select name, ifnull(spec,''), ifnull(unit,''),
                             count(distinct issue) nq, count(*) n
                      from info_price group by name, spec, unit
                      order by n desc""").fetchall()
names = collections.OrderedDict()
for nm, sp, un, nq, n in rows:
    names.setdefault(nm, []).append((sp, un, nq, n))
P('')
P('去重(名称+规格+单位) 组数 %d；去重名称数 %d' % (len(rows), len(names)))
P('== 名称清单（名称<TAB>规格数<TAB>行数<TAB>期数）==')
for nm, lst in names.items():
    P('%s\t%d\t%d\t%d' % (nm, len(lst), sum(x[3] for x in lst), max(x[2] for x in lst)))

pf = os.path.join(WS, 'out', '信息价', 'pool_level_map_v2.csv')
cnt = collections.Counter()
with io.open(pf, encoding='utf-8-sig') as f:
    head = f.readline().rstrip('\n').split(',')
    i_name = head.index('name') if 'name' in head else 1
    for line in f:
        p = line.rstrip('\n').split(',')
        if len(p) > i_name:
            cnt[p[i_name]] += 1
P('')
P('== pool 名称总数 %d ==' % len(cnt))
P('== pool name top200（名称<TAB>行数）==')
for nm, c in cnt.most_common(200):
    P('%s\t%d' % (nm, c))

io.open(OUT, 'w', encoding='utf-8').write('\n'.join(_buf))
print('written %s lines=%d' % (OUT, len(_buf)))
