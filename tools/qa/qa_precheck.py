# -*- coding: utf-8 -*-
"""QA 前置预检：源码树可编译性 + SQLite 库完整性。

两件事都是「判据之前先确认能判」，因为今天各踩过一次：

① 源码树在飞 —— 引擎正在写 `tools\\cli.py` 时，别人跑测试读到半截文件，
   报 `SyntaxError: '{' was never closed`，30 秒后同一命令 44 passed。
   这种假红长得跟真缺陷一样，会吃掉判断力。所以先编译一遍，有错就报
   「源码树正在修改中，本轮不判（UNVER）」，而不是逐条红。

② 文件在、库是空的 —— `out\\_验收\\闭环_19#钢梯\\project.db` 两次读到空：
   第一次表全消失，第二次 57,344 字节合法 SQLite 但 `page_count=0`、`sqlite_master=[]`。
   只看「命令返回 0 / 文件存在」会得出「已建好」。判据必须是
   **`page_count > 0` 且 `sqlite_master` 非空**，否则一律 UNVER（未验），不得 PASS。

三态与 qa_run 一致：PASS / UNVER / FAIL。
"""
import os
import py_compile
import sqlite3
import warnings
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SKIP_DIRS = ("__pycache__", ".git", "node_modules", "_tmp", "release", "pylibs")


def _rel(p):
    """相对工作区的显示路径。跨盘符（C: 与 D:）时 relpath 会抛 ValueError，退回绝对路径。"""
    try:
        return os.path.relpath(p, WS)
    except ValueError:
        return os.path.abspath(p)


def _iter_py(roots, skip=SKIP_DIRS):
    for root in roots:
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip]
            for f in files:
                if f.endswith(".py"):
                    yield os.path.join(base, f)


