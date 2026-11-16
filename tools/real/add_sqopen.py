# -*- coding: utf-8 -*-
"""立 tools/lib/sqopen.py::open_ro()（Path.as_uri，天然处理 # ? % 与空格），并在引擎侧收敛使用。"""
import os
os.makedirs(r'tools\lib', exist_ok=True)
open(r'tools\lib\__init__.py', 'w', encoding='utf-8').write('')
open(r'tools\lib\sqopen.py', 'w', encoding='utf-8', newline='\n').write('''# -*- coding: utf-8 -*-
"""只读打开 SQLite 的唯一入口。

为什么需要：`"file:%s?mode=ro" % path.replace("\\\\","/")` 这种拼法在路径含
`#` `?` `%` 或空格时会静默打开**另一个库**。2026-11-16 实测：`闭环_19#钢梯/project.db`
被读成 0 页空库，两轮误判成「库坏了」，实际 `#` 后整段被当 URI fragment 丢掉。

用法：
    from tools.lib.sqopen import open_ro
    con = open_ro(path)          # 只读，行工厂 Row，未开就抛（不新建空库）
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def open_ro(path, row_factory=True):
    """以只读模式打开既有库；文件不存在直接抛 FileNotFoundError（绝不新建）。"""
    p = Path(path).resolve()
    if not p.exists():
        raise FileNotFoundError(str(p))
    # Path.as_uri() 会做 percent-encode：# → %23，空格 → %20，避免被 URI 语法切开。
    con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    if row_factory:
        con.row_factory = sqlite3.Row
    return con


def page_count(path) -> int:
    con = open_ro(path, row_factory=False)
    try:
        return con.execute("pragma page_count").fetchone()[0]
    finally:
        con.close()


def is_healthy(path) -> bool:
    """库完整性：page_count>0 且 sqlite_master 非空。空库/半写库一律 False。"""
    try:
        con = open_ro(path, row_factory=False)
    except Exception:
        return False
    try:
        return (con.execute("pragma page_count").fetchone()[0] > 0
                and con.execute("select count(*) from sqlite_master").fetchone()[0] > 0)
    finally:
        con.close()
''')
# quota_lib 改用 open_ro
p = r'tools\engine\quota_lib.py'
s = open(p, encoding='utf-8-sig').read()
s = s.replace('''def _db():
    if not os.path.exists(DB_PATH):
        return None
    # 路径须 percent-encode：`#` 在 URI 里是 fragment 分隔符，不转义会把路径截断成另一个库
    # （2026-11-16 实测：含 `#` 的工程目录被读成 0 页空库）。
    uri = "file:%s?mode=ro" % urllib.parse.quote(DB_PATH.replace("\\\\", "/"), safe="/:")
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con''', '''def _db():
    if not os.path.exists(DB_PATH):
        return None
    # 统一走 tools/lib/sqopen.open_ro（Path.as_uri，天然处理 # ? % 与空格）
    from sqopen import open_ro
    return open_ro(DB_PATH)''')
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('sqopen.py 已建；quota_lib 改用 open_ro')
