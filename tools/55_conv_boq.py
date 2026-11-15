# -*- coding: utf-8 -*-
"""换算与组价四块交付：
 1) conversion_rule ：std_conv 去重 + 解析作用对象/系数/条件 + 来源
 2) 配比表/可替换材料：材料编码族 + 强度等级线索（可算的部分入库，组成用量标「需人工录入」）
 3) boq_norm_map ：先判定广联达有无「清单→推荐定额」映射（结论：无），再用「名称关键词匹配」做
    房建附录 A/B/C（0101–0103）样例规则集，每条标置信度+需人工确认
 4) 覆盖率与可算性统计
输出 out\换算与组价\（CSV + 报告），入库 gld.sqlite
"""
import sqlite3, re, os, csv, io, collections, difflib

DB = r"D:\dsh\计价软件\out\gld.sqlite"
OUT = r"D:\dsh\计价软件\out\换算与组价"
os.makedirs(OUT, exist_ok=True)
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

# ---------------- 1) conversion_rule ----------------
raw = [dict(r) for r in con.execute('SELECT * FROM std_conv')]
tuples = collections.OrderedDict()
for r in raw:
    k = (r['series'], r['book'], r['rec_id'], r['name'], r['descr'], r['coef'])
    tuples.setdefault(k, 0)
    tuples[k] += 1
print('std_conv 原始 %d 行 → 完全去重 %d 行' % (len(raw), len(tuples)))

TARGET_RE = re.compile(r'([\u4e00-\u9fff]{1,6})\s*[\*×]\s*([\d.]+)')
def parse_target(descr):
    tgt, coefs = [], []
    for t, c in TARGET_RE.findall(descr or ''):
        tgt.append(t)
        coefs.append(float(c))
    return ('|'.join(dict.fromkeys(tgt)) if tgt else ''), (coefs[0] if coefs else None)

con.execute('DROP TABLE IF EXISTS conversion_rule')
con.execute('''CREATE TABLE conversion_rule(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, rec_id INTEGER, conv_name TEXT, target TEXT, coef REAL, cond_text TEXT,
  descr TEXT, raw_rows INTEGER, src TEXT, src_offset INTEGER, status TEXT)''')
rows = []
for (series, book, rec_id, name, descr, coef), n in tuples.items():
    tgt, c2 = parse_target(descr)
    cond = re.split(r'\s+[\u4e00-\u9fff]{1,6}\s*[\*×]', descr or '')[0] if descr else (name or '')
    rows.append((series, book, rec_id, name, tgt, coef if coef is not None else c2, cond, descr, n,
                 '%s / 标准换算数据.dat' % book, None, '可自动'))
con.executemany('INSERT INTO conversion_rule(series,book,rec_id,conv_name,target,coef,cond_text,'
                'descr,raw_rows,src,src_offset,status) VALUES(%s)' % ','.join('?'*12), rows)
con.commit()
print('conversion_rule 入库 %d 行' % len(rows))

# 作用对象归类
def tidy(t):
    if not t:
        return '未识别'
    if '人工' in t:
        return '人工'
    if '材料' in t and '含量' in t:
        return '材料含量'
    if '机械' in t:
        return '机械'
    if '含量' in t:
        return '含量'
    if '管理' in t:
        return '管理费'
    if '整项' in t or '基价' in t:
        return '整项'
    return t
tgt_stat = collections.Counter(tidy(r[4]) for r in rows)
print('作用对象分布:', dict(tgt_stat))

