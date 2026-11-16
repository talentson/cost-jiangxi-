# -*- coding: utf-8 -*-
"""修 quota_lib 与我的只读脚本：URI 里路径必须 percent-encode（# 会被当 fragment 截断）。"""
import re
p = r'tools\engine\quota_lib.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''import os
import sqlite3
from decimal import Decimal''', '''import os
import sqlite3
import urllib.parse
from decimal import Decimal''', 1)
old = '''    con = sqlite3.connect("file:%s?mode=ro" % DB_PATH.replace("\\\\", "/"), uri=True)'''
new = '''    # 路径须 percent-encode：`#` 在 URI 里是 fragment 分隔符，不转义会把路径截断成另一个库
    # （2026-11-16 实测：含 `#` 的工程目录被读成 0 页空库）。
    uri = "file:%s?mode=ro" % urllib.parse.quote(DB_PATH.replace("\\\\", "/"), safe="/:")
    con = sqlite3.connect(uri, uri=True)'''
assert old in s, 'quota_lib URI 行未匹配'
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('quota_lib 已修：URI percent-encode')

q = r'tools\real\rebuild_19_and_verify.py'
t = open(q, encoding='utf-8-sig').read()
t = t.replace('''import hashlib, json, os, shutil, sqlite3, subprocess, sys''',
              '''import hashlib, json, os, shutil, sqlite3, subprocess, sys, urllib.parse''', 1)
t = t.replace('''    con = sqlite3.connect('file:%s?mode=ro' % db.replace('\\\\', '/'), uri=True)''',
              '''    uri = 'file:%s?mode=ro' % urllib.parse.quote(db.replace('\\\\', '/'), safe='/')
    con = sqlite3.connect(uri, uri=True)''', 1)
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast; ast.parse(t); print('rebuild 读回脚本已修')
