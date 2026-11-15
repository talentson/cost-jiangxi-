# -*- coding: utf-8 -*-
"""自证 §24 结论并修正我上一轮的两张表：
 1) 验证 std_conv_struct 的 rec_id（索引ID）与 sid（记录体 u32@+4）是否恒等 → 若恒等，sid 就是换算记录自增ID
 2) 反例核对：sid=651 的规则原文 vs norm_item.rec_id=651 是哪条定额
 3) 修正：conv_norm_link 全表标 invalid（linked=N，reason=记录自增ID非子目ID）；conv_coverage 改名 _invalid
"""
import sqlite3, collections

DB = r"D:\dsh\计价软件\out\gld.sqlite"
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

rows = [dict(r) for r in con.execute('SELECT * FROM std_conv_struct')]
eq = sum(1 for r in rows if r['rec_id'] == r['sid'])
print('std_conv_struct %d 条；rec_id == sid 的 %d 条 (%.1f%%)' % (len(rows), eq, 100.0*eq/max(1, len(rows))))
print('样例:', [(r['rec_id'], r['sid'], (r['conv_name'] or '')[:20]) for r in rows[:5]])

# 反例
ex = [r for r in rows if r['sid'] == 651][:1]
if ex:
    r = ex[0]
    n = con.execute('SELECT code,name,book FROM norm_item WHERE rec_id=? AND book LIKE "%房屋建筑与装饰%"',
                    (651,)).fetchone()
    print('\n反例：sid=651 规则原文 = %r' % (r['conv_name'] or '')[:40])
    print('      norm_item.rec_id=651 →', dict(n) if n else None)

# sid 取值范围 vs 子目数
sids = sorted(set(r['sid'] for r in rows))
print('\nsid 范围 %d..%d，唯一 %d 个；连续段示例前 10: %s' % (sids[0], sids[-1], len(sids), sids[:10]))

# 修正表
con.execute('DROP TABLE IF EXISTS conv_norm_link')
con.execute('''CREATE TABLE conv_norm_link(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, file TEXT, idx_id INTEGER, byte_off INTEGER, sid INTEGER,
  norm_rec_id INTEGER, norm_code TEXT, norm_name TEXT, linked TEXT, reason TEXT, src TEXT)''')
recs = []
for r in rows:
    recs.append((r['series'], r['book'], r['file'], r['rec_id'], r['byte_off'], r['sid'],
                 None, None, None, 'N',
                 'sid/rec_id 是换算记录自增序，非定额子目ID（§24 反例已钉死），禁止 join norm_item',
                 r['src']))
con.executemany('INSERT INTO conv_norm_link(series,book,file,idx_id,byte_off,sid,norm_rec_id,'
                'norm_code,norm_name,linked,reason,src) VALUES(%s)' % ','.join('?'*12), recs)
# 覆盖率表标 invalid
exists = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='conv_coverage'").fetchone()
if exists:
    con.execute('DROP TABLE IF EXISTS conv_coverage_invalid')
    con.execute('ALTER TABLE conv_coverage RENAME TO conv_coverage_invalid')
con.execute('''CREATE TABLE IF NOT EXISTS table_registry(name TEXT PRIMARY KEY, status TEXT,
  note TEXT, replaced_by TEXT)''')
for nm, st, note, rep in (
    ('conv_norm_link', '已作废', 'sid 非子目ID（§24 反例：sid=651「一般山地、丘陵地区敷设」vs norm 651「5-242 设备基础钢模板」），全表 linked=N', ''),
    ('conv_coverage_invalid', '已作废', '覆盖率按编号巧合算得，不得引用', ''),
    ('std_conv_struct', '部分有效', '规则内容(name/conv_name/coef/byte_off)有效；sid/rec_id 作废（记录自增序，rec_id==sid 仅 1/7366）', ''),
):
    con.execute('INSERT OR REPLACE INTO table_registry VALUES(?,?,?,?)', (nm, st, note, rep))
con.commit()
print('\n已修正：conv_norm_link 全表 linked=N；conv_coverage → conv_coverage_invalid；table_registry 已登记')
con.close()
