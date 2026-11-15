# -*- coding: utf-8 -*-
"""页内导入清单自测：门禁 / 真导入（CSV）/ 三条硬校验回显 / 留痕 / 清理。

先起服务（8765），再跑本脚本；退出码 0 = 全过。
导入会新建一个 `out\\projects\\local\\<名>-<时间戳>` 工程，跑完删掉，不留测试工程。
"""
import base64
import io
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
BASE = os.environ.get("JXJIA_BASE", "http://127.0.0.1:8765")
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
REAL = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
# 样例可由 tools\web\make_selftest_fixtures.py 重建；优先用 fixture，回落历史残留路径
_FIX = os.path.join(WS, "out", "_selftest_fixtures")
DEMO = (os.environ.get("JXJIA_SELFTEST_DEMO")
        or (os.path.join(_FIX, "demo_project")
            if os.path.isdir(os.path.join(_FIX, "demo_project")) else None)
        or os.path.join(WS, "out", "demo_project"))
XLSX_SAMPLE = (os.environ.get("JXJIA_SELFTEST_XLSX")
               or (os.path.join(_FIX, "审减对比表_最小样例.xlsx")
                   if os.path.exists(os.path.join(_FIX, "审减对比表_最小样例.xlsx")) else None)
               or os.path.join(WS, "out", "reports", "real_audit", "合盛路", "审减对比表_合盛路.xlsx"))
OK, BAD, SKIPPED = [], [], []   # SKIPPED: [(name, why, kind)]


def skip(name, why, kind="unknown"):
    """判不了就 SKIP：unknown → INCOMPLETE/exit 3；na（本场景不适用）→ PASS_WITH_SKIP_NA/exit 0。"""
    SKIPPED.append((name, why, kind))
    print("%-52s %s %s" % (name, "SKIP-" + kind.upper(), why))

CSV = """编码,名称,单位,工程量
040203006001,沥青混凝土路面,m2,1200.5
040101001001,挖一般土方,m3,320
041001001001,拆除路面,m2,80
"""


def call(path, body=None, method=None):
    url = path if path.startswith("http") else BASE + path
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        method = method or "POST"
    req = urllib.request.Request(url, data=data, headers=headers, method=method or "GET")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def jcall(path, body=None, method=None):
    code, text = call(path, body, method)
    try:
        return code, json.loads(text)
    except Exception:
        return code, {"_raw": text}


def msg(d):
    if not isinstance(d, dict):
        return ""
    if d.get("detail"):
        det = d["detail"]
        return det if isinstance(det, str) else str(det)
    er = d.get("error") or {}
    return (er.get("message") or "") + " " + (er.get("hint") or "")


def describe_demo(path):
    """报出样例实际用的是哪一份：来源（fixture/legacy）、条数、mtime。缺失也要说清。"""
    if not path or not os.path.isdir(path):
        return "缺失（unknown → 不给 PASS）"
    src = "fixture" if os.path.abspath(path).startswith(os.path.abspath(_FIX)) else "legacy"
    pdb = os.path.join(path, "project.db")
    n = "?"
    try:
        import sqlite3
        con = sqlite3.connect("file:" + pdb.replace("\\", "/") + "?mode=ro", uri=True)
        n = con.execute("select count(*) from boq_item").fetchone()[0]
        con.close()
    except Exception as e:
        n = "读不到(%s)" % str(e)[:40]
    import time as _t
    mt = _t.strftime("%m-%d %H:%M:%S", _t.localtime(os.path.getmtime(pdb))) if os.path.exists(pdb) else "—"
    return "%s（%s，%s 条，mtime %s）" % (path, src, n, mt)


