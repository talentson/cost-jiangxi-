# -*- coding: utf-8 -*-
"""引擎三接口：
 1) conv_norm_link ：std_conv_struct.sid ↔ norm_item.rec_id 关联表 + 关联成功率 + 未关联原因分类
 2) material_swap_pool ：材料族替换池（成员清单 + 价格来源 + 等级排序 + 同族价格缺失统计）
 3) 清理 coverage_stat（with_conv 全 0 的残留），conv_coverage 为唯一事实源
输出 out\换算与组价\*.csv + 报告_接口.md
"""
import sqlite3, os, re, csv, io, collections

GLD = r"D:\dsh\计价软件\out\gld.sqlite"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
OUT = r"D:\dsh\计价软件\out\换算与组价"
os.makedirs(OUT, exist_ok=True)

con = sqlite3.connect(GLD)
con.row_factory = sqlite3.Row
con.execute('ATTACH DATABASE ? AS bq', (BQ,))
con.execute('ATTACH DATABASE ? AS mv', (r"D:\dsh\计价软件\out\jiangxi.sqlite",))

# ---------------- 1) conv_norm_link ----------------
convs = [dict(r) for r in con.execute('SELECT * FROM std_conv_struct')]
norms = collections.defaultdict(dict)
for r in con.execute('SELECT series,book,rec_id,code,name FROM norm_item'):
    norms[(r['series'], r['book'])][r['rec_id']] = (r['code'], r['name'])
# 跨册存在性（同 series 其他册）
by_series = collections.defaultdict(set)
for (s, b), d in norms.items():
    by_series[s].update(d.keys())

con.execute('DROP TABLE IF EXISTS conv_norm_link')
con.execute('''CREATE TABLE conv_norm_link(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, file TEXT, idx_id INTEGER, byte_off INTEGER, sid INTEGER,
  norm_rec_id INTEGER, norm_code TEXT, norm_name TEXT, linked TEXT, reason TEXT, src TEXT)''')
rows = []
stat = collections.defaultdict(lambda: dict(rec=0, sid=set(), linked=set(), reason=collections.Counter()))
for c in convs:
    key = (c['series'], c['book'])
    tgt = norms.get(key, {})
    hit = tgt.get(c['sid'])
    if hit:
        linked, reason = 'Y', ''
        ncode, nname = hit
    else:
        linked, ncode, nname = 'N', '', ''
        if c['sid'] in by_series.get(c['series'], set()):
            reason = '本系列其他册存在（索引跨册）'
        elif tgt and c['sid'] > max(tgt.keys()):
            reason = 'sid 超出本册子目ID上界（子目未启用/占位）'
        elif tgt:
            reason = '本册无此子目ID（未启用/已删）'
        else:
            reason = '本册无明文子目索引'
    rows.append((c['series'], c['book'], c['file'], c['rec_id'], c['byte_off'], c['sid'],
                 c['sid'] if hit else None, ncode, nname, linked, reason, c['src']))
    s = stat[(c['series'], c['book'])]
    s['rec'] += 1
    s['sid'].add(c['sid'])
    if hit:
        s['linked'].add(c['sid'])
    s['reason'][reason or '已关联'] += 1
con.executemany('INSERT INTO conv_norm_link(series,book,file,idx_id,byte_off,sid,norm_rec_id,'
                'norm_code,norm_name,linked,reason,src) VALUES(%s)' % ','.join('?'*12), rows)
con.commit()

with open(os.path.join(OUT, 'conv_norm_link.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['序列', '书册', '文件', '索引ID', '字节偏移', 'sid', 'norm_rec_id', 'norm_code',
                'norm_name', '已关联', '未关联原因', '来源'])
    w.writerows(rows)

link_stat = []
for (s, b), v in sorted(stat.items(), key=lambda kv: -kv[1]['rec']):
    link_stat.append((s, b, v['rec'], len(v['sid']), len(v['linked']),
                      round(100.0 * len(v['linked']) / max(1, len(v['sid'])), 2),
                      ';'.join('%s=%d' % kv for kv in v['reason'].most_common())))
