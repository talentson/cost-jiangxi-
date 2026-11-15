# -*- coding: utf-8 -*-
"""P0-3 交付：清单库(2013/2024/人防2015) + 报表模板索引 → SQLite + CSV + 校验报告。

数据流：
  清单索引.Index  (序号/编码/名称/未解8字节)         -> t_bq_index
  清单数据.dat    (单位/计算规则/特征/工作内容)      -> t_bq_item / t_bq_feature / t_bq_work
  两者按序号顺序合并（2013/人防），2024 的 .dat 为加密容器，仅入库索引层
校验：
  C1 索引条数 == 校验.html「清单」数
  C2 .dat 条数 == 校验.html「清单」数
  C3 工作内容条数 == 校验.html「规则数量」
  C4 索引/.dat 均完整消费到 EOF（无残字节）
  C5 编码章(前4位) → 取费专业 唯一映射（错位检验：全体 + ±1 位移对照）
  C6 与 sjms 2008 清单库同编号对账（仅统计，版本不同故不作硬判据）
"""
import os, struct, csv, io, json, sqlite3, collections

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\清单库"
OUT = r"D:\dsh\计价软件\out"
DB = os.path.join(OUT, 'jiangxi_bq.db')
SJMS = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\清单库.csv"
RPT_XML = os.path.join(OUT, 'rpt_xml')
REPORT_ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\报表"

SETS = [
    ('2013', r"工程量清单项目计量规范(2013-江西)", 3926, 14415, 9),
    ('2024', r"工程量清单项目计量标准(2024-江西)", 4207, 13722, 9),
    ('人防2015', r"人民防空工程工程量清单计价规范(2015-江西)", 1019, 3089, 3),
]

# ---------- 解析 ----------
def parse_index(path):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []
    while pos + 5 <= n:
        seq = struct.unpack_from('<I', d, pos)[0]; p = pos + 4
        l1 = d[p]; code = d[p+1:p+1+l1]; q = p + 1 + l1
        l2 = d[q]; name = d[q+1:q+1+l2]; r = q + 1 + l2
        b1 = d[r:r+2]; b2 = d[r+2:r+4]; l3 = d[r+4]; b64 = d[r+5:r+5+l3]
        if l3 != 12 or r + 17 > n:
            break
        recs.append(dict(seq=seq, idx_off=pos, code=code.decode('gbk'), name=name.decode('gbk'),
                         b1=b1.hex(), b2=b2.hex(), b64=b64.decode('ascii')))
        pos = r + 5 + l3
    return recs, pos, n

def parse_dat(path):
    d = open(path, 'rb').read(); n = len(d); pos = 0; recs = []
    while pos < n:
        start = pos
        ulen = d[pos]; pos += 1
        unit = d[pos:pos+ulen].decode('gbk'); pos += ulen
        rlen = struct.unpack_from('<I', d, pos)[0]; pos += 4
        rule = d[pos:pos+rlen].decode('gbk'); pos += rlen
        a, b = struct.unpack_from('<HI', d, pos); pos += 6
        nf = struct.unpack_from('<I', d, pos)[0]; pos += 4
        feats = []
        for _ in range(nf):
            fid = struct.unpack_from('<I', d, pos)[0]; pos += 4
            fl = d[pos]; pos += 1
            ft = d[pos:pos+fl].decode('gbk'); pos += fl
            flag = d[pos]; pos += 1
            rel = struct.unpack_from('<I', d, pos)[0]; pos += 4
            feats.append((fid, ft, flag, rel))
        nw = struct.unpack_from('<I', d, pos)[0]; pos += 4
        works = []
        for _ in range(nw):
            wid = struct.unpack_from('<I', d, pos)[0]; pos += 4
            wl = struct.unpack_from('<I', d, pos)[0]; pos += 4
            wt = d[pos:pos+wl].decode('gbk'); pos += wl
            works.append((wid, wt))
        recs.append(dict(dat_off=start, unit=unit, rule=rule, a=a, b=b, feats=feats, works=works))
    return recs, pos, n

