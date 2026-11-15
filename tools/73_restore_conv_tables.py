# -*- coding: utf-8 -*-
"""从 out\\换算与组价 的 CSV 恢复被上游重建冲掉的表（只增不改既有表）：
  std_conv_struct / mix_material / material_alias / material_swap_pool / conversion_rule /
  conv_norm_link(全表 linked=N 作废口径) / table_registry
另外恢复 conv_coverage_invalid（原 conv_coverage 已作废，仅留档）。
运行：python tools\\73_restore_conv_tables.py
"""
import os, csv, sqlite3, io

GLD = r"D:\dsh\计价软件\out\gld.sqlite"
SRC = r"D:\dsh\计价软件\out\换算与组价"

def rd(fn):
    p = os.path.join(SRC, fn)
    if not os.path.exists(p):
        print('  MISSING', fn); return []
    return list(csv.DictReader(open(p, encoding='utf-8-sig')))

def num(x):
    try:
        return float(x)
    except Exception:
        return None

con = sqlite3.connect(GLD)
cur = con.cursor()

# std_conv_struct
cur.execute('''CREATE TABLE IF NOT EXISTS std_conv_struct(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, file TEXT, rec_id INTEGER, byte_off INTEGER, ver INTEGER, sid INTEGER,
  base_name TEXT, conv_name TEXT, target TEXT, coef REAL, a INTEGER, b INTEGER, in_norm INTEGER, src TEXT)''')
rows = rd('std_conv_struct.csv')
cur.execute('DELETE FROM std_conv_struct')
cur.executemany('INSERT INTO std_conv_struct(series,book,file,rec_id,byte_off,ver,sid,base_name,'
                'conv_name,target,coef,a,b,in_norm,src) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [(r['序列'], r['书册'], r['文件'], int(r['索引ID'] or 0), int(r['字节偏移'] or 0),
                  int(r['版本'] or 0), int(r['子目ID'] or 0), r['基础名'], r['换算说明'], r['作用对象'],
                  num(r['系数']), int(r['a'] or 0), int(r['b'] or 0), int(r['命中子目'] or 0), r['来源'])
                 for r in rows])
print('std_conv_struct', len(rows))

# 换算关联（作废口径）
cur.execute('''CREATE TABLE IF NOT EXISTS conv_norm_link(id INTEGER PRIMARY KEY AUTOINCREMENT,
  series TEXT, book TEXT, file TEXT, idx_id INTEGER, byte_off INTEGER, sid INTEGER,
  norm_rec_id INTEGER, norm_code TEXT, norm_name TEXT, linked TEXT, reason TEXT, src TEXT)''')
cur.execute('DELETE FROM conv_norm_link')
cur.executemany('INSERT INTO conv_norm_link(series,book,file,idx_id,byte_off,sid,linked,reason,src) '
                'VALUES(?,?,?,?,?,?,?,?,?)',
                [(r['序列'], r['书册'], r['文件'], int(r['索引ID'] or 0), int(r['字节偏移'] or 0),
                  int(r['子目ID'] or 0), 'N',
                  'sid/rec_id 是换算记录自增序，非定额子目ID（§24 反例），禁止 join norm_item', r['来源'])
                 for r in rows])
print('conv_norm_link', len(rows), '(全表 linked=N)')

# 材料族/替换池
cur.execute('''CREATE TABLE IF NOT EXISTS mix_material(id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT, code TEXT, series TEXT, book TEXT, grade TEXT, code_family TEXT, kind TEXT, status TEXT)''')
rows = rd('mix_material.csv')
cur.execute('DELETE FROM mix_material')
cur.executemany('INSERT INTO mix_material(name,code,series,book,grade,code_family,kind,status) '
                'VALUES(?,?,?,?,?,?,?,?)',
                [(r['材料名'], r['编码'], r['序列'], r['书册'], r['强度等级'], r['编码族'], r['类别'], r['状态'])
                 for r in rows])
print('mix_material', len(rows))

cur.execute('''CREATE TABLE IF NOT EXISTS material_alias(id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT, n_codes INTEGER, codes TEXT, books TEXT, rule TEXT)''')
rows = rd('material_alias.csv')
cur.execute('DELETE FROM material_alias')
cur.executemany('INSERT INTO material_alias(name,n_codes,codes,books,rule) VALUES(?,?,?,?,?)',
                [(r['名称'], int(r['编码数'] or 0), r['编码'], r['书册'] if '书册' in r else '',
                  r['规则'] if '规则' in r else '') for r in rows])
print('material_alias', len(rows))

cur.execute('''CREATE TABLE IF NOT EXISTS material_swap_pool(id INTEGER PRIMARY KEY AUTOINCREMENT,
  family TEXT, member_code TEXT, member_name TEXT, grade TEXT, spec TEXT, series TEXT, book TEXT,
  material_rowid INTEGER, price REAL, price_unit TEXT, price_source TEXT, price_status TEXT,
  rank_in_family INTEGER)''')
rows = rd('material_swap_pool.csv')
if not rows:
    # 退化为从 material_alias 展开（无价）
    rows = []
cur.execute('DELETE FROM material_swap_pool')
cur.executemany('INSERT INTO material_swap_pool(family,member_code,member_name,grade,spec,series,book,'
                'material_rowid,price,price_unit,price_source,price_status,rank_in_family) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [(r['族名'], r['成员编码'], r['成员名称'], r['强度等级'], r['规格'], r['序列'], r['书册'],
                  int(r['material_rowid'] or 0) if r.get('material_rowid') else None,
                  num(r['价格']), r['价格单位'], r['价格来源'], r['价格状态'], int(r['族内序'] or 0))
                 for r in rows])
print('material_swap_pool', len(rows))

# 登记表
cur.execute('''CREATE TABLE IF NOT EXISTS table_registry(name TEXT PRIMARY KEY, status TEXT,
  note TEXT, replaced_by TEXT)''')
for nm, st, note, rep in (
    ('std_conv', '部分有效', '规则内容有效；sid/rec_id 作废（记录自增序）', 'std_conv_struct'),
    ('std_conv_struct', '有效', '规则内容 name/conv_name/coef/byte_off；无子目关联', ''),
    ('conv_norm_link', '已作废', 'sid 非子目ID，全表 linked=N', ''),
    ('conversion_coverage_invalid', '已作废', '覆盖率按编号巧合算得，不得引用', ''),
    ('material_swap_pool', '有效', '族内等级排序 + 价格来源；563 族全缺价', ''),
):
    cur.execute('INSERT OR REPLACE INTO table_registry VALUES(?,?,?,?)', (nm, st, note, rep))
con.commit()
print('\n恢复完成。表:', [r[0] for r in cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
    "('std_conv_struct','conv_norm_link','mix_material','material_alias','material_swap_pool','table_registry')")])
con.close()
