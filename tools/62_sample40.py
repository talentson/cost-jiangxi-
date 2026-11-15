# -*- coding: utf-8 -*-
"""生成 2024 单位/规则修订的 40 条回图抽检清单，并渲染前 2 页裁图留证。"""
import csv, os, re, sqlite3

OUT = r"D:\dsh\计价软件\out\std2024"
IMG = os.path.join(OUT, '抽检图')
os.makedirs(IMG, exist_ok=True)
PDF = r"D:\dsh\计价软件\standards\official\2024\房屋建筑与装饰工程工程量计算标准-GBT50854-2024.pdf"

def rd(n):
    p = os.path.join(OUT, n)
    return list(csv.DictReader(open(p, encoding='utf-8-sig'))) if os.path.exists(p) else []

units = rd('判定_计量单位修订.csv')
rules = rd('判定_计算规则修订.csv')
print('可抽检：单位修订 %d，规则修订 %d' % (len(units), len(rules)))

# 分层抽样：单位 20（strict 优先）+ 规则 20（相似度最低的优先）
ust = [x for x in units if x.get('单位来源') == 'strict'] or units
pick_u = ust[:20]
pick_r = sorted(rules, key=lambda x: float(x.get('相似度') or 1))[:20]
rows = []
for x in pick_u:
    rows.append(['单位修订', x['编码'], x['项目名称'], x['出处页'], '计量单位',
                 '2013=%s' % x['2013单位'], '2024=%s' % x['2024单位'], x.get('单位来源', '')])
for x in pick_r:
    rows.append(['规则修订', x['编码'], x['项目名称'], x['出处页'], '工程量计算规则',
                 '相似度=%s' % x['相似度'], (x.get('2024规则') or '')[:40].replace('\n', ' '),
                 (x.get('基线规则') or '')[:40].replace('\n', ' ')])
with open(os.path.join(OUT, '回图抽检_40.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['类别', '编码', '项目名称', '出处页', '核对字段', '2013基线/期望', '2024 OCR 值', '备注'])
    w.writerows(rows)
print('抽检清单 40 条 →', os.path.join(OUT, '回图抽检_40.csv'))

# 渲染前 2 个不同页（仅作留证，图上人工核对）
pages = []
for r in rows:
    try:
        p = int(r[3])
    except Exception:
        continue
    if p not in pages:
        pages.append(p)
    if len(pages) >= 2:
        break
print('渲染页:', pages)
try:
    import pymupdf as fitz
except Exception:
    import fitz
doc = fitz.open(PDF)
for p in pages:
    if not (1 <= p <= doc.page_count):
        continue
    page = doc[p - 1]
    pix = page.get_pixmap(dpi=200)
    dst = os.path.join(IMG, 'p%03d.png' % p)
    pix.save(dst)
    print('  已渲染', dst, '%dx%d' % (pix.width, pix.height))
doc.close()
