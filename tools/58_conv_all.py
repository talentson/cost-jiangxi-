# -*- coding: utf-8 -*-
"""全部书册：用 标准换算索引.Index（id→偏移）结构化解 标准换算数据.dat / 数据2.dat，重建换算规则。
产出：gld.sqlite 的 std_conv_struct（带 byte_off/子目ID/系数/作用对象）+ 每册覆盖率。
"""
import os, struct, re, sqlite3, collections, csv, io, json

ROOT = r"D:\Program Files\Glodon\数据库30.0\江西\定额库"
DB = r"D:\dsh\计价软件\out\gld.sqlite"
OUT = r"D:\dsh\计价软件\out\换算与组价"
os.makedirs(OUT, exist_ok=True)

def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def dbl(b, o): return struct.unpack_from('<d', b, o)[0]

def parse_index(path):
    d = open(path, 'rb').read()
    pairs = []
    for i in range(0, len(d) - 7, 8):
        a, o = u32(d, i), u32(d, i + 4)
        pairs.append((a, o))
    return pairs, len(d)

def parse_rec(d, pos):
    n = len(d)
    if pos + 40 > n:
        return None
    ver = u32(d, pos)
    if not (1 <= ver <= 32):
        return None
    sid = u32(d, pos + 4)
    l1 = d[pos + 8]
    if not (0 < l1 < 80) or pos + 9 + l1 + 8 > n:
        return None
    try:
        name1 = d[pos+9:pos+9+l1].decode('gbk')
    except Exception:
        return None
    q = pos + 9 + l1
    a, b = u32(d, q), u32(d, q + 4)
    l2 = d[q + 8]
    if not (0 < l2 < 160) or q + 9 + l2 + 32 > n:
        return None
    try:
        desc = d[q+9:q+9+l2].decode('gbk')
    except Exception:
        return None
    r = q + 9 + l2
    if d[r:r+8] != b'\0' * 8:
        return None
    u1, u2 = u32(d, r + 8), u32(d, r + 12)
    coef = dbl(d, r + 16)
    if not (u1 == 1 and u2 == 1 and 0 < coef < 1000):
        return None
    return dict(ver=ver, sid=sid, base_name=name1, conv_name=desc, a=a, b=b, coef=round(coef, 4),
                end=r + 32)

TARGET_RE = re.compile(r'([\u4e00-\u9fff]{1,6})\s*[\*×]\s*([\d.]+)')

def target_of(desc):
    ts = TARGET_RE.findall(desc or '')
    if not ts:
        return ''
    seen = []
    for t, _ in ts:
        if t not in seen:
            seen.append(t)
    return '|'.join(seen)

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
con.execute('DROP TABLE IF EXISTS std_conv_struct')
con.execute('''CREATE TABLE std_conv_struct(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, file TEXT, rec_id INTEGER, byte_off INTEGER, ver INTEGER, sid INTEGER,
  base_name TEXT, conv_name TEXT, target TEXT, coef REAL, a INTEGER, b INTEGER,
  in_norm INTEGER, src TEXT)''')

books = []
for series in sorted(os.listdir(ROOT)):
    sp = os.path.join(ROOT, series, '定额库')
    if not os.path.isdir(sp):
        continue
    for book in sorted(os.listdir(sp)):
        bp = os.path.join(sp, book, '数据')
        if os.path.isdir(bp):
            books.append((series, book, bp))
print('书册数', len(books))

rows = []
stat = []
for series, book, bp in books:
    ids = set(r['rec_id'] for r in con.execute(
        'SELECT rec_id FROM norm_item WHERE series=? AND book=?', (series, book)))
    tot_rec = 0
    for datname, idxname in (('标准换算数据.dat', '标准换算索引.Index'),
                             ('标准换算数据2.dat', '标准换算索引2.Index')):
        dp = os.path.join(bp, datname); ip = os.path.join(bp, idxname)
        if not (os.path.exists(dp) and os.path.exists(ip)):
            continue
        d = open(dp, 'rb').read()
        pairs, isz = parse_index(ip)
        ok = 0
        for rid, off in pairs:
            if off >= len(d):
                continue
            r = parse_rec(d, off)
            if not r:
                continue
            ok += 1
            rows.append((series, book, datname, rid, off, r['ver'], r['sid'], r['base_name'],
                         r['conv_name'], target_of(r['conv_name']), r['coef'], r['a'], r['b'],
                         1 if r['sid'] in ids else 0, '%s/%s' % (book, datname)))
        tot_rec += ok
        stat.append((series, book, datname, len(pairs), ok))
    if tot_rec:
        pass
print('结构化解出记录 %d 条' % len(rows))
con.executemany('INSERT INTO std_conv_struct(series,book,file,rec_id,byte_off,ver,sid,base_name,'
                'conv_name,target,coef,a,b,in_norm,src) VALUES(%s)' % ','.join('?'*15), rows)
con.commit()

# 每册覆盖率
cov = []
books_with_conv = collections.defaultdict(set)
for r in rows:
    if r[13] == 1:
        books_with_conv[(r[0], r[1])].add(r[6])
for series, book, bp in books:
    ids = set(x['rec_id'] for x in con.execute(
        'SELECT rec_id FROM norm_item WHERE series=? AND book=?', (series, book)))
    k = len(books_with_conv.get((series, book), set()) & ids)
    cov.append((series, book, len(ids), k, round(100.0*k/max(1, len(ids)), 2), len(books_with_conv.get((series, book), set()))))
con.execute('DROP TABLE IF EXISTS conv_coverage')
con.execute('''CREATE TABLE conv_coverage(series TEXT, book TEXT, norm_unique INTEGER,
  with_conv INTEGER, conv_rate_pct REAL, sid_count INTEGER)''')
con.executemany('INSERT INTO conv_coverage VALUES(?,?,?,?,?,?)', cov)
con.commit()

# 索引解析质量
bad_idx = [s for s in stat if s[3] and s[4] < s[3] * 0.5]
print('索引条目 vs 解出记录 偏差大的册数:', len(bad_idx))
for s in bad_idx[:5]:
    print('   ', s)

with open(os.path.join(OUT, 'std_conv_struct.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['序列', '书册', '文件', '索引ID', '字节偏移', '版本', '子目ID', '基础名', '换算说明', '作用对象', '系数', 'a', 'b', '命中子目', '来源'])
    w.writerows(rows)
with open(os.path.join(OUT, 'conv_coverage.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['序列', '书册', '唯一子目', '有换算', '占比%', '换算涉及子目ID数']); w.writerows(cov)

print('\n覆盖率 top10:')
for s, b, n, k, p, sid in sorted(cov, key=lambda x: -x[3])[:10]:
    print('  %-30s 子目%6d 有换算%5d %6.2f%% (sid %d)' % (b[:30], n, k, p, sid))
tot_n = sum(c[2] for c in cov); tot_k = sum(c[3] for c in cov)
print('合计：唯一子目 %d，有换算 %d → %.2f%%' % (tot_n, tot_k, 100.0*tot_k/max(1, tot_n)))
print('作用对象分布:', dict(collections.Counter(r[9] for r in rows)))
con.close()
