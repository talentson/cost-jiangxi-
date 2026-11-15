# -*- coding: utf-8 -*-
"""收尾修正：
1) material_swap_pool 里「包含匹配」这类低置信价格一律置空（宁缺不编）
2) 差异清单逐条定性 → out\\std2024\\差异_九册_vs_索引_定性.csv
"""
import sqlite3, csv, os, collections

GLD = r"D:\dsh\计价软件\out\gld.sqlite"
OUT = r"D:\dsh\计价软件\out\std2024"

con = sqlite3.connect(GLD)
cur = con.cursor()
n1 = cur.execute("SELECT COUNT(*) FROM material_swap_pool WHERE price_status LIKE '%包含匹配%'").fetchone()[0]
cur.execute("UPDATE material_swap_pool SET price=NULL, price_unit=NULL, price_source=NULL, "
            "price_status='缺失(低置信已剔除，待询价)' WHERE price_status LIKE '%包含匹配%'")
con.commit()
print('剔除低置信价格 %d 行' % n1)
rows = cur.execute('SELECT family,member_code,member_name,grade,spec,series,book,material_rowid,'
                   'price,price_unit,price_source,price_status,rank_in_family FROM material_swap_pool '
                   'ORDER BY family,rank_in_family').fetchall()
with open(r"D:\dsh\计价软件\out\换算与组价\material_swap_pool.csv", 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['族名', '成员编码', '成员名称', '强度等级', '规格', '序列', '书册', 'material_rowid',
                '价格', '价格单位', '价格来源', '价格状态', '族内序'])
    w.writerows(rows)
print('material_swap_pool.csv 重导出 %d 行' % len(rows))

# 差异定性
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
bq = sqlite3.connect('file:%s?mode=ro' % BQ.replace('\\', '/'), uri=True)
idx = {r[0]: r[1] for r in bq.execute("SELECT code,name FROM bq_index WHERE lib='2024'")}
dupc = collections.Counter(r[0] for r in bq.execute("SELECT code FROM bq_index WHERE lib='2024'"))
dups = {c: n for c, n in dupc.items() if n > 1}
bq.close()
prefix_book = {'01': '房建装饰', '02': '仿古', '03': '通用安装', '04': '市政', '05': '园林',
               '06': '矿山', '07': '构筑物', '08': '轨交', '09': '爆破'}
src = os.path.join(OUT, '各册', '差异_九册_vs_索引.csv')
rows = list(csv.DictReader(open(src, encoding='utf-8-sig')))
out = []
for r in rows:
    c = r['编码']; p = c[:2]
    if r['类别'] == '仅索引有':
        # 常见原因：该码在 2024 标准附录里被并入他项 / 或 OCR 漏行 / 或索引为措施/非附录项目
        if c in dups:
            nature = '索引重复编码（同码两行，专业/版本并存）'
        elif c[3:5] in ('17', '18', '19'):          # 0117xx 措施项目类
            nature = '索引含措施/非分部分项附录项目（标准附录未单列）'
        else:
            nature = '索引有/九册未抽到（疑 OCR 漏行或标准并入他项，需回图确认）'
    elif r['类别'] == '仅OCR有':
        nature = 'OCR 断字/误识（索引无此码），非 2024 新增'
    else:
        nature = '未知'
    out.append([r['类别'], c, r['索引名称'], prefix_book.get(p, '?'), nature])
with open(os.path.join(OUT, '差异_九册_vs_索引_定性.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['类别', '编码', '索引名称', '所属册', '性质'])
    w.writerows(out)
print('差异定性 %d 条' % len(out))
for x in out[:8]:
    print('   ', x)
con.close()
