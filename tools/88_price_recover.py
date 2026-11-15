# -*- coding: utf-8 -*-
"""材料价两级恢复（v1，2026-11-09）
规则（Chief 2026-11-09）：只用精确匹配，禁止包含匹配；匹配不上留「待询价」。

P1 price_dinge：成员编码 == 消耗量.csv 材料编码（精确）
    → 取该编码在定额消耗量里的 单价（定额基价口径），来源写 库/文件，标 2004 序列
P2 price_ref（编码）：成员编码 == 材料价格库.csv 材料编码（精确）
    → 取价格信息价，来源文件名带年月（如 价格信息[南昌2011-01].jgs / 2011年9月）
P3 price_ref（名称+单位）：成员名称 == 价格库名称（去 A/B 前缀与 |规格 后）且单位一致、
    且该 (名称,单位) 在价格库里价格唯一 → 取价；否则「同名多价/单位不明」→ 待询价

输出：
  out\\换算与组价\\material_swap_pool.csv（覆盖，加 来源日期/价格口径 两列）
  out\\换算与组价\\material_swap_pool_stat.csv（每族有价/待询价）
  out\\换算与组价\\报告_材料价恢复.md
  gld.sqlite: material_swap_pool 表 price/price_unit/price_source/price_status 更新
"""
import csv, re, sqlite3, collections, io, os
from pathlib import Path

