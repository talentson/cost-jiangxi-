# -*- coding: utf-8 -*-
"""紧凑统计：每个 .gcs 里 (标签 -> 出现次数, 其中 +46 能解析出定额编号的条数)。
用于判断哪些文件的表-01 行记录布局与主线不同。"""
import os, re
from collections import Counter, defaultdict

ROOT = r'D:\dsh\计价软件\samples'
CODE_RE = re.compile(r'^[A-Z]?\d{1,2}-\d{1,3}')


def s_at(d, off, maxlen=40):
    if off < 0 or off >= len(d):
        return ''
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        return d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''


for dd in ('40#', '兴丰和园5#'):
    for fn in sorted(os.listdir(os.path.join(ROOT, dd))):
        if not fn.lower().endswith('.gcs'):
            continue
        d = open(os.path.join(ROOT, dd, fn), 'rb').read()
        tot = Counter()
        ok = Counter()
        for i in range(len(d) - 3):
            if d[i] != 2:
                continue
            b1, b2 = d[i + 1], d[i + 2]
            if 97 <= b1 <= 122 and 97 <= b2 <= 122:
                t = chr(b1) + chr(b2)
                tot[t] += 1
                if CODE_RE.match(s_at(d, i + 46, 30)):
                    ok[t] += 1
        main = {t: (tot[t], ok[t]) for t in ('ax', 'ay', 'bx', 'by')}
        print('%-40s %s  其它标签数=%d' % (fn, main, len([t for t in tot if t not in ('ax', 'ay', 'bx', 'by')])))
