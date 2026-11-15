# -*- coding: utf-8 -*-
"""修 133：行循环改为「连续 3 空行才停」，尽量收全多行定额。"""
import io

p = r"D:\dsh\计价软件\tools\133_sz_yl_full_loop.py"
s = io.open(p, encoding='utf-8').read()
old = """    rows = []
    start = fs + 7 * L
    for r in range(start, len(rec) - 8, L):"""
new = """    rows = []
    start = fs + 7 * L
    miss = 0
    for r in range(start, len(rec) - 8, L):"""
s = s.replace(old, new)
old2 = """        if not (0 < price < 1e6 and 0 < qty < 1e6):
            break"""
new2 = """        if not (0 < price < 1e6 and 0 < qty < 1e6):
            miss += 1
            if miss >= 3:
                break
            continue"""
s = s.replace(old2, new2)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', 'miss >= 3' in s)
