# -*- coding: utf-8 -*-
import os, re
for f in sorted(os.listdir('tests')):
    if not f.endswith('.py'): continue
    src = open(os.path.join('tests', f), encoding='utf-8').read()
    hits = [l.strip() for l in src.splitlines() if re.search(r"'(fee|summarize|total)'|\"fee\"|summarize|total", l)]
    print('%-34s %d 行，相关 %d 处' % (f, src.count(chr(10)), len(hits)))
    for h in hits[:4]: print('     ', h[:120])
