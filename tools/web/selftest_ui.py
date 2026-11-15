# -*- coding: utf-8 -*-
"""界面可用性自测（v0.2）：首屏引导 / 可读错误（不吐栈）/ 诊断包 / 新建项目。

先起服务（端口任选，默认 8790）：
  $env:JXJIA_WS='D:\\dsh\\计价软件'
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' -m uvicorn app:app --app-dir D:\\dsh\\计价软件\\tools\\web --port 8790
再跑：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\selftest_ui.py [BASE]
退出码 0 = 全过。
"""
import asyncio
import io
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("JXJIA_BASE", "http://127.0.0.1:8790")
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
OK, BAD = [], []
STACK_MARKS = ("Traceback (most recent call last)", 'File "', "sqlite3.", "pydantic")


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-50s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def call(path, body=None, method=None):
    """返回 (status, text)。4xx/5xx 也返回正文，不抛。"""
    url = path if path.startswith("http") else BASE + path
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        method = method or "POST"
    req = urllib.request.Request(url, data=data, headers=headers, method=method or "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def jget(path):
    code, text = call(path)
    return code, json.loads(text) if text.strip().startswith(("{", "[")) else {}


def no_stack(text):
    return not any(m in text for m in STACK_MARKS)


def main():
    # ---------- 首屏引导 ----------
    code, onb = jget("/api/onboarding")
    chk("onboarding 200", code == 200, str(code))
    ex = onb.get("example") or {}
    chk("引导：示例工程可用（真实合盛路）",
        ex.get("available") is True and ex.get("kind") == "real", json.dumps(ex, ensure_ascii=False)[:160])
    chk("引导：示例工程带清单/子目数", (ex.get("items") or 0) > 0, str(ex.get("items")))
    chk("引导：工程统计齐全（total/real/demo）",
        all(isinstance((onb.get("projects") or {}).get(k), int) for k in ("total", "real", "demo")),
        str(onb.get("projects")))
    notes = " ".join(onb.get("caliber_notes") or [])
    chk("引导：口径徽标含 2024 待核实 / 2017 未复算 / 待询价",
        "待核实" in notes and "未复算" in notes and "待询价" in notes, notes[:120])
    chk("引导：使用说明随包", (onb.get("docs") or {}).get("exists") is True, str(onb.get("docs")))
    chk("引导：新建项目根目录在 out 下",
        "projects" in ((onb.get("new_project") or {}).get("root") or ""), str(onb.get("new_project")))

    # ---------- 可读错误（404 / 403 / 422） ----------
    code, text = call("/api/project?dir=" + urllib.parse.quote("Z:\\不存在\\工程"))
    ok404 = False
    try:
        d = json.loads(text)
        er = d.get("error") or {}
        ok404 = (code == 404 and d.get("ok") is False and er.get("code") and er.get("message")
                 and er.get("hint"))
    except Exception:
        pass
    chk("404 走错误信封（code/message/hint）", ok404, text[:160])
    chk("404 正文不含 Python 栈", no_stack(text), text[:160])

    code, text = call("/api/file?path=" + urllib.parse.quote(os.path.join(WS, "tools", "cli.py")))
    chk("403 走错误信封且不含栈",
        code == 403 and '"ok":false' in text.replace(" ", "") and no_stack(text), text[:160])

    code, text = call("/api/quota/search?q=")
    chk("422 参数错误中文化（不出现英文 should have）",
        code == 422 and "不能为空" in text and "should have" not in text, text[:160])

    # ---------- 500 处理器：正文无栈 + 落错误日志 ----------
    sys.path.insert(0, HERE)
    import app as webapp  # noqa: E402

    from starlette.requests import Request

    scope = {"type": "http", "method": "GET", "path": "/api/boom", "headers": [],
             "query_string": b"", "http_version": "1.1", "scheme": "http",
             "server": ("127.0.0.1", 80), "client": ("127.0.0.1", 1),
             "root_path": "", "asgi": {"version": "3.0"}}
    try:
        try:
            raise RuntimeError("selftest-boom")  # 带真实 traceback，验证「日志有栈、页面无栈」
        except RuntimeError as boom:
            err = boom
        resp = asyncio.run(webapp._on_any_error(Request(scope), err))
        body = resp.body.decode("utf-8")
        j = json.loads(body)
        chk("500 处理器返回 E_INTERNAL", resp.status_code == 500
            and (j.get("error") or {}).get("code") == "E_INTERNAL", body[:160])
        chk("500 正文不含栈（只给诊断编号）",
            no_stack(body) and "selftest-boom" not in body, body[:160])
        rid = (j.get("error") or {}).get("diag_id") or ""
        logp = os.path.join(webapp.LOG_DIR, "err_%s.log" % rid)
        chk("500 落错误日志（diag_id 可追溯）", bool(rid) and os.path.exists(logp), logp)
        if os.path.exists(logp):
            with io.open(logp, encoding="utf-8", errors="replace") as f:
                t = f.read()
            chk("错误日志里有栈（页面无、日志有）",
                "Traceback" in t and "selftest-boom" in t, t[:120])
    except Exception as e:
        chk("500 处理器可调用", False, str(e))

    # ---------- 诊断包 ----------
    code, text = call("/api/diag/export", {"ui_state": {"page": "selftest", "dir": ""},
                                           "recent_errors": [{"code": "E_SELFTEST"}]})
    dj = json.loads(text) if text.strip().startswith("{") else {}
    chk("诊断包导出 200/ok", code == 200 and dj.get("ok") is True, text[:160])
    zp = dj.get("path") or ""
    chk("诊断包文件存在且非空", bool(zp) and os.path.exists(zp) and os.path.getsize(zp) > 800,
        "%s %s" % (zp, dj.get("bytes")))
    if os.path.exists(zp):
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
            man = z.read("MANIFEST.txt").decode("utf-8")
            env = z.read("env.txt").decode("utf-8")
        chk("诊断包含 manifest/env/health/projects/onboarding",
            all(k in names for k in ("MANIFEST.txt", "env.txt", "health.json",
                                     "projects.json", "onboarding.json")), str(names))
        chk("诊断包含前端状态 ui_state.json", "ui_state.json" in names, str(names))
        chk("诊断包不含工程库/定额库原件",
            not [n for n in names if n.endswith((".db", ".sqlite"))], str(names))
        chk("manifest 写明不含大文件", "不含" in man and len(man) > 100, man[:100])
        chk("env.txt 记 workspace 与 gld 路径", "workspace=" in env and "gld.sqlite=" in env, env[:120])

    code, text = call("/api/diag/list")
    j = json.loads(text) if text.strip().startswith("{") else {}
    chk("诊断包列表可读", code == 200 and j.get("count", 0) >= 1, text[:120])

    # ---------- 新建项目（建完即删，不留测试工程） ----------
    code, text = call("/api/new_project", {"name": "", "boq": "2013", "tax": "一般"})
    chk("新建项目：空名称被拒（400 可读）",
        code == 400 and "名称不能为空" in text, text[:160])
    code, text = call("/api/new_project", {"name": "界面自测工程", "boq": "2013", "tax": "一般"})
    nj = json.loads(text) if text.strip().startswith("{") else {}
    nd = nj.get("dir") or ""
    chk("新建项目成功（2013 一般）",
        code == 200 and os.path.exists(os.path.join(nd, "project.db")), text[:160])
    if nd and os.path.isdir(nd):
        code, text = call("/api/projects")
        pj = json.loads(text)
        chk("新工程出现在项目列表", any(x["dir"] == nd for x in pj["rows"]), nd)
        code, text = call("/api/project?regime=2013&dir=" + urllib.parse.quote(nd))
        npj = json.loads(text) if text.strip().startswith("{") else {}
        chk("新工程为空：清单 0 且不出总造价",
            (npj.get("project") or {}).get("items") == 0 and npj.get("total") is None,
            str((npj.get("project") or {}).get("items")))
        audit = os.path.join(WS, "out", "web_edit_audit.log")
        with io.open(audit, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        chk("界面动作留痕 web_edit_audit.log", any("create-project" in x and nd in x for x in lines),
            str(len(lines)))
        shutil.rmtree(nd, ignore_errors=True)

    code, text = call("/api/new_project", {"name": "坏口径", "boq": "2017", "tax": "一般"})
    chk("新建项目：非法口径被拒", code == 400 and "2013 或 2024" in text, text[:160])

    # ---------- 双口径出件面板（计价文书产出） ----------
    code, text = call("/api/caliber")
    cj = json.loads(text) if text.strip().startswith("{") else {}
    chk("双口径索引可用（caliber_data.json）", code == 200 and cj.get("available") is True, text[:160])
    if cj.get("available"):
        import re as _re
        chk("双口径同源 hash 8 位", bool(_re.match(r"^[0-9a-f]{8}$", str(cj.get("hash")))),
            str(cj.get("hash")))
        cals = {c["caliber"]: c for c in (cj.get("calibers") or [])}
        chk("双口径两套（2013/2024）", set(cals) == {"2013", "2024"}, str(list(cals)))
        chk("2013 口径=可出审定件 且 有产物",
            cals.get("2013", {}).get("issue_level") == "可出审定件"
            and cals["2013"]["pdf_count"] >= 9,
            str(cals.get("2013", {}).get("issue_level")) + " pdf=%s" % cals.get("2013", {}).get("pdf_count"))
        chk("2024 口径=不出审定件（页面据此显红标）",
            "不出审定件" in (cals.get("2024", {}).get("issue_level") or ""),
            str(cals.get("2024", {}).get("issue_level")))
        chk("产物目录固定在 out\\reports\\caliber",
            cj.get("root", "").endswith(os.path.join("out", "reports", "caliber")), str(cj.get("root")))
        chk("2024 金额模式=待核实（不出金额）",
            "待核实" in (cals.get("2024", {}).get("amount_mode") or ""),
            str(cals.get("2024", {}).get("amount_mode")))

    # ---------- 材料价覆盖率拆档（any ≠ 可用） ----------
    code, text = call("/api/material_coverage")
    mc = json.loads(text) if text.strip().startswith("{") else {}
    chk("材料价拆档可用（材料价覆盖率_拆档.json）", code == 200 and mc.get("available") is True,
        text[:160])
    if mc.get("available"):
        p = mc.get("pct") or {}
        chk("any_coverage 与可用覆盖率分开（any 更大）",
            p.get("any_coverage", 0) > p.get("usable_coverage", 0),
            "any=%s usable=%s" % (p.get("any_coverage"), p.get("usable_coverage")))
        chk("拆档三段相加 ≈100%（本值+省参+需取价）",
            abs((p.get("city_direct") or 0) + (p.get("province_reference") or 0)
                + (p.get("need_quote") or 0) - 100) < 0.05,
            str(p))
        chk("接口写明 any 不是可用率 + 红线",
            "不是" in (mc.get("note") or "") and bool(mc.get("red_line")), str(mc.get("red_line"))[:80])
        chk("省值单列为参考（>0 且不是本市值）",
            (p.get("province_reference") or 0) > 0, str(p.get("province_reference")))
        chk("自洽校验全过（failed=0）", int(mc.get("failed") or 0) == 0, str(mc.get("failed")))

    # ---------- 页面静态要点 ----------
    code, html = call("/")
    chk("首页可达", code == 200 and len(html) > 20000, str(len(html)))
    chk("首页含首屏引导层", 'id="welcome"' in html and "打开示例工程" in html)
    chk("首页含错误提示容器", 'id="errhost"' in html and "showErr" in html)
    chk("首页含诊断包按钮", 'id="btn-diag"' in html and "/api/diag/export" in html)
    chk("首页含加载态/空状态样式", ".loadbar" in html and ".empty" in html)
    chk("旧版裸抛错误文本已移除", "(await r.text()).slice(0,300)" not in html)
    chk("口径徽标常驻页头", 'id="b-2013"' in html and 'id="b-2024"' in html)
    chk("首页含双口径出件面板", "双口径出件" in html and "/api/caliber" in html
        and 'id="c-body"' in html)
    chk("首页含材料价拆档面板", "材料价覆盖率拆档" in html and "/api/material_coverage" in html)

    # ---------- 工程下拉：分组 / 搜索 / 测试残留（2026-11-11） ----------
    chk("首页含工程搜索框与「测试残留」开关",
        'id="proj-q"' in html and 'id="proj-noise"' in html)
    chk("下拉按 kind 分组渲染（optgroup + KIND_LABEL）",
        "optgroup" in html and "KIND_LABEL" in html and "renderProjects" in html)
    code, text = call("/api/projects")
    pj = json.loads(text) if text.strip().startswith("{") else {}
    kinds = {x.get("kind") for x in (pj.get("rows") or [])}
    chk("每个工程带合法 kind（real/local/demo/test）",
        bool(kinds) and kinds <= {"real", "local", "demo", "test"}, str(kinds))
    chk("自测跑出来的工程被归到 test（不混进演示）",
        all(x["kind"] == "test" for x in (pj.get("rows") or [])
            if os.path.basename(x["dir"]).startswith(("demo_run_", "_gatetest", "_matrix_"))),
        str([x["kind"] for x in (pj.get("rows") or [])
             if os.path.basename(x["dir"]).startswith(("demo_run_", "_gatetest", "_matrix_"))][:6]))
    code, onb2 = jget("/api/onboarding")
    pc = onb2.get("projects") or {}
    chk("引导统计按 kind 分开计（real/local/demo/test 都是整数）",
        all(isinstance(pc.get(k), int) for k in ("total", "real", "demo", "local", "test")),
        str(pc))
    chk("演示工程数与 test 分开统计且两者不重叠",
        pc.get("real", 0) + pc.get("local", 0) + pc.get("demo", 0) + pc.get("test", 0)
        == pc.get("total", -1), str(pc))

    print("\nUI_SELFTEST=%s pass=%d fail=%d" % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
