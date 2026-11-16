# -*- coding: utf-8 -*-
def show(p, a, b, tag):
    print('===== %s (%s %d-%d) =====' % (tag, p, a, b))
    src = open(p, encoding='utf-8-sig').read().splitlines()
    for i in range(a-1, min(b, len(src))): print('%4d %s' % (i+1, src[i].rstrip()[:150]))
    print()
show(r'tools\interface\p5_gen_v35.py', 96, 120, 'v35 summarize')
show(r'tools\interface\p5_gen_v35.py', 222, 240, 'v35 B1')
show(r'tools\interface\p5_gen_from_engine.py', 236, 262, 'from_engine B1')
show(r'tools\demo_run.py', 60, 110, 'demo_run 断言')