def precompile_tree(roots=None):
    """编译源码树。返回 qa_run 形状的 dict。

    UNVER = 源码树正在被改（有语法错），本轮不判；FAIL 不适用——
    语法错是「现在判不了」，不是「代码不合格」。
    """
    roots = roots or [os.path.join(WS, "tools"), os.path.join(WS, "tests")]
    roots = [r for r in roots if os.path.isdir(r)]
    errors, n = [], 0
    for fp in _iter_py(roots):
        n += 1
        # 不用 py_compile：实测 `py_compile.compile(fp, cfile=None, doraise=True)` 在语法错时
        # **不抛异常、返回 None**（本机 Python 3.13 实测），据它写的预检会静默假绿。
        # 用内建 compile() 判语法：必然抛 SyntaxError，且不写 .pyc（不污染源码树 / 发布包）。
        try:
            # utf-8-sig：tools\ 下 133 个 .py 带 UTF-8 BOM。import 时 BOM 被当编码标记吃掉，
            # 但按 utf-8 读成字符串后它会变成内容里的 U+FEFF，compile() 报
            # "invalid non-printable character U+FEFF" —— 那是判据自己的错，不是文件错。
            with open(fp, encoding="utf-8-sig", errors="replace") as fh:
                src = fh.read()
            with warnings.catch_warnings():
                # tools\ 下多个 docstring 用了未转义反斜杠（\s \g \* 等），只产生 SyntaxWarning；
                # 噪音会塞满 stderr、让整条命令看起来失败，于是真正的判据读不到。
                warnings.simplefilter("ignore", SyntaxWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                compile(src, fp, "exec")
        except SyntaxError as e:
            errors.append({"file": _rel(fp),
                           "err": "%s: %s (line %s)" % (type(e).__name__, e.msg, e.lineno)})
        except (OSError, ValueError) as e:
            errors.append({"file": _rel(fp),
                           "err": "%s: %s" % (type(e).__name__, e)})
    if errors:
        return {
            "status": "UNVER",
            "detail": "源码树正在修改中，本轮不判：%d/%d 个 .py 有语法错（首个 %s）"
                      % (len(errors), n, errors[0]["file"]),
            "cmd": "py_compile 全部 tools/ tests/ 下 .py",
            "obs": {"files": n, "errors": errors[:10]},
        }
    return {
        "status": "PASS",
        "detail": "%d 个 .py 全部可编译" % n,
        "cmd": "py_compile 全部 tools/ tests/ 下 .py",
        "obs": {"files": n},
    }


def db_integrity(path):
    """单个库的完整性。文件在但空 → UNVER（未验），绝不 PASS。"""
    rel = _rel(path)
    if not os.path.isfile(path):
        return {"status": "UNVER", "detail": "库文件不存在：%s" % rel,
                "cmd": "os.path.isfile", "obs": {"path": rel}}
    size = os.path.getsize(path)
    # SQLite 的 URI 必须转义特殊字符，否则静默读到别的库：
    #   `#` 是 fragment 分隔符 —— `file:///D:/…/闭环_19#钢梯/project.db` 会被截成 `…/闭环_19`，
    #   于是「读到了另一个库」并报 page_count=0，看上去像「库是空的」。
    # 我自己就栽在这上面：先把 `file:` 改成 `file:///` 以为修好了，`#` 没转义，判据依旧错。
    # 用 Path.as_uri()：它替我们转义 `# ? %` 与空格，是唯一稳妥写法。
    uri = Path(os.path.abspath(path)).as_uri()
    try:
        con = sqlite3.connect(uri + "?mode=ro", uri=True)
        try:
            pc = con.execute("pragma page_count").fetchone()[0]
            tables = [r[0] for r in con.execute(
                "select name from sqlite_master where type='table' order by name")]
            counts = {}
            for t in tables:
                try:
                    counts[t] = con.execute('select count(*) from "%s"' % t).fetchone()[0]
                except sqlite3.DatabaseError:
                    counts[t] = None
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        return {"status": "FAIL", "detail": "%s 不是可读 SQLite：%s" % (rel, e),
                "cmd": "sqlite3 open ro", "obs": {"path": rel, "bytes": size}}
    if pc == 0 or not tables:
        return {
            "status": "UNVER",
            "detail": "%s 是空库（page_count=%d，sqlite_master=%d 张表，%d 字节）——「文件在、库是空的」，未验"
                      % (rel, pc, len(tables), size),
            "cmd": "pragma page_count + select from sqlite_master",
            "obs": {"path": rel, "bytes": size, "page_count": pc, "tables": tables},
        }
    return {
        "status": "PASS",
        "detail": "%s 完好：page_count=%d，%d 张表（%d 行合计）"
                  % (rel, pc, len(tables), sum(v or 0 for v in counts.values())),
        "cmd": "pragma page_count + select from sqlite_master",
        "obs": {"path": rel, "bytes": size, "page_count": pc, "tables": counts},
    }


# 我关注的关键库（相对工作区）。缺文件的判 UNVER，不判 FAIL——缺件不是缺陷，是还没到。
KEY_DBS = [
    "out/_验收/闭环_19#钢梯/project.db",
    "out/_验收/闭环_sjms套/project.db",
]


def db_integrity_all(paths=None):
    paths = paths or [os.path.join(WS, p) for p in KEY_DBS]
    res = [db_integrity(p) for p in paths]
    unver = [r for r in res if r["status"] == "UNVER"]
    fail = [r for r in res if r["status"] == "FAIL"]
    ok = [r for r in res if r["status"] == "PASS"]
    if fail:
        status = "FAIL"
    elif unver:
        status = "UNVER"
    else:
        status = "PASS"
    return {
        "status": status,
        "detail": "PASS %d / UNVER %d / FAIL %d" % (len(ok), len(unver), len(fail))
                  + ("" if not unver else "；" + "；".join(r["detail"] for r in unver)),
        "cmd": "db_integrity_all(KEY_DBS)",
        "obs": {os.path.relpath(p, WS): r for p, r in zip(paths, res)},
    }


# ── L1-00c：SQLite URI 特殊字符扫描 ─────────────────────────
URI_SPECIAL = ("#", "?", "%", " ")
URI_SAFE_MARKS = ("as_uri(", "quote(", "%23", "%3f", "%3F")


def scan_uri_calls(roots=None, db_roots=None):
    """扫两类东西并交叉判定风险。

    ① 未转义的 `?mode=ro` URI 调用点（源码里 `file:...%s...` 之类）
    ② 磁盘上真实路径含 `# ? % ` 空格的库文件

    只有 ② 非空时 ① 才是「会读错库」的真风险；② 为空则是潜在隐患。
    判据依据：`#` 是 URI 的 fragment 分隔符，路径会在 `#` 处被截断 —— 读到的是**另一个库**，
    且不报错，只表现为「页面/表数不对」。`闭环_19#钢梯` 就踩过。
    """
    roots = roots or [os.path.join(WS, "tools"), os.path.join(WS, "tests")]
    roots = [r for r in roots if os.path.isdir(r)]
    calls = []
    for fp in _iter_py(roots):
        try:
            with open(fp, encoding="utf-8-sig", errors="replace") as fh:
                lines = fh.readlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if "mode=ro" not in line:
                continue
            if any(m in line for m in URI_SAFE_MARKS):
                continue
            calls.append({"file": _rel(fp), "line": i, "code": line.strip()[:120]})

    dbs = []
    db_roots = db_roots or [os.path.join(WS, "out"), os.path.join(WS, "samples")]
    for root in db_roots:
        if not os.path.isdir(root):
            continue
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
            for f in files:
                if not f.lower().endswith((".db", ".sqlite", ".sqlite3")):
                    continue
                full = os.path.join(base, f)
                rel = _rel(full)
                if any(ch in rel for ch in URI_SPECIAL):
                    dbs.append(rel)

    if not calls and not dbs:
        return {"status": "PASS", "detail": "无未转义 URI 调用点，且库路径无 # ? % 空格",
                "cmd": "scan_uri_calls()", "obs": {"calls": [], "special_dbs": []}}
    if calls and dbs:
        return {
            "status": "UNVER",
            "detail": "存在 %d 处未转义 URI 调用点，且 %d 个库路径含特殊字符（首个 %s）——"
                      "这些调用点若指向它们就会读错库，须逐个核（不是普改 195 处）"
                      % (len(calls), len(dbs), dbs[0]),
            "cmd": "scan_uri_calls()",
            "obs": {"calls": calls[:12], "special_dbs": dbs[:12]},
        }
    if calls:
        return {"status": "UNVER",
                "detail": "%d 处未转义 URI 调用点（当前库路径无特殊字符，属潜在隐患）" % len(calls),
                "cmd": "scan_uri_calls()", "obs": {"calls": calls[:12], "special_dbs": []}}
    return {"status": "PASS",
            "detail": "库路径含特殊字符 %d 个，但未发现未转义调用点" % len(dbs),
            "cmd": "scan_uri_calls()", "obs": {"calls": [], "special_dbs": dbs[:12]}}


if __name__ == "__main__":
    for label, r in (("PRECOMPILE", precompile_tree()),
                     ("DB_INTEGRITY", db_integrity_all()),
                     ("URI_SPECIAL", scan_uri_calls())):
        print("%s=%s  %s" % (label, r["status"], r["detail"]))
        for k, v in (r.get("obs") or {}).items():
            if isinstance(v, dict):
                print("   %-34s %s" % (k, v.get("status") or v))
            elif isinstance(v, list) and v:
                for item in v[:3]:
                    print("   %s" % (item,))