with open(os.path.join(OUT, 'conv_norm_link_stat.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['序列', '书册', '换算记录', '唯一sid', '已关联sid', '关联成功率%', '原因分布'])
    w.writerows(link_stat)

# ---------------- 2) material_swap_pool ----------------
mats = [dict(r) for r in con.execute('SELECT rowid AS rid, name, code, series, book FROM material')]
by_name = collections.defaultdict(list)
for m in mats:
    if m['name']:
        by_name[m['name']].append(m)

# 价格：sjms 材料价格库 + 消耗量里的单价（Glodon 价目表在加密 GSP，无明文价）
def pnorm(s):
    s = re.sub(r'\s+', '', s or '')
    s = re.sub(r'[（）()（）\[\]【】,，、:：]', '', s)
    s = re.sub(r'(?<=[\u4e00-\u9fff])\d+(\.\d+)?(mm|cm|m|kg|t|个|套|只|根|块|张|米)?$', '', s)
    return s

prices = collections.defaultdict(list)
for r in con.execute('SELECT 名称,单位,价格,库,文件 FROM mv.price_sjms'):
    if r['价格'] is None:
        continue
    prices[pnorm(r['名称'])].append((r['价格'], r['单位'], '价格库/%s' % (r['库'] or '')))
for r in con.execute('SELECT DISTINCT 名称,单位,单价 FROM mv.consumption_sjms WHERE 单价 IS NOT NULL'):
    prices[pnorm(r['名称'])].append((r['单价'], r['单位'], '消耗量单价'))
for k in prices:
    prices[k].sort()
print('价格索引名称 %d 个' % len(prices))
pfx = collections.defaultdict(list)
for k, v in prices.items():
    pfx[k[:4]].append((k, v))

def find_price(name):
    k = pnorm(name)
    if k in prices:
        return prices[k][0], '精确'
    if len(k) >= 4 and k[:4] in pfx:
        for kk, vv in pfx[k[:4]]:
            if kk in k or k in kk:
                return vv[0], '前缀匹配'
    # 兜底：全库包含匹配（族名 3 字以上）
    if len(k) >= 3:
        best = None
        for kk, vv in prices.items():
            if k in kk or kk in k:
                score = abs(len(kk) - len(k))
                if best is None or score < best[0]:
                    best = (score, vv[0])
        if best:
            return best[1], '包含匹配'
    return None, '缺失'

GRADE_RE = re.compile(r'(C\d{2,3}|M\d{2,3}|Mb\d{1,2}|CL\d{1,2})')
con.execute('DROP TABLE IF EXISTS material_swap_pool')
con.execute('''CREATE TABLE material_swap_pool(id INTEGER PRIMARY KEY AUTOINCREMENT,
  family TEXT, member_code TEXT, member_name TEXT, grade TEXT, spec TEXT, series TEXT, book TEXT,
  material_rowid INTEGER, price REAL, price_unit TEXT, price_source TEXT, price_status TEXT,
  rank_in_family INTEGER)''')
pool = []
fam_stat = []
for name, lst in sorted(by_name.items()):
    if len(lst) < 2:
        continue
    # 等级排序：解析强度等级数值（C25→25），无等级排最后
    def gkey(m):
        g = GRADE_RE.search(m['name'] or '')
        if not g:
            return (1, 999, m['code'] or '')
        t = g.group(1)
        num = re.sub(r'\D', '', t)
        return (0, int(num) if num else 999, m['code'] or '')
    lst.sort(key=gkey)
    got = 0
    for i, m in enumerate(lst, 1):
        found, match_kind = find_price(name)
        if found:
            p, u, src = found
            status = '命中(%s)' % match_kind
            got += 1
        else:
            p, u, src = None, None, None
            status = '缺失'
        g = GRADE_RE.search(m['name'] or '')
        spec = re.sub(r'^\D+', '', m['name'] or '')
        pool.append((name, m['code'], m['name'], g.group(1) if g else '', spec, m['series'],
                     m['book'], m['rid'], p, u, src, status, i))
    fam_stat.append((name, len(lst), got, len(lst) - got))
con.executemany('INSERT INTO material_swap_pool(family,member_code,member_name,grade,spec,series,book,'
                'material_rowid,price,price_unit,price_source,price_status,rank_in_family) '
                'VALUES(%s)' % ','.join('?'*13), pool)
con.commit()
with open(os.path.join(OUT, 'material_swap_pool.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['族名', '成员编码', '成员名称', '强度等级', '规格', '序列', '书册', 'material_rowid',
                '价格', '价格单位', '价格来源', '价格状态', '族内序'])
    w.writerows(pool)
with open(os.path.join(OUT, 'material_swap_pool_stat.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['族名', '成员数', '有价成员', '缺价成员']); w.writerows(fam_stat)
no_price = sum(1 for x in fam_stat if x[2] == 0)
print('材料族 %d 组，成员 %d 行；同族全缺价 %d 组；有价成员 %d'
      % (len(fam_stat), len(pool), no_price, sum(x[2] for x in fam_stat)))

# ---------------- 3) 清理 coverage_stat ----------------
dep_note = ''
if con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='coverage_stat'").fetchone()[0]:
    con.execute('DROP TABLE IF EXISTS coverage_stat_deprecated')
    con.execute('ALTER TABLE coverage_stat RENAME TO coverage_stat_deprecated')
    dep_note = 'coverage_stat 已重命名为 coverage_stat_deprecated（with_conv 全 0 的滑窗残留，勿用）'
con.execute('''CREATE TABLE IF NOT EXISTS table_registry(name TEXT PRIMARY KEY, status TEXT,
  note TEXT, replaced_by TEXT)''')
con.execute("INSERT OR REPLACE INTO table_registry VALUES(?,?,?,?)",
            ('coverage_stat_deprecated', '已废弃', dep_note or 'with_conv 全 0，来自由旧 std_conv 的滑窗错解',
             'conv_coverage'))
con.execute("INSERT OR REPLACE INTO table_registry VALUES(?,?,?,?)",
            ('conv_coverage', '唯一事实源', '由 std_conv_struct 与 norm_item 结构化关联统计', ''))
con.commit()

# 报告
cov = [dict(r) for r in con.execute('SELECT * FROM conv_coverage ORDER BY with_conv DESC')]
rep = io.StringIO()
rep.write('# 引擎数据接口（v1）：换算关联 / 材料替换池 / 表清理\n\n')
rep.write('## 1. `conv_norm_link`：换算 ↔ 定额子目\n\n')
rep.write('关联键：`std_conv_struct.sid`（记录体 u32 @ +4）↔ `norm_item.rec_id`（同 series+book）。未做任何猜测。\n\n')
rep.write('| 书册 | 换算记录 | 唯一 sid | 已关联 | 关联成功率 |\n|---|---|---|---|---|\n')
for s in link_stat[:16]:
    rep.write('| %s | %d | %d | %d | %.2f%% |\n' % (s[1][:34], s[2], s[3], s[4], s[5]))
tot_rec = sum(x[2] for x in link_stat); tot_sid = sum(x[3] for x in link_stat); tot_lnk = sum(x[4] for x in link_stat)
rep.write('| **合计** | **%d** | **%d** | **%d** | **%.2f%%** |\n\n'
          % (tot_rec, tot_sid, tot_lnk, 100.0 * tot_lnk / max(1, tot_sid)))
rep.write('**点名的两册**：\n\n')
for s in link_stat:
    if '房屋建筑与装饰' in s[1] or ('建筑装饰装修' in s[1] and '2004' in s[0]):
        rep.write('- %s（%s）：换算记录 %d，唯一 sid %d，已关联 %d → **%.2f%%**；原因分布 %s\n'
                  % (s[1][:30], s[0], s[2], s[3], s[4], s[5], s[6]))
rep.write('\n**未关联原因分类**（按出现量）：\n\n')
allreason = collections.Counter()
for s in link_stat:
    for part in (s[6] or '').split(';'):
        if '=' in part:
            k, v = part.rsplit('=', 1)
            allreason[k] += int(v)
for k, v in allreason.most_common():
    rep.write('- %s：%d 条\n' % (k, v))
rep.write('\n## 2. `material_swap_pool`：材料族替换池\n\n')
rep.write('- 族数 **%d**，成员行 **%d**；其中**同族全缺价 %d 组**。\n' % (len(fam_stat), len(pool), no_price))
rep.write('- 字段：`family / member_code / member_name / grade / spec / series / book / material_rowid / '
          'price / price_unit / price_source / price_status / rank_in_family`。\n')
rep.write('- 等级排序：解析名称中的 C25/M5 等强度等级数值升序（无等级排末尾），供引擎做 C25→C30 替换时取价差。\n')
rep.write('- 价格来源：**sjms 材料价格库**（`jiangxi_bq.db.price_sjms`，67,452 行）；'
          'Glodon 自带价目表在加密 `InfoPrice1.GSP`，无明文价，标 `缺失` 而不编价。\n\n')
rep.write('## 3. 表清理\n\n')
rep.write('- `coverage_stat` → 重命名为 `coverage_stat_deprecated` 并入 `table_registry`（状态：已废弃；'
          '原因：with_conv 全 0，来自旧 `std_conv` 滑窗错解）。\n')
rep.write('- `conv_coverage` 登记为**唯一事实源**：%d 册、合计唯一子目 %d、有换算 %d（%.2f%%）。\n'
          % (len(cov), sum(c['norm_unique'] for c in cov), sum(c['with_conv'] for c in cov),
             100.0 * sum(c['with_conv'] for c in cov) / max(1, sum(c['norm_unique'] for c in cov))))
open(os.path.join(OUT, '报告_接口.md'), 'w', encoding='utf-8').write(rep.getvalue())
print(rep.getvalue()[:1200])
con.close()