def parse_checks(path):
    """从 校验.html 抽 库ID/清单数/专业数/工程内容数/指引库（先去标签，取标签行的下一个非空行）。
    注意：广联达把「工作内容条数」写作「工程内容」，实测 2013=14415 与 .dat 完全一致。
    """
    b = open(path, 'rb').read().decode('gbk', 'replace')
    import re
    plain = re.sub(r'<[^>]+>', '\n', b)
    lines = [x.strip() for x in plain.split('\n') if x.strip()]
    out = {}
    for i, ln in enumerate(lines):
        for label in ('清单库ID', '库名称', '清单', '专业数量', '工程内容',
                      '取费专业', '指引库', '是否有计算规则'):
            if ln == label and i + 1 < len(lines):
                out.setdefault(label, lines[i+1])
    out['规则数量'] = out.get('工程内容')      # 语义等价：工作内容条目
    return out

# ---------- 建库 ----------
if os.path.exists(DB):
    os.remove(DB)
conn = sqlite3.connect(DB)
c = conn.cursor()
c.executescript('''
CREATE TABLE lib_meta(lib TEXT PRIMARY KEY, dir TEXT, lib_id TEXT, item_count INTEGER,
  trade_count INTEGER, rule_count INTEGER, has_rule TEXT, fee_trade TEXT, guide TEXT,
  src_index TEXT, src_dat TEXT);
CREATE TABLE bq_index(lib TEXT, seq INTEGER, idx_off INTEGER, code TEXT, name TEXT,
  b1 TEXT, b2 TEXT, val_b64 TEXT, PRIMARY KEY(lib, seq));
CREATE TABLE bq_item(lib TEXT, seq INTEGER, code TEXT, name TEXT, unit TEXT, rule TEXT,
  fee_trade INTEGER, dat_off INTEGER, PRIMARY KEY(lib, seq));
CREATE TABLE bq_feature(lib TEXT, seq INTEGER, feat_id INTEGER, feat_name TEXT,
  flag INTEGER, rel INTEGER);
CREATE TABLE bq_work(lib TEXT, seq INTEGER, work_id INTEGER, work_text TEXT);
CREATE TABLE rpt_template(rel_path TEXT PRIMARY KEY, meta_name TEXT, version TEXT,
  detail_cols INTEGER, detail_rows INTEGER, page_cols INTEGER, page_rows INTEGER,
  cell_count INTEGER, xml_path TEXT);
CREATE TABLE check_result(check_id TEXT, name TEXT, expected TEXT, actual TEXT, verdict TEXT, note TEXT);
''')

