# -*- coding: utf-8 -*-
"""编辑类命令补机器可读输出 OP_JSON（界面 W3 挂定额要解析），含 before/after 与 log_id。"""
p = r'tools\cli.py'
s = open(p, encoding='utf-8-sig').read()

# ① _oplog 返回 log id
import re
m = re.search(r'def _oplog\(([^)]*)\):\n(.*?)(?=\ndef )', s, re.S)
print('_oplog 现状片段：', (m.group(0)[:280] if m else '未找到'))
