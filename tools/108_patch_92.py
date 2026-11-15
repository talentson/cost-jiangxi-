# -*- coding: utf-8 -*-
"""补 92 报告：未关联 17 条列明（sid 超出子目索引内部ID上限，非解析断点）。"""
import io

p = r"D:\dsh\计价软件\tools\92_conv_link_v2.py"
s = io.open(p, encoding='utf-8').read()

old = "rep.write('3. 仍需人工确认的只剩：房建装饰 2017 的 71 条（无子目索引记录）+ 同一子目多规则时的取舍。\\n')"
new = ("rep.write('3. 未挂上子目的换算：换算索引层 71 条（房建 2017）指向的 sid 超出该册子目索引内部ID上限（3,339），'\n"
       "          '去重后落表 17 条，全部标「待核实·子目未索引」，明细见下节。\\n')\n"
       "rep.write('4. 同一子目多条规则时选哪条，属业务选择，不是数据缺失。\\n')")
s = s.replace(old, new)

anchor = "rep.write('\\n## 对引擎的影响\\n\\n')"
add = '''rep.write('### 未关联 17 条逐条（sid 超出该册子目索引 ID 上限）\\n\\n')
rep.write('| 册 | sid | 换算规则 | 系数 |\\n|---|---|---|---|\\n')
for r in linked:
    if r[11] == 'N':
        rep.write('| %s | %s | %s | %s |\\n' % (r[1][:22], r[2], (r[7] or '')[:40], r[9]))
rep.write('\\n> 2004 建筑装饰子目索引 ID 上限 7,422（7,258 条，文件已到 EOF）；房建装饰 2017 上限 3,339（3,114 条，文件已到 EOF）。\\n')
rep.write('> 结论：这些换算指向的定额子目**未进入子目索引**（未启用/停用/被裁掉），不是文法没解完，也不是「无官方关联」。\\n\\n')
'''
s = s.replace(anchor, add + anchor)
io.open(p, 'w', encoding='utf-8').write(s)
print('patched 92:', '未关联 17 条逐条' in s)