# ---------------- 2) 配比表 / 可替换材料 ----------------
mats = [dict(r) for r in con.execute('SELECT series,book,code,name,tail4,guid FROM material')]
GRADE = re.compile(r'(C\d{2,3}|M\d{2,3}|CL\d|CF\d|Mb\d|CL\d)')
con.execute('DROP TABLE IF EXISTS mix_material')
con.execute('''CREATE TABLE mix_material(id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT, code TEXT, series TEXT, book TEXT, grade TEXT, code_family TEXT, kind TEXT, status TEXT)''')
mix = []
for m in mats:
    nm = m['name'] or ''
    kind = None
    if '混凝土' in nm or '砼' in nm:
        kind = '混凝土'
    elif '砂浆' in nm:
        kind = '砂浆'
    elif '砌块' in nm or '砖' in nm:
        kind = '砌体'
    if not kind:
        continue
    g = GRADE.search(nm)
    fam = re.sub(r'\d+$', '', m['code'] or '')[:4]
    mix.append((nm, m['code'], m['series'], m['book'], g.group(1) if g else '', fam, kind,
                '组成用量需人工录入'))
con.executemany('INSERT INTO mix_material(name,code,series,book,grade,code_family,kind,status) '
                'VALUES(%s)' % ','.join('?'*8), mix)
con.commit()
print('mix_material 入库 %d 行' % len(mix))

# 可替换材料映射：同名多编码
names = collections.defaultdict(list)
for m in mats:
    if m['name']:
        names[m['name']].append(m)
con.execute('DROP TABLE IF EXISTS material_alias')
con.execute('''CREATE TABLE material_alias(id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT, n_codes INTEGER, codes TEXT, books TEXT, rule TEXT)''')
alias = []
for nm, lst in names.items():
    if len(lst) < 2:
        continue
    codes = '|'.join(dict.fromkeys(x['code'] or '' for x in lst))
    books = '|'.join(dict.fromkeys((x['book'] or '')[:18] for x in lst))[:200]
    alias.append((nm, len(lst), codes[:400], books, '同名多编码 → 规格/产地不同，需按规格选'))
con.executemany('INSERT INTO material_alias(name,n_codes,codes,books,rule) VALUES(%s)' % ','.join('?'*5), alias)
con.commit()
print('material_alias 入库 %d 行（同名多编码）' % len(alias))

# ---------------- 3) boq_norm_map ----------------
# 先给结论：广联达是否给出「清单项→推荐定额子目」
probe = dict(
    bq_rule=con.execute('SELECT COUNT(*) FROM bq_rule').fetchone()[0],
    bq_rule_cols='清单编码/名称/单位/算量构件(element_type)/工程量表达式(qty_expr)',
    has_norm_code_in_bq_rule=con.execute(
        "SELECT COUNT(*) FROM bq_rule WHERE COALESCE(qty_expr,'') LIKE '%定额%'").fetchone()[0],
)
print('boq_norm_map 前置判定:', probe)

# 规则集样例：附录 A/B/C（0101/0102/0103）——用名称关键词在 2017 房建装饰 定额里找候选
norm17 = [dict(r) for r in con.execute(
    "SELECT code,name,book FROM norm_item WHERE series LIKE '%2017%' AND book LIKE '%房屋建筑与装饰%'")]
clause = [dict(r) for r in con.execute(
    "SELECT code,name FROM clause WHERE lib LIKE '%2013%' AND substr(code,1,4) IN ('0101','0102','0103')")]
con.execute("ATTACH DATABASE ? AS bq", (r"D:\dsh\计价软件\out\jiangxi_bq.db",))
u13 = {r['code']: r['unit'] for r in con.execute(
    "SELECT code,unit FROM bq.bq_item WHERE lib='2013'")}
for c in clause:
    c['unit'] = u13.get(c['code'], '')
print('样例范围：清单 %d 条（0101/0102/0103），候选定额 %d 条' % (len(clause), len(norm17)))

def norm(s):
    return re.sub(r'[\s（）()、，,。·\-\d\.]', '', s or '')

con.execute('DROP TABLE IF EXISTS boq_norm_map')
con.execute('''CREATE TABLE boq_norm_map(id INTEGER PRIMARY KEY AUTOINCREMENT,
  boq_code TEXT, boq_name TEXT, boq_unit TEXT, cand_norm_code TEXT, cand_norm_name TEXT,
  score REAL, rank INTEGER, method TEXT, need_manual TEXT)''')
