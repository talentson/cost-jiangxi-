# -*- coding: utf-8 -*-
"""独立复核 换算↔子目 关联 v2：自己从 gld_子目索引.csv 重解析，不读数据侧联好的码/名。

三条测试：
  T1 正确键 v2.换算索引ID -> 子目索引(series,book,id)：命中率 + 自解名称与 v2 载入名称一致性
  T2 对照键 std_conv_struct.sid -> 子目索引(series,book,id)：命中率 + 语义坍塌（反证）
  T3 关键词族一致性（同一规则连到的子目类别）+ 20 对分层抽样 + 17 条未关联
"""
import sqlite3, csv, collections, random, json, os

WS = r'D:\dsh\计价软件'
OUT = WS + r'\out\换算与组价'
GLD = WS + r'\out\gld.sqlite'

idx = {}
with open(WS + r'\out\gld_子目索引.csv', encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        idx[(row['series'], row['book'], int(row['id']))] = (row['code'], row['name'])
print('子目索引 rows=%d' % len(idx))

v2 = []
with open(OUT + r'\conv_norm_link_v2.csv', encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        v2.append(row)
print('conv_norm_link_v2 rows=%d' % len(v2))

# ---------- T1 ----------
hit = 0
nameok = codeok = 0
miss = []
per_book = collections.defaultdict(lambda: [0, 0])
for row in v2:
    k = (row['序列'], row['书册'], int(float(row['换算索引ID'])))
    if k in idx:
        hit += 1
        per_book[(row['序列'], row['书册'])][0] += 1
        c, n = idx[k]
        if c == row['定额编号']:
            codeok += 1
        if n == row['定额名称']:
            nameok += 1
    else:
        per_book[(row['序列'], row['书册'])][1] += 1
        miss.append(row)
print('T1 正确键命中 = %d/%d = %.2f%%  | 自解编码一致 %d  名称一致 %d' % (hit, len(v2), 100.0 * hit / len(v2), codeok, nameok))
print('T1 未命中 %d 条：' % len(miss))
for m in miss:
    print('   %-14s %-46s id=%-6s %s' % (m['序列'], m['书册'][:46], m['换算索引ID'], m['换算说明']))

# ---------- T2 对照 ----------
con = sqlite3.connect(GLD)
sids = set(r[0] for r in con.execute("select distinct sub_id from conv_norm_link_v2 where linked='Y'"))
old = con.execute("select series,book,sid,conv_name from std_conv_struct").fetchall()
h2 = sum(1 for r in old if (r[0], r[1], r[2]) in idx)
print('\nT2 对照键 std_conv_struct.sid -> 子目索引 命中 = %d/%d = %.2f%%（数值上也能「连上」，故命中率本身不能证真伪）'
      % (h2, len(old), 100.0 * h2 / len(old)))

def fam_coherence(keyfn, label):
    FAM = [('挡土板', ('挖', '土方', '基坑', '槽坑')),
           ('焊后', ('焊', '管', '预热', '热处理')),
           ('防水层立墙', ('防水', '屋面', '卷材', '涂膜')),
           ('桩间', ('挖', '土方', '桩间'))]
    print('\nT3 关键词族一致性 [%s]' % label)
    res = []
    for kw, expect in FAM:
        rows = [r for r in old if kw in (r[3] or '')]
        ok = bad = 0
        ex = []
        for (series, book, sid, cname) in rows:
            k = keyfn(series, book, cname)
            if k is None or k not in idx:
                continue
            nm = idx[k][1]
            if any(e in nm for e in expect):
                ok += 1
            else:
                bad += 1
                if len(ex) < 3:
                    ex.append(nm)
        res.append((kw, ok, bad, ex))
        print('   %-10s n=%-4d 同类=%-4d 异类=%-4d 异例=%s' % (kw, ok + bad, ok, bad, ' / '.join(ex)))
    return res

# 正确键：用 v2 CSV 的 byte_off 索引
v2_by_key = {}
for row in v2:
    v2_by_key[(row['序列'], row['书册'], int(float(row['换算记录偏移'])))] = row

def key_v2(series, book, cname):
    return None  # 占位，下面用逐条匹配

# 逐条：按 (series,book,conv_name) 多对多匹配不准，改用 rec 顺序 -> v2 行顺序即 std_conv_struct 顺序？
# 验证：v2 行序与 std_conv_struct 行序是否一一对应（按 byte_off 升序）
rows_db = con.execute("select series,book,rec_id,byte_off,sid,base_name,conv_name from std_conv_struct order by series,book,rec_id").fetchall()
rows_v2 = sorted([(r['序列'], r['书册'], int(float(r['换算记录偏移'])), int(float(r['换算索引ID'])), r['换算说明']) for r in v2])
rows_db_s = sorted([(r[0], r[1], r[3], r[4], r[6]) for r in rows_db])
same_cnt = sum(1 for a, b in zip(rows_db_s, rows_v2) if a[0] == b[0] and a[1] == b[1] and a[2] == b[2] and a[4] == b[4])
print('\n逐条对齐（series,book,byte_off,说明）一致 = %d / %d' % (same_cnt, min(len(rows_db_s), len(rows_v2))))

# 用字节偏移把 std_conv_struct 行映射到 v2 的索引ID
bo_map = {(r[0], r[1], r[3]): r for r in rows_db}
ok = bad = 0
fam_ok = collections.defaultdict(int); fam_bad = collections.defaultdict(int)
fam_ex = collections.defaultdict(list)
FAM = [('挡土板', ('挖', '土方', '基坑', '槽坑')),
       ('焊后', ('焊', '管', '预热', '热处理')),
       ('防水层立墙', ('防水', '屋面', '卷材', '涂膜')),
       ('桩间', ('挖', '土方', '桩间')),
       ('保温层的管道', ('管道', '保温'))]
for row in v2:
    bo = int(float(row['换算记录偏移']))
    k = (row['序列'], row['书册'], int(float(row['换算索引ID'])))
    if k not in idx:
        continue
    nm = idx[k][1]
    for kw, expect in FAM:
        if kw in row['换算说明']:
            if any(e in nm for e in expect):
                fam_ok[kw] += 1
            else:
                fam_bad[kw] += 1
                if len(fam_ex[kw]) < 3:
                    fam_ex[kw].append(nm)
print('\nT3 正确键族一致性：')
for kw, _ in FAM:
    print('   %-12s 同类=%-4d 异类=%-4d 异例=%s' % (kw, fam_ok[kw], fam_bad[kw], ' / '.join(fam_ex[kw])))

# 金标样例
print('\n金标样例：')
for code_want in ['C6-2698', '9-14', '1-21']:
    for row in v2:
        if row['定额编号'] == code_want:
            print('   %-14s %-44s %s %s || %s' % (row['序列'][:14], row['书册'][:44], row['定额编号'], row['定额名称'], row['换算说明']))
            break

# ---------- 20 对抽样 ----------
random.seed(20261109)
quota = {'江西2017序列定额': 8, '江西2004序列定额': 6, '江西人防2013序列定额': 3, '江西2001序列定额': 3}
by_series = collections.defaultdict(list)
for row in v2:
    if row['关联成功'] == 'Y':
        by_series[row['序列']].append(row)
sample = []
for series, n in quota.items():
    pool = by_series[series]
    books = sorted({r['书册'] for r in pool})
    picked = []
    for b in books:
        cand = [r for r in pool if r['书册'] == b]
        if cand and len(picked) < n:
            picked.append(random.choice(cand))
    rest = [r for r in pool if r not in picked]
    random.shuffle(rest)
    picked += rest[:max(0, n - len(picked))]
    sample += picked[:n]

print('\n=== 抽样 %d 对 ===' % len(sample))
out = []
for i, row in enumerate(sample, 1):
    k = (row['序列'], row['书册'], int(float(row['换算索引ID'])))
    code, name = idx.get(k, ('?', '?'))
    out.append(dict(no=i, series=row['序列'], book=row['书册'], sid=int(float(row['换算索引ID'])),
                    code=code, name=name, cname=row['换算说明'], target=row['作用对象'], coef=row['系数'],
                    v2code=row['定额编号'], v2name=row['定额名称']))
    print('%2d|%-12s|%-34s|id=%-5d|%-9s|%-30s|%s' % (i, row['序列'][:12], row['书册'][:34], int(float(row['换算索引ID'])), code, name[:30], row['换算说明']))
json.dump(out, open(OUT + r'\_sample20.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\nRESULT hit=%d/%d miss=%d ctrl_hit=%d' % (hit, len(v2), len(miss), h2))
