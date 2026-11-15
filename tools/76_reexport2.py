# -*- coding: utf-8 -*-
"""重导出 material_swap_pool.csv + 生成差异定性表（读库前先快照，规避上游重建时的瞬时锁）。"""
import sqlite3, csv, os, collections, shutil

GLD = r"D:\dsh\计价软件\out\gld.sqlite"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
OUT = r"D:\dsh\计价软件\out\std2024"
SRC = r"D:\dsh\计价软件\out\换算与组价"
TMP = os.path.join(OUT, '_tmp')
os.makedirs(TMP, exist_ok=True)

snap = os.path.join(TMP, 'gld_snap.sqlite')
shutil.copy2(GLD, snap)
con = sqlite3.connect(snap)
rows = con.execute('SELECT family,member_code,member_name,grade,spec,series,book,material_rowid,'
                   'price,price_unit,price_source,price_status,rank_in_family FROM material_swap_pool '
                   'ORDER BY family,rank_in_family').fetchall()
con.close()
with open(os.path.join(SRC, 'material_swap_pool.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['族名', '成员编码', '成员名称', '强度等级', '规格', '序列', '书册', 'material_rowid',
                '价格', '价格单位', '价格来源', '价格状态', '族内序'])
    w.writerows(rows)
print('material_swap_pool.csv 重导出 %d 行（缺价 %d）' % (len(rows), sum(1 for r in rows if r[8] is None)))

snap2 = os.path.join(TMP, 'bq_snap.sqlite')
shutil.copy2(BQ, snap2)
bq = sqlite3.connect(snap2)
dupc = collections.Counter(r[0] for r in bq.execute("SELECT code FROM bq_index WHERE lib='2024'"))
bq.close()
dups = {c: n for c, n in dupc.items() if n > 1}
prefix_book = {'01': '房建装饰', '02': '仿古', '03': '通用安装', '04': '市政', '05': '园林',
               '06': '矿山', '07': '构筑物', '08': '轨交', '09': '爆破'}
src = os.path.join(OUT, '各册', '差异_九册_vs_索引.csv')
rows2 = list(csv.DictReader(open(src, encoding='utf-8-sig')))
out = []
for r in rows2:
    c = r['编码']; p = c[:2]
    if r['类别'] == '仅索引有':
        if c in dups:
            nature = '索引重复编码（同码两行，专业/版本并存）'
        elif c[3:5] in ('17', '18', '19'):
            nature = '索引含措施/非分部分项附录项目（标准附录未单列）'
        else:
            nature = '索引有/九册未抽到（疑 OCR 漏行或标准并入他项，需回图）'
    elif r['类别'] == '仅OCR有':
        nature = 'OCR 断字/误识（索引无此码），非 2024 新增'
    else:
        nature = '未知'
    out.append([r['类别'], c, r['索引名称'], prefix_book.get(p, '?'), nature])
with open(os.path.join(OUT, '差异_九册_vs_索引_定性.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['类别', '编码', '索引名称', '所属册', '性质'])
    w.writerows(out)
print('差异定性 %d 行' % len(out))
for x in out[:6]:
    print('   ', x)