SJ = Path(r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out")
OUT = Path(r"D:\dsh\计价软件\out\换算与组价")
POOL = OUT / 'material_swap_pool.csv'
DB = Path(r"D:\dsh\计价软件\out\gld.sqlite")

COLS = ['族名', '成员编码', '成员名称', '强度等级', '规格', '序列', '书册', 'material_rowid',
        '价格', '价格单位', '价格来源', '价格状态', '族内序', '来源日期', '价格口径']


def r2(x):
    return round(float(x) + 1e-12, 2)


# ---------- P1 源：消耗量 ----------
xiao = collections.defaultdict(list)          # code -> [(unit, price, lib, file)]
for row in csv.DictReader(open(SJ / '消耗量.csv', encoding='utf-8-sig')):
    c = (row['材料编码'] or '').strip()
    if not c:
        continue
    try:
        p = float(row['单价'] or 0)
    except ValueError:
        continue
    xiao[c].append(((row['单位'] or '').strip(), p, row['库'], row['文件']))
print('消耗量：编码 %d 个 / %d 行' % (len(xiao), sum(len(v) for v in xiao.values())))

# ---------- P2/P3 源：材料价格库 ----------
def date_of(fn):
    m = re.search(r'\[([^\]]+)\]', fn or '')
    if m:
        return m.group(1)
    m = re.search(r'(20\d\d)\s*年\s*(\d{1,2})\s*月', fn or '')
    if m:
        return '%s-%02d' % (m.group(1), int(m.group(2)))
    m = re.search(r'(20\d\d)\s*年', fn or '')
    if m:
        return m.group(1)
    return '未标日期'


def base_name(nm):
    """去价格库的材料类前缀（实测前缀：B 48,816 / C 13,656 / B{编码} 4,182 / A 54）与 |规格 后缀。"""
    s = (nm or '').strip()
    s = re.sub(r'^([ABC])(\{\d+\})?', '', s)
    s = s.split('|')[0].strip()
    return s


lib_by_code = collections.defaultdict(list)   # code -> [(price, unit, file, date)]
lib_by_key = collections.defaultdict(list)    # (base, unit) -> [(price, file, date, raw_name)]
for row in csv.DictReader(open(SJ / '材料价格库.csv', encoding='utf-8-sig')):
    c = (row['材料编码'] or '').strip()
    nm = (row['名称'] or '').strip()
    un = (row['单位'] or '').strip()
    try:
        p = float(row['价格'] or 0)
    except ValueError:
        continue
    f = row['文件']
    if c:
        lib_by_code[c].append((p, un, f, date_of(f)))
    lib_by_key[(base_name(nm), un)].append((p, f, date_of(f), nm))
print('价格库：编码 %d 个；名称+单位键 %d 个' % (len(lib_by_code), len(lib_by_key)))

pool = list(csv.DictReader(open(POOL, encoding='utf-8-sig')))
print('池行 %d' % len(pool))

stat = collections.Counter()
filled = []
for r in pool:
    code = (r['成员编码'] or '').strip()
    name = (r['成员名称'] or '').strip()
    price = None; unit = ''; src = ''; status = ''; dt = ''; cal = ''
    # P1
    rows = xiao.get(code)
    if rows:
        cnt = collections.Counter((r2(p), u) for (u, p, _, _) in rows)
        (pv, uv), n = cnt.most_common(1)[0]
        ex = [x for x in rows if r2(x[1]) == pv][0]
        price, unit = pv, uv
        src = '消耗量.csv:%s/%s' % (ex[2], ex[3])
        dt = '2004序列'
        cal = '定额基价'
        status = '有价-编码精确'
        stat['P1_消耗量编码'] += 1
    else:
        # P2 价格库编码
        rows2 = lib_by_code.get(code)
        if rows2:
            rows2 = sorted(rows2, key=lambda x: x[3])
            p, un, f, d = rows2[-1]          # 取日期最新的一条
            price, unit, src, dt, cal = r2(p), un, '材料价格库:%s' % f, d, '价格信息'
            status = '有价-编码精确(价格信息)'
            stat['P2_价格库编码'] += 1
        else:
            # P3 名称+单位
            base = base_name(name)
            units = set(u for (b, u) in lib_by_key if b == base)
            if len(units) == 1:
                un = next(iter(units))
                cand = lib_by_key[(base, un)]
                prices = set(r2(p) for (p, _, _, _) in cand)
                if len(prices) == 1:
                    cand2 = sorted(cand, key=lambda x: x[2])
                    p, f, d, raw = cand2[-1]
                    price, unit = r2(p), un
                    src = '材料价格库:%s（%s）' % (f, raw)
                    dt, cal = d, '价格信息'
                    status = '有价-名称+单位精确'
                    stat['P3_价格库名称'] += 1
                elif not prices:
                    status = '待询价(价格库同名无价)'
                    stat['待询价'] += 1
                else:
                    status = '待询价(同名多价%d档)' % len(prices)
                    stat['待询价'] += 1
            elif len(units) > 1:
                status = '待询价(同名多单位)'
                stat['待询价'] += 1
            else:
                status = '待询价(无精确匹配)'
                stat['待询价'] += 1
    if price is None:
        price = ''
        unit = ''
        status = status or '待询价(无精确匹配)'
    filled.append([r['族名'], r['成员编码'], r['成员名称'], r['强度等级'], r['规格'], r['序列'],
                   r['书册'], r['material_rowid'], price, unit, src, status, r['族内序'], dt, cal])

with open(POOL, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(COLS)
    w.writerows(filled)
print('写回 pool：%d 行' % len(filled))

# 每族统计
fam = collections.OrderedDict()
for x in filled:
    d = fam.setdefault(x[0], dict(n=0, p=0))
    d['n'] += 1
    if x[8] != '':
        d['p'] += 1
with open(OUT / 'material_swap_pool_stat.csv', 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['族名', '成员数', '有价成员', '待询价成员'])
    for k, d in fam.items():
        w.writerow([k, d['n'], d['p'], d['n'] - d['p']])

# 回写 gld.sqlite
con = sqlite3.connect(str(DB))
con.execute('DELETE FROM material_swap_pool')
con.executemany('INSERT INTO material_swap_pool(family,member_code,member_name,grade,spec,series,book,'
                'material_rowid,price,price_unit,price_source,price_status,rank_in_family) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [(x[0], x[1], x[2], x[3], x[4], x[5], x[6], x[7],
                  (x[8] if x[8] != '' else None), x[9], x[10], x[11], x[12]) for x in filled])
con.commit()
con.close()
print('gld.sqlite material_swap_pool 已更新 %d 行' % len(filled))

