# -*- coding: utf-8 -*-
"""回归：对白改黑各工程的「表-12 其他项目清单」跑修复后的 parse_t12，确认不再收「注：」行。
只读 xls，不写库。"""
import sys, os, glob
sys.path.insert(0, r'D:\dsh\计价软件\tools\real')
import importlib
b = importlib.import_module('build_real_dataset')
print('parse_t12 来源:', b.__file__)

from openpyxl import load_workbook

SAMPLES = r'D:\dsh\计价软件\samples\白改黑'
files = sorted(glob.glob(os.path.join(SAMPLES, '**', '*.xls*'), recursive=True))
print('xls 数', len(files))
n_t12 = n_note = 0
for f in files[:40]:
    try:
        wb = load_workbook(f, data_only=True)
    except Exception as e:
        print('  跳过 %s（%s）' % (os.path.basename(f), str(e)[:40]))
        continue
    for ws in wb.worksheets:
        title = str(getattr(ws, 'title', ''))
        if '12' not in title:
            continue
        rows = b.parse_t12(ws)
        n_t12 += len(rows)
        bad = [r for r in rows if str(r['seq']).startswith('注') or '不汇总' in str(r['seq'])]
        n_note += len(bad)
        print('%-46s %-18s 行 %d  伪行 %d' % (os.path.basename(f)[:46], title[:18], len(rows), len(bad)))
print('\n合计：表-12 行 %d，伪行 %d' % (n_t12, n_note))
