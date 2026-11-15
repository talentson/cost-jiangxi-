# -*- coding: utf-8 -*-
"""P0-1 MVP 数据底座：sjms 2004/2005/2006 序列（标 sjms2004）+ 广联达索引（标 gld2017/gld2004）
+ 规则文本入库，并跑两条恒等式校验（在 sjms 侧，因为广联达数值层不可读）。

输出：out\jiangxi.sqlite、out\校验报告_MVP.md
"""
import os, csv, sqlite3, io

SJ = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
GLD_IDX = r"D:\dsh\计价软件\out\定额索引_gld两项.csv"
OUT = r"D:\dsh\计价软件\out"
DB = os.path.join(OUT, 'jiangxi.sqlite')

def rows(fn):
    p = os.path.join(SJ, fn)
    with open(p, encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f)
        for r in rd:
            yield r

def fnum(s):
    try:
        return float((s or '').replace(',', '').strip())
    except Exception:
        return None

if os.path.exists(DB):
    os.remove(DB)
conn = sqlite3.connect(DB)
c = conn.cursor()
c.executescript('''
CREATE TABLE norm_sjms(src TEXT, 库 TEXT, 文件 TEXT, 记录号 TEXT, 编号 TEXT, 编号2 TEXT,
  名称 TEXT, 单位 TEXT, 单位系数 TEXT, 基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL,
  其他 REAL, 主材 REAL, 设备 REAL, 工作内容 TEXT, 消耗量合计 TEXT, 与基价差额 TEXT, 消耗量校验 TEXT);
CREATE TABLE norm_index_gld(版本标记 TEXT, 类别 TEXT, 内部ID INTEGER, 编号 TEXT, 名称 TEXT,
  四字节字段 TEXT, 未解值 TEXT, 索引偏移 INTEGER);
CREATE TABLE norm_link(编号 TEXT PRIMARY KEY, sjms_n INTEGER, gld2017_n INTEGER, gld2004_n INTEGER);
CREATE TABLE rule_bq(src TEXT, 库 TEXT, 文件 TEXT, 清单编码 TEXT, 名称 TEXT, 单位 TEXT,
  项目特征 TEXT, 工作内容 TEXT, 工程量计算规则 TEXT, 其他说明 TEXT);
CREATE TABLE rule_norm_help(src TEXT, 库 TEXT, 类型 TEXT, 文件 TEXT, 标题 TEXT,
  计算规则节选 TEXT, 内容 TEXT, 字数 TEXT);
CREATE TABLE rule_norm_note(src TEXT, 库 TEXT, 文件 TEXT, 定额编号 TEXT, 名称 TEXT, 单位 TEXT,
  工作内容 TEXT, 说明及计算规则 TEXT, 依据文件 TEXT, 附注说明 TEXT);
CREATE TABLE consumption_sjms(src TEXT, 库 TEXT, 文件 TEXT, 定额编号 TEXT, 材料编码 TEXT,
  名称 TEXT, 单位 TEXT, 单价 REAL, 数量 REAL, 合价 REAL);
CREATE TABLE price_sjms(src TEXT, 库 TEXT, 文件 TEXT, 材料编码 TEXT, 名称 TEXT, 单位 TEXT, 价格 REAL);
CREATE TABLE check_result(id TEXT, 名称 TEXT, 期望 TEXT, 实测 TEXT, 判定 TEXT, 备注 TEXT);
''')

# 1) 定额库
n1 = 0
buf_rows = []
for r in rows('定额库.csv'):
    buf_rows.append(('sjms2004', r['库'], r['文件'], r['记录号'], r['编号'], r.get('编号2',''),
                     r['名称'], r['单位'], r.get('单位系数',''), fnum(r['基价']), fnum(r['人工费']),
                     fnum(r['材料费']), fnum(r['机械费']), fnum(r.get('其他','')), fnum(r.get('主材','')),
                     fnum(r.get('设备','')), r.get('工作内容',''), r.get('消耗量合计',''),
                     r.get('与基价差额',''), r.get('消耗量校验','')))
    n1 += 1