checks = []
sj = {}
with open(SJMS, encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        sj.setdefault(row['清单编码'], (row['名称'], row['单位']))

summary = {}
for lib, rel, exp_items, exp_rules, exp_trade in SETS:
    d = os.path.join(ROOT, rel)
    idx, iend, isz = parse_index(os.path.join(d, '数据', '清单索引.Index'))
    chk = parse_checks(os.path.join(d, '数据', '校验.html'))
    dat = None; dats = (None, None)
    if lib != '2024':
        dat, dpos, dsz = parse_dat(os.path.join(d, '数据', '清单数据.dat'))
        dats = (dpos, dsz)
    c.execute('INSERT INTO lib_meta VALUES(?,?,?,?,?,?,?,?,?,?,?)',
              (lib, rel, chk.get('清单库ID'), len(idx), int(chk.get('专业数量') or exp_trade),
               sum(len(x['works']) for x in dat) if dat else None,
               chk.get('是否含计算规则'), chk.get('取费专业'), chk.get('指引库'),
               os.path.join(d, '数据', '清单索引.Index'),
               os.path.join(d, '数据', '清单数据.dat') if dat is not None else None))
    for r in idx:
        c.execute('INSERT INTO bq_index VALUES(?,?,?,?,?,?,?,?)',
                  (lib, r['seq'], r['idx_off'], r['code'], r['name'], r['b1'], r['b2'], r['b64']))
    if dat:
        for r, x in zip(idx, dat):
            c.execute('INSERT INTO bq_item VALUES(?,?,?,?,?,?,?,?)',
                      (lib, r['seq'], r['code'], r['name'], x['unit'], x['rule'], x['b'], x['dat_off']))
            for fid, ft, flag, rel2 in x['feats']:
                c.execute('INSERT INTO bq_feature VALUES(?,?,?,?,?,?)', (lib, r['seq'], fid, ft, flag, rel2))
            for wid, wt in x['works']:
                c.execute('INSERT INTO bq_work VALUES(?,?,?,?)', (lib, r['seq'], wid, wt))
    summary[lib] = dict(索引=len(idx), dat=(len(dat) if dat else None), 索引EOF=(iend == isz),
                        datEOF=(dats[0] == dats[1] if dat else None), 校验html=chk)

    # C1/C2/C3/C4
    checks.append(('C1', lib + ' 索引条数=校验html清单数', str(exp_items), str(len(idx)),
                   'PASS' if len(idx) == exp_items else 'FAIL', ''))
    if dat:
        checks.append(('C2', lib + ' .dat条数=校验html清单数', str(exp_items), str(len(dat)),
                       'PASS' if len(dat) == exp_items else 'FAIL', ''))
        wc = sum(len(x['works']) for x in dat)
        checks.append(('C3', lib + ' 工作内容条数=校验html规则数量', str(exp_rules), str(wc),
                       'PASS' if wc == exp_rules else 'FAIL', ''))
        checks.append(('C4', lib + ' .dat 完整消费到EOF', 'True', str(dats[0] == dats[1]),
                       'PASS' if dats[0] == dats[1] else 'FAIL', '末位=%d/%d' % dats))
        # C5 章→取费专业唯一性（含位移对照）
        def mixed_count(pairs):
            tab = collections.defaultdict(set)
            for code, b in pairs:
                tab[code[:4]].add(b)
            return sum(1 for v in tab.values() if len(v) > 1), len(tab)
        pairs = [(r['code'], x['b']) for r, x in zip(idx, dat)]
        m0, n0 = mixed_count(pairs)
        m1, _ = mixed_count([(r['code'], x['b']) for r, x in zip(idx[1:], dat[:-1])])
        checks.append(('C5', lib + ' 编码章→取费专业唯一(0=全一致)', '0 多专业章', '%d 多专业章 / %d 章' % (m0, n0),
                       'PASS' if m0 == 0 else 'FAIL', '±1位移对照: %d 多专业章（应显著更大）' % m1))
    checks.append(('C4i', lib + ' 索引完整消费到EOF', 'True', str(iend == isz),
                   'PASS' if iend == isz else 'FAIL', '末位=%d/%d' % (iend, isz)))

# C6 sjms 对账
for lib in ('2013', '人防2015'):
    rows = list(c.execute('SELECT code, unit FROM bq_item WHERE lib=?', (lib,)))
    tot = same = 0
    for code, unit in rows:
        if code in sj:
            tot += 1
            if sj[code][1] == unit:
                same += 1
    checks.append(('C6', lib + ' 与sjms(2008版)同编号单位一致率', '统计项', '%d/%d=%.1f%%' % (same, tot, 100.0*same/max(1, tot)),
                   'INFO', '编码体系为2008 vs 2013/人防，跨版本编码不同义，只作参考'))

# 报表模板索引
rpt_rows = []
for dp, dn, fn in os.walk(RPT_XML):
    for f in fn:
        if not f.lower().endswith('.xml'):
            continue
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, RPT_XML)
        try:
            b = open(p, 'rb').read()
            s = b.decode('utf-8', 'replace')
            import re
            name = re.search(r'<MetaData Name="([^"]*)"', s)
            ver = re.search(r'Version="([^"]*)"', s)
            dg = re.search(r'<DetailGrid ColCount="(\d+)" RowCount="(\d+)"', s)
            pg = re.search(r'<PageGrid ColCount="(\d+)" RowCount="(\d+)"', s)
            cells = s.count('<Cell ')
            rpt_rows.append((rel, name.group(1) if name else None, ver.group(1) if ver else None,
                             int(dg.group(1)) if dg else None, int(dg.group(2)) if dg else None,
                             int(pg.group(1)) if pg else None, int(pg.group(2)) if pg else None,
                             cells, p))
        except Exception as e:
            rpt_rows.append((rel, None, None, None, None, None, None, 0, p))
