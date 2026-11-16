# -*- coding: utf-8 -*-
"""gccp_xlsx：表头别名（GBQ4 导出件写「编码/名称/合价」，广联达报表写「项目编码/项目名称/综合合价」）。
仍是一套解析，只把列名匹配放宽到别名。"""
p = r'tools\import_\gccp_xlsx.py'
s = open(p, encoding='utf-8-sig').read()

old = '''HEADER_KEYS = ("项目编码", "项目名称", "计量单位", "工程量", "综合单价", "综合合价")'''
new = '''HEADER_KEYS = ("项目编码", "项目名称", "项目特征描述", "计量单位", "工程量", "综合单价", "综合合价")
# 同义列名（GBQ4 导出的 BIFF8 件写「编码 / 名称 / 单位 / 合价」，广联达报表写全称）。
# 只放宽“找列”这一步，分节与编码判定仍是同一份实现。
HEADER_ALIASES = {
    "项目编码": ("项目编码", "编码", "清单编码"),
    "项目名称": ("项目名称", "名称", "清单名称"),
    "项目特征描述": ("项目特征描述", "项目特征", "特征描述"),
    "计量单位": ("计量单位", "单位"),
    "工程量": ("工程量", "数量"),
    "综合单价": ("综合单价", "单价"),
    "综合合价": ("综合合价", "合价", "金额"),
}'''
assert old in s
s = s.replace(old, new, 1)

old2 = '''            for key in HEADER_KEYS:
                if name == key and key not in colmap:
                    colmap[key] = idx'''
new2 = '''            for key in HEADER_KEYS:
                if key in colmap:
                    continue
                if name == key or name in HEADER_ALIASES.get(key, ()):
                    colmap[key] = idx'''
assert old2 in s
s = s.replace(old2, new2, 1)

# 表头识别同样放宽（原来只认全称）
old3 = '''        if "项目编码" in texts and "项目名称" in texts:'''
new3 = '''        codes = [t for t in texts if t in HEADER_ALIASES["项目编码"]]
        names = [t for t in texts if t in HEADER_ALIASES["项目名称"]]
        if codes and names:'''
assert old3 in s
s = s.replace(old3, new3, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('别名已加，AST OK')