c.executemany('INSERT INTO norm_sjms VALUES(%s)' % ','.join('?'*20), buf_rows)
print('norm_sjms', n1)

# 2) 广联达索引
n2 = 0
if os.path.exists(GLD_IDX):
    with open(GLD_IDX, encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f)
        buf = [(r['版本标记'], r['类别'], int(r['内部ID']), r['编号'], r['名称'],
                r['4字节字段'], r['未解8字节'], int(r['索引偏移'])) for r in rd]
    c.executemany('INSERT INTO norm_index_gld VALUES(?,?,?,?,?,?,?,?)', buf)
    n2 = len(buf)
print('norm_index_gld', n2)

# 3) 编号关联
from collections import Counter
cs, c17, c04 = Counter(), Counter(), Counter()
for r in c.execute('SELECT 编号 FROM norm_sjms'):
    cs[r[0]] += 1
for r in c.execute("SELECT 版本标记, 编号 FROM norm_index_gld WHERE 类别='子目'"):
    (c17 if r[0] == 'gld2017' else c04)[r[1]] += 1
link = []
for code in set(cs) | set(c17) | set(c04):
    link.append((code, cs.get(code, 0), c17.get(code, 0), c04.get(code, 0)))
c.executemany('INSERT INTO norm_link VALUES(?,?,?,?)', link)
print('norm_link', len(link))

# 4) 规则文本
n3 = n4 = n5 = 0
buf = [('sjms2004', r['库'], r['文件'], r['清单编码'], r['名称'], r['单位'], r['项目特征'],
         r['工作内容'], r['工程量计算规则'], r['其他说明']) for r in rows('清单计算规则.csv')]
c.executemany('INSERT INTO rule_bq VALUES(?,?,?,?,?,?,?,?,?,?)', buf); n3 = len(buf)
buf = [('sjms2004', r['库'], r['类型'], r['文件'], r['标题'], r['计算规则节选'], r['内容'], r['字数'])
       for r in rows('定额计算规则_帮助原文.csv')]
c.executemany('INSERT INTO rule_norm_help VALUES(?,?,?,?,?,?,?,?)', buf); n4 = len(buf)
buf = [('sjms2004', r['库'], r['文件'], r['定额编号'], r['名称'], r['单位'], r['工作内容'],
         r['说明及计算规则'], r['依据文件'], r['附注说明']) for r in rows('定额逐条说明.csv')]
c.executemany('INSERT INTO rule_norm_note VALUES(?,?,?,?,?,?,?,?,?,?)', buf); n5 = len(buf)
print('rule_bq/help/note', n3, n4, n5)

# 5) 消耗量 + 价格
n6 = 0
batch = []
for r in rows('消耗量.csv'):
    batch.append(('sjms2004', r['库'], r['文件'], r['定额编号'], r['材料编码'], r['名称'], r['单位'],
                  fnum(r['单价']), fnum(r['数量']), fnum(r['合价'])))
    n6 += 1
    if len(batch) >= 20000:
        c.executemany('INSERT INTO consumption_sjms VALUES(?,?,?,?,?,?,?,?,?,?)', batch); batch = []
if batch:
    c.executemany('INSERT INTO consumption_sjms VALUES(?,?,?,?,?,?,?,?,?,?)', batch)
n7 = 0
batch = [('sjms2004', r['库'], r['文件'], r['材料编码'], r['名称'], r['单位'], fnum(r['价格']))
         for r in rows('材料价格库.csv')]
for i in range(0, len(batch), 20000):
    c.executemany('INSERT INTO price_sjms VALUES(?,?,?,?,?,?,?)', batch[i:i+20000])
n7 = len(batch)
print('consumption/price', n6, n7)

# 6) 恒等式校验（sjms 侧）
checks = []
# 6.1 消耗量：合价 = 数量 × 单价
tot = ok = skip = 0; worst = []
for qty, price, amt, code, name in c.execute(
        'SELECT 数量, 单价, 合价, 定额编号, 名称 FROM consumption_sjms'):
    if qty is None or price is None or amt is None:
        skip += 1; continue
    tot += 1
    if abs(qty*price - amt) <= max(0.011, abs(amt)*1e-6):
        ok += 1
    elif len(worst) < 5:
        worst.append((code, name, qty, price, amt, qty*price))