c.executemany('INSERT OR REPLACE INTO rpt_template VALUES(?,?,?,?,?,?,?,?,?)', rpt_rows)

for cid, name, exp, act, verdict, note in checks:
    c.execute('INSERT INTO check_result VALUES(?,?,?,?,?,?)', (cid, name, exp, act, verdict, note))
conn.commit()

# ---------- CSV ----------
def dump(sql, fn, header):
    rows = list(c.execute(sql))
    with open(os.path.join(OUT, fn), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    return len(rows)

n1 = dump('SELECT lib,seq,code,name,unit,rule,fee_trade,dat_off FROM bq_item ORDER BY lib,seq',
          '清单库_合并.csv', ['库', '序号', '清单编码', '清单名称', '单位', '计算规则', '取费专业', 'dat偏移'])
n2 = dump('SELECT lib,seq,feat_id,feat_name,flag,rel FROM bq_feature ORDER BY lib,seq,feat_id',
          '清单特征.csv', ['库', '序号', '特征ID', '特征名称', 'flag', 'rel'])
n3 = dump('SELECT lib,seq,work_id,work_text FROM bq_work ORDER BY lib,seq,work_id',
          '清单工作内容.csv', ['库', '序号', '工作内容ID', '工作内容'])
n4 = dump('SELECT lib,seq,code,name,b1,b2,val_b64 FROM bq_index ORDER BY lib,seq',
          '清单索引_未解值.csv', ['库', '序号', '清单编码', '清单名称', 'b1', 'b2', '未解8字节b64'])
n5 = dump('SELECT * FROM rpt_template ORDER BY rel_path', '报表模板索引.csv',
          ['相对路径', '模板名', '版本', '明细列', '明细行', '页列', '页行', '单元格数', 'XML路径'])

# ---------- 校验报告 ----------
rep = io.StringIO()
rep.write('# P0-3 校验报告（清单库 2013/2024/人防2015）\n\n')
rep.write('生成时间：2026-11-07　数据库：%s\n\n## 1. 条数核对\n\n' % DB)
rep.write('| 库 | 索引条数 | .dat 条数 | 校验.html「清单」数 | 工作内容条数 | 校验.html「工程内容」数 |\n')
rep.write('|---|---|---|---|---|---|\n')
for lib in ('2013', '2024', '人防2015'):
    s = summary[lib]
    chk = s['校验html']
    rep.write('| %s | %d | %s | %s | %s | %s |\n' % (
        lib, s['索引'], s['dat'] if s['dat'] is not None else '—(加密)',
        chk.get('清单'), (c.execute('SELECT COUNT(*) FROM bq_work WHERE lib=?', (lib,)).fetchone()[0]
                          if s['dat'] is not None else '—'),
        chk.get('规则数量')))
rep.write('\n## 2. 检查项\n\n| 编号 | 检查 | 期望 | 实测 | 判定 | 备注 |\n|---|---|---|---|---|---|\n')
for row in checks:
    rep.write('| %s | %s | %s | %s | %s | %s |\n' % row)
rep.write('\n## 3. 落库统计\n\n')
for t in ('bq_item', 'bq_feature', 'bq_work', 'bq_index', 'rpt_template'):
    rep.write('- %s: %d 行\n' % (t, c.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]))
rep.write('\n## 4. 导出\n\n- 清单库_合并.csv %d 行\n- 清单特征.csv %d 行\n- 清单工作内容.csv %d 行\n'
          '- 清单索引_未解值.csv %d 行\n- 报表模板索引.csv %d 行（XML 已解到 out/rpt_xml/）\n'
          % (n1, n2, n3, n4, n5))
open(os.path.join(OUT, '校验报告_清单库.md'), 'w', encoding='utf-8').write(rep.getvalue())
json.dump({'summary': {k: {kk: (vv if kk != '校验html' else vv) for kk, vv in v.items()} for k, v in summary.items()},
           'checks': checks}, open(os.path.join(OUT, '校验报告_清单库.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
conn.close()
print(rep.getvalue())
