# -*- coding: utf-8 -*-
"""修 quota_lib 的裸导入：优先 tools.lib.sqopen（WS 在 sys.path 上），单跑本模块时兜底。"""
p = r'tools\engine\quota_lib.py'
s = open(p, encoding='utf-8-sig').read()
old = '''def _db():
    if not os.path.exists(DB_PATH):
        return None
    # 统一走 tools/lib/sqopen.open_ro（Path.as_uri，天然处理 # ? % 与空格）
    from sqopen import open_ro
    return open_ro(DB_PATH)'''
new = '''def _open_ro(path):
    """只读打开：优先包路径导入；单独运行本模块时兜底把 tools/lib 挂上。

    不写裸 `from sqopen import ...`——WS 的 sys.path 只有 WS 与 WS\\tools\\engine，
    tools\\lib 不在其中，任何经 cli.py 的调用都会 ModuleNotFoundError（2026-11-16 实测）。
    """
    try:
        from tools.lib.sqopen import open_ro
    except ModuleNotFoundError:
        import sys as _sys
        _lib = os.path.join(WS, "tools", "lib")
        if _lib not in _sys.path:
            _sys.path.insert(0, _lib)
        from sqopen import open_ro
    return open_ro(path)


def _db():
    if not os.path.exists(DB_PATH):
        return None
    return _open_ro(DB_PATH)'''
assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('quota_lib 导入已修')
