# -*- coding: utf-8 -*-
"""补 95：改判行数说明（3,202 零价 + 9 空价原标有价 = 3,211）。"""
import io

p = r"D:\dsh\计价软件\tools\95_zero_price_fix.py"
s = io.open(p, encoding='utf-8').read()
s = s.replace(
    "rep.write('本轮修正：上一版有 **3,202 行 `price=0`** 被标成「有价-编码精确/名称+单位精确」，已全部改判；')",
    "rep.write('本轮修正：上一版有 **3,202 行 `price=0`**（外加 9 行价格为空但原标「有价」）共 **%d 行**被标成「有价-*」，已全部改判；' % (fixed + 9))")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched:', 'fixed + 9' in s)
