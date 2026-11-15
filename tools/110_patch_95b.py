# -*- coding: utf-8 -*-
"""修 95 的报告句：用最终状态计数（3,211 行零价/空价改判），不再用本次变化数。"""
import io

p = r"D:\dsh\计价软件\tools\95_zero_price_fix.py"
s = io.open(p, encoding='utf-8').read()
s = s.replace(
    "rep.write('本轮修正：上一版有 **3,202 行 `price=0`**（外加 9 行价格为空但原标「有价」）共 **%d 行**被标成「有价-*」，已全部改判；' % (fixed + 9))",
    "n_zero_status = sum(1 for r in rows if r['价格状态'] == '待询价(零价源)')\n"
    "rep.write('本轮修正：**3,202 行 `price=0`**（外加 9 行价格为空但原标「有价」），共 **%d 行**已改判为「待询价(零价源)」；' % n_zero_status)")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched:', 'n_zero_status' in s)