def describe_xlsx(path):
    if not path or not os.path.exists(path):
        return "缺失（unknown → 不给 PASS）"
    src = "fixture" if os.path.abspath(path).startswith(os.path.abspath(_FIX)) else "legacy"
    import time as _t
    return "%s（%s，%d 字节，mtime %s）" % (
        path, src, os.path.getsize(path),
        _t.strftime("%m-%d %H:%M:%S", _t.localtime(os.path.getmtime(path))))


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def b64(s):
    if isinstance(s, str):
        s = s.encode("utf-8")
    return base64.b64encode(s).decode("ascii")


def main():
    # 报出实际输入：同一个 PASS 若用了不同样例，读者必须看得出来
    print("SAMPLES / 实际使用的样例：")
    print("  DEMO = " + describe_demo(DEMO))
    print("  XLSX = " + describe_xlsx(XLSX_SAMPLE))
    print("")
    code, html = call("/")
    chk("工程页含「导入清单…」按钮", code == 200 and 'id="btn-import"' in html, str(code))
    chk("导入弹窗与结果容器在页面里",
        'id="impdlg"' in html and 'id="imp-result"' in html and 'id="imp-file"' in html)
    chk("弹窗给了两种落点（新建/当前空工程）",
        'value="new"' in html and 'value="current"' in html)

    # 门禁 1：真实工程不许被导入覆盖
    code, d = jcall("/api/import/file", {"name": "x.csv", "data_b64": b64(CSV),
                                         "target": "current", "dir": REAL})
    chk("真实工程导入被拒（400 可读）", code == 400 and "真实" in msg(d), "%s %s" % (code, msg(d)[:100]))

    # 门禁 2：非空工程不许覆盖
    if os.path.isdir(DEMO):
        code, d = jcall("/api/import/file", {"name": "x.csv", "data_b64": b64(CSV),
                                             "target": "current", "dir": DEMO})
        chk("非空工程导入被拒（400 说清会覆盖）",
            code == 400 and ("清单" in msg(d)), "%s %s" % (code, msg(d)[:100]))
    else:
        skip("非空工程导入被拒（400 说清会覆盖）",
             "无 demo_project 样例 —— 先跑 tools\\\\web\\\\make_selftest_fixtures.py，或用 JXJIA_SELFTEST_DEMO 指定；这条没验，不给 PASS")

    # 门禁 3：扩展名
    code, d = jcall("/api/import/file", {"name": "x.txt", "data_b64": b64("hello"),
                                         "target": "new"})
    chk("非法扩展名被拒（400）", code == 400 and (".csv" in msg(d) or ".xlsx" in msg(d)),
        "%s %s" % (code, msg(d)[:80]))

    # 门禁 4：空内容
    code, d = jcall("/api/import/file", {"name": "x.csv", "data_b64": "", "target": "new"})
    chk("空文件被拒（400）", code == 400 and "空" in msg(d), "%s %s" % (code, msg(d)[:80]))

    # 门禁 5：base64 不合法
    code, d = jcall("/api/import/file", {"name": "x.csv", "data_b64": "!!!notbase64!!!", "target": "new"})
    chk("非 base64 内容被拒（400）", code == 400, "%s %s" % (code, msg(d)[:80]))

    # 真导入：CSV → 新建工程
    code, d = jcall("/api/import/file", {"name": "界面导入自测.csv", "data_b64": b64(CSV),
                                         "target": "new", "project_name": "界面导入自测",
                                         "boq": "2013", "tax": "一般"})
    if code != 200:
        chk("CSV 导入成功（200）", False, "%s %s" % (code, msg(d)[:200]))
        return finish()
    chk("CSV 导入成功（200 + rc=0）", d.get("ok") is True and d.get("rc") == 0,
        "rc=%s out=%s" % (d.get("rc"), (d.get("output") or "")[-200:]))
    newdir = d.get("dir") or ""
    chk("落点是新建本地工程（out\\projects\\local 下）",
        "projects" in newdir and "local" in newdir, newdir)
    proj = d.get("project") or {}
    chk("清单条数 = 3", proj.get("items") == 3, str(proj))
    chk("工程分类 = local", proj.get("kind") == "local", str(proj.get("kind")))

    checks = d.get("checks") or []
    chk("三条硬校验都有回显", len(checks) == 3
        and all(c.get("name") and c.get("verdict") for c in checks), str(checks)[:200])
    chk("校验①有导入/拒收计数", "导入" in (checks[0].get("detail") or ""), str(checks[0]))

    # 新工程出现在列表，且能打开看到清单
    code, pj = jcall("/api/projects")
    chk("新工程出现在工程列表", any(x["dir"] == newdir for x in (pj.get("rows") or [])), newdir)
    code, rp = jcall("/api/project?regime=2013&dir=" + urllib.parse.quote(newdir))
    items = ((rp.get("project") or {}).get("items"))
    chk("打开新工程能看到 3 条清单", items == 3, str(items))

    # 留痕
    log = os.path.join(WS, "out", "web_edit_audit.log")
    txt = io.open(log, encoding="utf-8", errors="replace").read() if os.path.exists(log) else ""
    chk("导入动作写 web_edit_audit.log", "import-file" in txt and newdir in txt, str(len(txt)))
    chk("留痕带 rc 与目标标记", "target=" in txt and "rc=0" in txt)

    # xlsx 反向用例：审核报告表（审减对比）也能被解析成清单 → 必须给 WARN，不能只显示 PASS
    xlsx = XLSX_SAMPLE
    if os.path.exists(xlsx):
        with open(xlsx, "rb") as f:
            xb64 = base64.b64encode(f.read()).decode("ascii")
        code, dx = jcall("/api/import/file", {"name": "审减对比表_合盛路.xlsx", "data_b64": xb64,
                                              "target": "new", "project_name": "界面导入xlsx自测"})
        warns = [c for c in (dx.get("checks") or []) if c.get("verdict") == "WARN"]
        chk("报告类表导入时显式告警（不能只显示 PASS）",
            code == 200 and bool(warns)
            and ("审减对比" in ",".join(c.get("detail", "") for c in warns)), str(warns)[:200])
        chk("告警里说清「像报告不是清单」",
            any("报告" in (c.get("name", "") + c.get("detail", "")) for c in warns),
            str(warns)[:160])
        xdir = dx.get("dir") or ""
        if xdir and os.path.isdir(xdir):
            shutil.rmtree(xdir, ignore_errors=True)
        chk("失败用例建的工程已清理", not (xdir and os.path.exists(xdir)), xdir)
    else:
        skip("报告类表导入时显式告警（不能只显示 PASS）",
             "无报告类 xlsx 样例 —— 先跑 tools\\\\web\\\\make_selftest_fixtures.py，或用 JXJIA_SELFTEST_XLSX 指定；这条没验，不给 PASS")

    # 清理：删掉自测建的工程（只删自己建的）
    if newdir and os.path.isdir(newdir):
        shutil.rmtree(newdir, ignore_errors=True)
    chk("自测工程已清理（不留脏目录）", not os.path.exists(newdir), newdir)

    return finish()


def finish():
    _unk = [s for s in SKIPPED if s[2] == "unknown"]
    _na = [s for s in SKIPPED if s[2] == "na"]
    if BAD:
        status, rc = "FAIL", 1
    elif _unk:
        status, rc = "INCOMPLETE", 3
    elif _na:
        status, rc = "PASS_WITH_SKIP_NA", 0
    else:
        status, rc = "PASS", 0
    print("")
    print("WEB_IMPORT_SELFTEST=%s pass=%d fail=%d skip=%d（na %d / unknown %d）"
          % (status, len(OK), len(BAD), len(SKIPPED), len(_na), len(_unk)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    if SKIPPED:
        print("SKIPPED（未验）:")
        for _n, _w, _k in SKIPPED:
            print("  - [%s] %s —— %s" % (_k, _n, _w))
    return rc


if __name__ == "__main__":
    sys.exit(main())