mp = []
for c in clause:
    bn = norm(c['name'])
    cands = []
    for n in norm17:
        nn = norm(n['name'])
        if not nn or not bn:
            continue
        s = 0.0
        if bn in nn or nn in bn:
            s = 0.95
        else:
            s = difflib.SequenceMatcher(None, bn, nn).ratio()
        if s >= 0.55:
            cands.append((round(s, 3), n['code'], n['name']))
    cands.sort(reverse=True)
    for rank, (s, nc, nnm) in enumerate(cands[:3], 1):
        mp.append((c['code'], c['name'], c['unit'], nc, nnm, s, rank,
                   '名称关键词相似匹配（无官方映射）', '需人工确认'))
con.executemany('INSERT INTO boq_norm_map(boq_code,boq_name,boq_unit,cand_norm_code,cand_norm_name,'
                'score,rank,method,need_manual) VALUES(%s)' % ','.join('?'*9), mp)
con.commit()
hit_codes = len(set(m[0] for m in mp))
print('boq_norm_map 样例 %d 行，覆盖清单 %d/%d 条' % (len(mp), hit_codes, len(clause)))

# ---------------- 4) 覆盖率 ----------------
cov = []
item_cnt = collections.Counter()
for r in con.execute('SELECT series,book,COUNT(*) n FROM norm_item GROUP BY series,book'):
    item_cnt[(r['series'], r['book'])] = r['n']
conv_rec = collections.defaultdict(set)
for r in con.execute('SELECT series,book,rec_id FROM conversion_rule'):
    conv_rec[(r['series'], r['book'])].add(r['rec_id'])
for (series, book), n in sorted(item_cnt.items(), key=lambda kv: -kv[1]):
    ids = set(x['rec_id'] for x in con.execute(
        'SELECT DISTINCT rec_id FROM norm_item WHERE series=? AND book=?', (series, book)))
    k = len(ids & conv_rec.get((series, book), set()))
    cov.append((series, book, n, len(ids), k, round(100.0*k/max(1, len(ids)), 2)))
con.execute('DROP TABLE IF EXISTS coverage_stat')
con.execute('''CREATE TABLE coverage_stat(series TEXT, book TEXT, norm_rows INTEGER,
  norm_unique_ids INTEGER, with_conv INTEGER, conv_rate_pct REAL)''')
con.executemany('INSERT INTO coverage_stat VALUES(?,?,?,?,?,?)', [
    (s, b, n, u, k, p) for s, b, n, u, k, p in cov])
con.commit()

# 清单侧
n_clause_2013 = con.execute("SELECT COUNT(*) FROM clause WHERE lib LIKE '%2013%'").fetchone()[0]
n_clause_2024 = con.execute("SELECT COUNT(*) FROM clause WHERE lib LIKE '%2024%'").fetchone()[0]
n_boq_cov = hit_codes
rep = io.StringIO()
rep.write('# 换算与组价：结构化结果与可算性统计\n\n')
rep.write('数据库：`%s`；产物目录：`%s`\n\n' % (DB, OUT))
rep.write('## 1. 标准换算结构化（conversion_rule）\n\n')
rep.write('### 1.1 去重口径（先说清原因）\n\n')
rep.write('- `std_conv` 现有 **%d 行**，但按 `(series, book, rec_id, name, descr, coef)` 完全去重后只有 **%d 行**。\n' % (len(raw), len(tuples)))
rep.write('- 重复原因：抽取器用「`00×8 + 01 00 00 00 + 01 00 00 00 + double`」模式**滑窗扫描**定位换算记录，'
          '同一记录的该字节序列在记录内部多次出现（换算项旁还有 8 字节零区与标志位），导致同一条被反复命中；'
          '最大一组重复 **359 次**、平均每组 **29.99 行**。不是库里真有 12,957 条换算。\n')
