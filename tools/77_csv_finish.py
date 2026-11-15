# -*- coding: utf-8 -*-
"""纯 CSV 收尾（不碰 gld.sqlite）：剔除低置信价格 + 差异定性（重复码从 jiangxi_bq.db 取）。"""
import csv, os, sqlite3, collections

OUT = r"D:\dsh\计价软件\out\std2024"
SRC = r"D:\dsh\计价软件\out\换算与组价"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"

# 1) 材料池 CSV 清洗
p = os.path.join(SRC, 'material_swap_pool.csv')
rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
n = 0
for r in rows:
    if '包含匹配' in (r.get('价格状态') or ''):
        r['价格'] = ''
        r['价格单位'] = ''
        r['价格来源'] = ''
        r['价格状态'] = '缺失(低置信已剔除，待询价)'
        n += 1
cols = list(rows[0].keys())
with open(p, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
print('material_swap_pool.csv 清洗 %d 行；现缺价 %d 行' % (n, sum(1 for r in rows if not r.get('价格'))))

# 2) 差异定性
dups = {}
try:
    bq = sqlite3.connect(BQ, timeout=5)
    dupc = collections.Counter(r[0] for r in bq.execute("SELECT code FROM bq_index WHERE lib='2024'"))
    bq.close()
    dups = {c: v for c, v in dupc.items() if v > 1}
    print('重复编码', dups)
except Exception as e:
    print('读 bq 失败（沿用已知重复码）:', e)
    dups = {'031201003': 2, '031202003': 2, '031202004': 2}

prefix_book = {'01': '房建装饰', '02': '仿古', '03': '通用安装', '04': '市政', '05': '园林',
               '06': '矿山', '07': '构筑物', '08': '轨交', '09': '爆破'}
src = os.path.join(OUT, '各册', '差异_九册_vs_索引.csv')
rows2 = list(csv.DictReader(open(src, encoding='utf-8-sig')))
out = []
for r in rows2:
    c = r['编码']; p2 = c[:2]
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
    out.append([r['类别'], c, r['索引名称'], prefix_book.get(p2, '?'), nature])
with open(os.path.join(OUT, '差异_九册_vs_索引_定性.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['类别', '编码', '索引名称', '所属册', '性质'])
    w.writerows(out)
print('差异定性 %d 行（其中重复码 %d 个）' % (len(out), len(dups)))
for x in out[:8]:
    print('   ', x)