n = len(filled)
nprice = sum(1 for x in filled if x[8] != '')
by_series = collections.Counter()
for x in filled:
    by_series[(x[5], x[8] != '')] += 1
rep = io.StringIO()
rep.write('# 材料价两级恢复报告（2026-11-09）\n\n')
rep.write('- 池行 **%d**；**有价 %d（%.1f%%）**；**待询价 %d（%.1f%%）**\n'
          % (n, nprice, 100.0 * nprice / n, n - nprice, 100.0 * (n - nprice) / n))
rep.write('- 口径：只用精确匹配，**无包含匹配**；每条价格都带来源文件与日期/口径。\n\n')
rep.write('## 1. 三级来源命中\n\n| 级别 | 判据 | 行数 | 价格口径 |\n|---|---|---|---|\n')
rep.write('| P1 price_dinge | 成员编码 == 消耗量.csv 材料编码 | %d | 定额基价（2004 序列消耗量） |\n' % stat['P1_消耗量编码'])
rep.write('| P2 price_ref(编码) | 成员编码 == 材料价格库.csv 材料编码 | %d | 价格信息（文件名带年月） |\n' % stat['P2_价格库编码'])
rep.write('| P3 price_ref(名称+单位) | 名称（去 A/B 前缀与\\|规格）相等且单位一致、该键价格唯一 | %d | 价格信息 |\n' % stat['P3_价格库名称'])
rep.write('| — | 待询价 | %d | — |\n\n' % stat['待询价'])
rep.write('## 2. 待询价原因分布\n\n')
reason = collections.Counter(x[11] for x in filled if x[8] == '')
for k, v in reason.most_common():
    rep.write('- %s：%d\n' % (k, v))
famall = collections.defaultdict(lambda: [0, 0])
for x in filled:
    d = famall[x[0]]; d[0] += 1
    if x[8] != '':
        d[1] += 1
rep.write('\n**强度等级替换可用性**：共 %d 族；全族有价（可算价差）**%d 族**，部分有价 %d 族，全无价 %d 族。\n'
          % (len(famall), sum(1 for n, p in famall.values() if n >= 2 and p == n),
             sum(1 for n, p in famall.values() if 0 < p < n),
             sum(1 for n, p in famall.values() if p == 0)))
rep.write('\n## 3. 按序列\n\n| 序列 | 行数 | 有价 | 待询价 |\n|---|---|---|---|\n')
for s in sorted(set(x[5] for x in filled)):
    tot = sum(1 for x in filled if x[5] == s)
    pr = sum(1 for x in filled if x[5] == s and x[8] != '')
    rep.write('| %s | %d | %d | %d |\n' % (s, tot, pr, tot - pr))
rep.write('\n## 4. 口径警告（必读）\n\n')
rep.write('1. P1 的价是**2004 序列消耗量里的定额基价**。用于 2004/2006 序列的成员是自洽的；'
          '用于 **2017/人防2013/2023** 等成员属**跨版本参考价**，不得进审定，只能作为换算提示。\n')
rep.write('2. P2/P3 的价来自 sjms 材料价格库，文件名带日期（`价格信息[南昌2011-01].jgs`、`2011年9月`、`2010`、`2011`），'
          '已写进 `来源日期` 列；**2011 年前后的价格信息**，不是当期市场价，同样不得直接当审定价。\n')
rep.write('3. 名称匹配做了两步规范化：去 `A/B/C…` 单/双字母前缀、按 `|` 切掉规格。**没有做任何包含/模糊匹配**；'
          '同名多价、同名多单位一律留待询价。\n')
rep.write('4. 强度等级（C25/C30）替换的价差：只有同族成员**都有价**时才能算价差；'
          '族内缺价的组数见 `material_swap_pool_stat.csv`（`待询价成员 > 0` 的族）。\n')
open(OUT / '报告_材料价恢复.md', 'w', encoding='utf-8').write(rep.getvalue())
print('\n有价 %d / 待询价 %d' % (nprice, n - nprice))
print('来源分布:', {k: v for k, v in stat.items()})