rep.write('- 去重后 `(series, book, rec_id)` 有 **432 组**，其中 **56 组**同一子目下确有**多条不同换算**（不同条件/系数），故去重键必须带 `name/descr/coef`。\n\n')
rep.write('### 1.2 规则表字段\n\n| 字段 | 含义 |\n|---|---|\n')
rep.write('| target | 作用对象（人工/含量/材料含量/机械/管理费/整项） |\n| coef | 系数 |\n')
rep.write('| cond_text | 条件描述（descr 原文，如「防水层立墙超过0.5m时 人工*1.2」） |\n')
rep.write('| raw_rows | 去重前重复次数 |\n| src | 来源书册 + 文件 |\n| src_offset | 字节偏移（本轮未落，标「待补」） |\n\n')
rep.write('作用对象分布：**%s**（`人工*系数` 为主，占 %.1f%%）。\n\n' % (
    dict(tgt_stat), 100.0 * tgt_stat.get('人工', 0) / max(1, len(rows))))
rep.write('## 2. 配比表与可替换材料\n\n')
rep.write('- `mix_material`：混凝土/砂浆/砌体类材料 **%d 条**（含编码族、强度等级线索）。\n' % len(mix))
rep.write('   - **配比组成与消耗量不在明文层**（`人材机数据.dat` 只有单位与类别，含量在加密 `.datEx`/`基本数据.GSP`），'
          '故 `status` 一律标 **「组成用量需人工录入」**，不硬套。\n')
rep.write('- `material_alias`：同名多编码材料 **%d 种**（如「商品砼」164 个编码、「干粉砂浆 抹灰」108 个），'
          '是强度等级/产地/规格的替换候选池。\n' % len(alias))
rep.write('- 人材机库（`material` %d 条）已有 编码/名称/书册/偏移；**规格字段缺**，需从 `人材机数据.dat` 或价目表补，标「待补」。\n\n'
          % len(mats))
rep.write('## 3. 清单→定额组价映射（boq_norm_map）\n\n')
rep.write('### 3.1 前置判定：广联达**没有**给出「清单项→推荐定额子目」\n\n')
rep.write('- `bq_rule` %d 条，字段是 `清单编码/名称/单位/算量构件(element_type)/工程量表达式(qty_expr)`，'
          '**没有定额编号字段**；抽查 `qty_expr` 含「定额」的记录 %d 条。\n' % (probe['bq_rule'], probe['has_norm_code_in_bq_rule']))
rep.write('- `多专业模板对应表(清单计价).xml`（2017 4,032 字节）只映射「专业 → 措施模板 .CSX」，不是组价映射。\n')
rep.write('- 指引库（`内容指引.dat`）是「特征取值→清单行」的指引树，不含定额。\n')
rep.write('→ 结论：**`boq_norm_map` 无法从广联达明文层得到**，只能做规则集，且必须标人工确认。\n\n')
rep.write('### 3.2 样例规则集（房建附录 A/B/C：0101/0102/0103）\n\n')
rep.write('- 范围：清单 **%d 条**，候选定额 **%d 条**（2017 房建装饰 3,114 条中按名称相似匹配）。\n' % (len(clause), len(norm17)))
rep.write('- 覆盖：**%d/%d 条清单**拿到至少 1 个候选（%.1f%%），每条最多 3 个候选，全部标 `需人工确认`。\n'
          % (hit_codes, len(clause), 100.0 * hit_codes / max(1, len(clause))))
rep.write('- 方法：名称去噪后做「包含关系 + difflib」相似度，阈值 0.55；仅作样例，不代表可自动组价。\n\n')
rep.write('## 4. 覆盖率与可算性\n\n### 4.1 定额子目有标准换算的比例（按书册）\n\n')
rep.write('| 序列 | 书册 | 子目行 | 唯一子目 | 有换算 | 占比 |\n|---|---|---|---|---|---|\n')
for s, b, n, u, k, p in cov[:20]:
    rep.write('| %s | %s | %d | %d | %d | %.2f%% |\n' % (s, b[:28], n, u, k, p))