checks.append(('E1', '消耗量 合价=数量×单价', '全部', '%d/%d' % (ok, tot),
               'PASS' if tot and ok/tot > 0.999 else 'CHECK', '跳过空值 %d；反例 %s' % (skip, worst[:2])))
# 6.2 定额：基价 = 人工+材料+机械(+其他)
tot2 = ok2 = 0; worst2 = []
for base, r1, r2, r3, other, code in c.execute(
        'SELECT 基价, 人工费, 材料费, 机械费, 其他, 编号 FROM norm_sjms'):
    if None in (base, r1, r2, r3):
        continue
    tot2 += 1
    s = r1 + r2 + r3 + (other or 0)
    if abs(base - s) <= 0.02:
        ok2 += 1
    elif len(worst2) < 5:
        worst2.append((code, base, s))
checks.append(('E2', '定额 基价=人工+材料+机械(+其他)', '全部', '%d/%d (%.2f%%)' % (ok2, tot2, 100.0*ok2/max(1, tot2)),
               'PASS' if tot2 and ok2/tot2 > 0.99 else 'CHECK', '偏差>0.02 反例 %s' % (worst2[:3],)))
# 6.3 编号关联率
g17 = c.execute("SELECT COUNT(*) FROM norm_link WHERE gld2017_n>0").fetchone()[0]
g04 = c.execute("SELECT COUNT(*) FROM norm_link WHERE gld2004_n>0").fetchone()[0]
both = c.execute("SELECT COUNT(*) FROM norm_link WHERE gld2004_n>0 AND sjms_n>0").fetchone()[0]
checks.append(('E3', '编号关联：gld2004 与 sjms 同编号', '统计项', '%d 个编号同时存在（gld2004 共 %d 个）' % (both, g04),
               'INFO', 'gld2017 编号 %d 个；sjms 编号 %d 个' % (g17, c.execute('SELECT COUNT(*) FROM norm_link WHERE sjms_n>0').fetchone()[0])))
c.executemany('INSERT INTO check_result VALUES(?,?,?,?,?,?)', checks)
conn.commit()

try:
    os.remove(os.path.join(OUT, '校验报告_MVP.md'))
except OSError:
    pass
rep = io.StringIO()
rep.write('# P0-1 MVP 数据底座校验报告\n\n数据库：%s\n\n## 1. 入库统计\n\n' % DB)
for t in ('norm_sjms', 'norm_index_gld', 'norm_link', 'rule_bq', 'rule_norm_help',
          'rule_norm_note', 'consumption_sjms', 'price_sjms'):
    rep.write('- %s: %d 行\n' % (t, c.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]))
rep.write('\n全部 sjms 侧表带来源标记 `sjms2004`（神机妙算 2010 的 2004/2005/2006 序列）；'
          '广联达索引表带 `gld2017` / `gld2004`，并保留索引偏移以便回源核对。\n\n## 2. 恒等式校验\n\n')
rep.write('| 编号 | 检查 | 期望 | 实测 | 判定 | 备注 |\n|---|---|---|---|---|---|\n')
for row in checks:
    rep.write('| %s | %s | %s | %s | %s | %s |\n' % row)
rep.write('\n## 3. 说明\n\n'
          '- E1/E2 在 **sjms 数据侧**验证（广联达定额库的基价/单价/含量在加密层，见数据格式说明 §3）；\n'
          '- 广联达 2017 序列与 sjms 几乎无同编号（2017 是新定额），对账只能等加密层或官方导出；\n'
          '- 2004 安装分册与 sjms 同编号率最高（数据格式说明 §10：96.4%），是「sjms 补价」的入口。\n')
open(os.path.join(OUT, '校验报告_MVP.md'), 'w', encoding='utf-8').write(rep.getvalue())
conn.close()
print(rep.getvalue())
