# -*- coding: utf-8 -*-
"""页面内出件（后台任务）自测：门禁 / 真出件 / 并发拒绝 / 留痕 / 页面入口。

先起服务（8765），再跑本脚本；退出码 0 = 全过。
真出件那一步会跑 `gen_real_audit.py`（含 LibreOffice 转换，约 30–60 秒），
产物落 `out\\reports\\real_audit\\合盛路`（与命令行同源，不额外造数）。
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
BASE = os.environ.get("JXJIA_BASE", "http://127.0.0.1:8765")
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
REAL = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
# 样例可由 tools\web\make_selftest_fixtures.py 重建；None = 用 main() 里的默认路径
_FIX = os.path.join(WS, "out", "_selftest_fixtures")
DEMO = os.environ.get("JXJIA_SELFTEST_DEMO") or (
    os.path.join(_FIX, "demo_project")
    if os.path.isdir(os.path.join(_FIX, "demo_project")) else None)
OK, BAD, SKIPPED = [], [], []


def skip(name, why, kind="unknown"):
    """判不了就 SKIP：unknown → INCOMPLETE/exit 3；na → PASS_WITH_SKIP_NA/exit 0。"""
    SKIPPED.append((name, why, kind))
    print("%-52s %s %s" % (name, "SKIP-" + kind.upper(), why))


def call(path, body=None, method=None, timeout=60):
    url = path if path.startswith("http") else BASE + path
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        method = method or "POST"
    req = urllib.request.Request(url, data=data, headers=headers, method=method or "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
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
    """错误信封两种形态都取：{detail} 或 {ok:false,error:{message,hint}}。"""
    if not isinstance(d, dict):
        return ""
    if d.get("detail"):
        det = d["detail"]
        if isinstance(det, str):
            return det
        return str(det)
    er = d.get("error") or {}
    return (er.get("message") or "") + " " + (er.get("hint") or "")


def describe_demo(path):
    """报出实际用的是哪份样例（fixture/legacy/缺失），不让 PASS 掩盖输入来源。"""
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


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


DEMO_ACTUAL = None


def main():
    global DEMO_ACTUAL
    DEMO_ACTUAL = DEMO or os.path.join(WS, "out", "demo_project")
    # 报出实际输入：PASS 必须能读出用的是哪份样例
    print("SAMPLES / 实际使用的样例：")
    print("  DEMO = " + describe_demo(DEMO_ACTUAL))
    print("")
    # 1) 页面入口
    code, html = call("/")
    chk("报表页含出件面板", code == 200 and 'id="btn-gen-audit"' in html and 'id="gen-box"' in html, str(code))
    chk("面板有进度条与日志容器", 'id="gen-bar"' in html and 'id="gen-log"' in html)
    chk("两个按钮文案可读", "生成真实审核报告" in html and "按口径出件" in html)

    # 2) 门禁：非真实工程不许出「真实审核报告」
    demo = DEMO_ACTUAL
    if os.path.isdir(demo):
        code, d = jcall("/api/report/generate", {"dir": demo, "kind": "audit"})
        chk("非真实工程出审核报告被拒（400 可读）",
            code == 400 and "真实" in msg(d), "%s %s" % (code, str(d)[:120]))
    else:
        skip("非真实工程出审核报告被拒（400 可读）",
             "无 demo_project 样例 —— 先跑 tools\\\\web\\\\make_selftest_fixtures.py，或用 JXJIA_SELFTEST_DEMO 指定；这条没验，不给 PASS")

    # 3) 门禁：非法 kind
    code, d = jcall("/api/report/generate", {"dir": REAL, "kind": "boom"})
    chk("非法出件类型被拒（400）", code == 400 and "audit" in msg(d), str(code))

    # 4) 未知任务号 → 404 可读
    code, d = jcall("/api/report/job?id=NOPE")
    chk("未知任务号 404 可读", code == 404 and "任务不存在" in msg(d), str(code))

    # 5) 真出件：合盛路审核报告
    code, d = jcall("/api/report/generate", {"dir": REAL, "kind": "audit"})
    if code != 200:
        chk("真出件任务已起（200）", False, "%s %s" % (code, str(d)[:160]))
        return finish()
    job = d["job"]
    chk("真出件任务已起（200）", code == 200 and job.get("state") == "running"
        and job.get("kind") == "audit", str(job.get("state")))
    chk("任务命令行可追溯（cmd 带 gen_real_audit）",
        "gen_real_audit" in (job.get("cmd") or ""), str(job.get("cmd"))[:120])

    # 6) 并发：同工程再点一次应 409
    code2, d2 = jcall("/api/report/generate", {"dir": REAL, "kind": "audit"})
    running = job.get("state") == "running"
    chk("同工程并发出件被拒（409 或已跑完）",
        (code2 == 409 and "正在出件" in msg(d2)) or (not running and code2 == 200),
        "%s %s" % (code2, str(d2)[:120]))

    # 7) 轮询到结束
    last = None
    t0 = time.time()
    while time.time() - t0 < 900:
        code, d = jcall("/api/report/job?id=" + urllib.parse.quote(job["id"]))
        if code != 200:
            chk("轮询任务状态（200）", False, str(code))
            return finish()
        last = d["job"]
        if last["state"] != "running":
            break
        time.sleep(1.5)
    chk("任务在 15 分钟内结束", last and last["state"] in ("ok", "fail"), str(last and last["state"]))
    chk("出件成功（rc=0）", bool(last) and last.get("rc") == 0,
        str(last and last.get("error")))
    chk("进度到 100", bool(last) and last.get("progress") == 100, str(last and last.get("progress")))
    chk("过程有日志行（页面不白屏）", bool(last) and len(last.get("log") or []) >= 2,
        str(len((last or {}).get("log") or [])))
    arts = (last or {}).get("artifacts") or []
    chk("本次产出非空", len(arts) >= 1, str(len(arts)))
    chk("产出里有 PDF", any(a["name"].lower().endswith(".pdf") for a in arts),
        str([a["name"] for a in arts][:5]))
    chk("产物落在 out\\reports 下",
        all(os.path.abspath(a["path"]).startswith(os.path.join(os.path.abspath(WS), "out", "reports"))
            for a in arts), str(arts[:2]))

    # 8) 留痕
    log = os.path.join(WS, "out", "web_edit_audit.log")
    txt = ""
    if os.path.exists(log):
        with io.open(log, encoding="utf-8", errors="replace") as f:
            txt = f.read()
    chk("出件动作写 web_edit_audit.log（START + 结果）",
        "generate-report" in txt and "job=%s" % job["id"] in txt, str(len(txt)))
    chk("留痕带 kind 与 rc",
        ("kind=audit" in txt) and ("rc=0" in txt), "kind/rc 未同时出现")

    # 9) 产物列表可读回
    code, r = jcall("/api/reports")
    chk("/api/reports 能列出产物", code == 200 and r.get("count", 0) >= 1, str(r.get("count")))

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
    print("WEB_REPORT_SELFTEST=%s pass=%d fail=%d skip=%d（na %d / unknown %d）"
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