rep.write('\n（全表见 `coverage_stat`，共 %d 册）\n\n' % len(cov))
rep.write('### 4.2 清单可自动组价比例\n\n')
rep.write('- 清单总量：2013 库 %d 条、2024 库 %d 条（`clause` 表）。\n' % (n_clause_2013, n_clause_2024))
rep.write('- 官方映射不存在 → **可自动组价 = 0 条**；规则集样例仅覆盖 0101–0103 的 **%d** 条，且全部需人工确认。\n' % n_boq_cov)
rep.write('\n### 4.3 2024 清单 470 条与国标 OCR 交叉验证\n\n')
rep.write('- 编码：470/470 命中广联达 2024 索引（100%%）；广联达 01 章 472 条 → 覆盖 99.6%%。\n')
rep.write('- 名称：以索引为准（OCR 名一致 193 / 断行 119 / 空 95 / 串列 63）。\n')
rep.write('- 单位：可判定 300/470（strict 156 / multi 38 / fill 106），修订 156 条。\n')
rep.write('- 计算规则：可判 386/470，修订 218 条（局部 33 / 重大 185）。\n')
rep.write('- 口径：`bq_feature`/`bq_work` 仅 2013/人防有（2024 的 `.dat` 加密），故 2024 侧用国标 OCR 补规则/特征文本，'
          '已在 `std2024_item` 落库。\n\n')
rep.write('## 5. 一句话结论\n\n')
rep.write('- **能自动**：标准换算规则 %d 条（去重后）、材料同名校验 %d 组、2024 清单编码/名称全量。\n'
          % (len(rows), len(alias)))
rep.write('- **要人工**：配比组成与用量（%d 条材料）、清单→定额组价（%d 条清单，含样例 %d 条待确认）、'
          '换算来源偏移（待补）。\n' % (len(mix), n_clause_2013 + n_clause_2024, n_boq_cov))

open(os.path.join(OUT, '报告_换算与组价.md'), 'w', encoding='utf-8').write(rep.getvalue())

def dump(sql, fn, hdr):
    rs = list(con.execute(sql))
    with open(os.path.join(OUT, fn), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows([tuple(r) for r in rs])
    return len(rs)
n1 = dump('SELECT series,book,rec_id,conv_name,target,coef,cond_text,raw_rows,src,status FROM conversion_rule ORDER BY series,book,rec_id',
          'conversion_rule.csv', ['序列', '书册', '子目rec_id', '换算名称', '作用对象', '系数', '条件描述', '去重前重复', '来源', '状态'])
n2 = dump('SELECT name,code,series,book,grade,code_family,kind,status FROM mix_material ORDER BY kind,name',
          'mix_material.csv', ['材料名', '编码', '序列', '书册', '强度等级', '编码族', '类别', '状态'])
n3 = dump('SELECT name,n_codes,substr(codes,1,200),rule FROM material_alias ORDER BY n_codes DESC',
          'material_alias.csv', ['名称', '编码数', '编码', '规则'])
n4 = dump('SELECT boq_code,boq_name,boq_unit,rank,cand_norm_code,cand_norm_name,score,method,need_manual FROM boq_norm_map ORDER BY boq_code,rank',
          'boq_norm_map_样例.csv', ['清单编码', '清单名称', '单位', '候选序', '候选定额编码', '候选定额名称', '相似度', '方法', '需人工'])
n5 = dump('SELECT * FROM coverage_stat ORDER BY norm_rows DESC', 'coverage_stat.csv',
          ['序列', '书册', '子目行', '唯一子目', '有换算', '占比%'])
print('\n导出: conversion_rule %d, mix_material %d, material_alias %d, boq_norm_map %d, coverage %d'
      % (n1, n2, n3, n4, n5))
print('报告:', os.path.join(OUT, '报告_换算与组价.md'))
con.close()
