# -*- coding: utf-8 -*-
"""九册 60 条抽检：每册 6-7 条（单位修订 30 + 规则修订 30），回原 PDF 200dpi 裁出该行，
供人工/视觉核对。产出 out\std2024\抽检\ 下 CSV + 裁图。
坐标换算：用该册全部块的 max(x1) 近似页宽，按 PDF 页宽 595pt（A4）求缩放。
"""
import os, csv, re, glob, json, sqlite3
from collections import defaultdict, Counter

OUT = r"D:\dsh\计价软件\out\std2024"
BOOKS = os.path.join(OUT, '各册')
CROP = os.path.join(OUT, '抽检')
PDFDIR = r"D:\dsh\计价软件\standards\official\2024"
BOXDIR = r"D:\dsh\计价软件\standards\ocr2024_boxes"
os.makedirs(CROP, exist_ok=True)

FILES = {
    '仿古': 'GBT50855', '园林': 'GBT50858', '轨交': 'GBT50861', '市政': 'GBT50857',
    '房屋': 'GBT50854', '构筑物': 'GBT50860', '爆破': 'GBT50862', '矿山': 'GBT50859',
    '通用安装': 'GBT50856', '城市轨道交通': 'GBT50861',
}
def book_key(name):
    for k in FILES:
        if k in name:
            return k
    return None

pdfs = {}
for p in glob.glob(os.path.join(PDFDIR, '*.pdf')):
    for k, code in FILES.items():
        if code in os.path.basename(p):
            pdfs[k] = p
print('PDF 命中 %d 册: %s' % (len(pdfs), {k: os.path.basename(v)[:16] for k, v in pdfs.items()}))

boxes = {}
for p in glob.glob(os.path.join(BOXDIR, '*.blocks.jsonl')):
    k = book_key(os.path.basename(p))
    if not k:
        continue
    bl = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
    mx = max(b['x1'] for b in bl)
    boxes[k] = dict(path=p, n=len(bl), maxx=mx)

rows = []
for p in sorted(glob.glob(os.path.join(BOOKS, '*_项目.csv'))):
    nm = os.path.basename(p).replace('_项目.csv', '')
    k = book_key(nm)
    if not k:
        continue
    data = list(csv.DictReader(open(p, encoding='utf-8-sig')))
    units = [r for r in data if r['单位判定'] == '修订']
    rules = [r for r in data if r['规则判定'] in ('局部修订', '重大修订')]
    # 单位：严格优先；规则：相似度最低优先（严格优先）
    us = sorted(units, key=lambda r: (r['单位判定级别'] != '严格', r['unit_src'] != 'strict'))
    rs = sorted(rules, key=lambda r: (r['规则来源级别'] != '严格', float(r['规则相似度'] or 1)))
    take_u = us[:3]
    take_r = rs[:4]
    for r in take_u:
        rows.append([k, '单位', r['项目编码'], r['项目名称_索引'], r['出处页'],
                     '2013=%s / 2024=%s' % (r['计量单位_2013基线'], r['计量单位_OCR']),
                     r['unit_src'], r['单位判定级别'], ''])
    for r in take_r:
        rows.append([k, '规则', r['项目编码'], r['项目名称_索引'], r['出处页'],
                     '相似度=%s' % r['规则相似度'], (r['工程量计算规则_OCR'] or '')[:50].replace('\n', ' '),
                     r['规则来源级别'], ''])
print('抽检条数', len(rows), '；按册:', dict(Counter(r[0] for r in rows)))

with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['册', '类别', '编码', '名称', '出处页', '待核值', '来源级别/unit_src', '判定级别', '裁图'])
    w.writerows(rows)

# 裁图：按行渲染精确裁切
try:
    import pymupdf as fitz
except Exception:
    import fitz

def crop_for(k, page, code, tag):
    info = boxes.get(k)
    if not info or k not in pdfs:
        return None
    scale = 595.0 / (info['maxx'] + 20)
    # 找该页该编码块的 y
    y0 = None
    for l in open(info['path'], encoding='utf-8'):
        b = json.loads(l)
        if b['page'] == page and b['text'].strip() == code:
            y0 = b['y0']
            break
    if y0 is None:
        return None
    doc = fitz.open(pdfs[k])
    if not (1 <= page <= doc.page_count):
        doc.close(); return None
    pg = doc[page - 1]
    top = max(0, y0 * scale - 18)
    bottom = min(pg.rect.height, y0 * scale + 110)
    clip = fitz.Rect(120, top, pg.rect.width - 20, bottom)
    pix = pg.get_pixmap(dpi=200, clip=clip)
    fn = '%s_%s_%s_p%03d.png' % (k, tag, code, page)
    dst = os.path.join(CROP, fn)
    pix.save(dst)
    doc.close()
    return fn

made = 0
for r in rows:
    fn = crop_for(r[0], int(r[4]), r[2], 'U' if r[1] == '单位' else 'R')
    if fn:
        r[8] = fn
        made += 1
with open(os.path.join(OUT, '抽检_60.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['册', '类别', '编码', '名称', '出处页', '待核值', '来源级别/unit_src', '判定级别', '裁图'])
    w.writerows(rows)
print('裁图 %d/%d 张 → %s' % (made, len(rows), CROP))
