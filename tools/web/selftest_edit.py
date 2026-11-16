# -*- coding: utf-8 -*-
"""Web P6.3 编辑接口自测：组价/换算/撤销/重放/日志 + registry + coverage2004。

**2026-11-11 起改为在副本上跑**：把真实工程 `白改黑-合盛路` 整目录复制到
`out\\_selftest\\edit_<时间戳>`，所有写操作只落在副本，跑完删副本；
最后一条断言核对**原件 project.db 的 sha256 一字未改**——真实工程库再也不被自测写脏。

先起服务：
  $env:JXJIA_WS='D:\\dsh\\计价软件'
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' -m uvicorn app:app --app-dir D:\\dsh\\计价软件\\tools\\web --port 8765
再跑：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\selftest_edit.py
退出码 0 = 全过。
"""
import hashlib
import io
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
BASE = os.environ.get("JXJIA_BASE", "http://127.0.0.1:8765")
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
REAL = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
COPY_ROOT = os.path.join(WS, "out", "_selftest")
OK, BAD = [], []


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-50s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    orig_db = os.path.join(REAL, "project.db")
    if not os.path.exists(orig_db):
        chk("真实工程存在（白改黑-合盛路）", False, orig_db)
        return 1
    sha_before = sha256(orig_db)
    mtime_before = os.path.getmtime(orig_db)

    os.makedirs(COPY_ROOT, exist_ok=True)
    COPY = os.path.join(COPY_ROOT, "edit_%s" % time.strftime("%Y%m%d_%H%M%S"))
    shutil.rmtree(COPY, ignore_errors=True)
    shutil.copytree(REAL, COPY)
    chk("副本已建（自测只在副本上写）", os.path.exists(os.path.join(COPY, "project.db")), COPY)
    DIR = COPY

    r = get("/api/projects")
    real = [x for x in r["rows"] if x.get("kind") == "real"]
    chk("项目列表含兴丰和园5#-2004", any("兴丰和园" in x["name"] for x in real),
        str([x["name"] for x in real])[:200])
    chk("项目列表 15 本以上真实库", len(real) >= 15, str(len(real)))
    kinds = {x["kind"] for x in r["rows"]}
    chk("工程分类只出 real/local/demo/test",
        kinds <= {"real", "local", "demo", "test"}, str(kinds))
    chk("自测副本不进工程列表（out\\_selftest 为隐藏草稿区）",
        not any(x["dir"] == COPY for x in r["rows"]),
        str([x["dir"] for x in r["rows"] if x["dir"] == COPY]))

    reg = get("/api/registry")
    chk("样本登记可用", reg.get("available") is True)
    rows = {x["工程"]: x for x in reg.get("条目", [])}
    chk("40# 标待解析", rows.get("40#", {}).get("status") == "待解析", str(rows.get("40#")))
    chk("兴丰和园5# 标可导入", rows.get("兴丰和园5#", {}).get("status") == "可导入",
        str(rows.get("兴丰和园5#")))

    cov = get("/api/coverage2004")
    chk("2004 覆盖率可用（五专业）", cov.get("available") is True and len(cov.get("专业", [])) == 5)
    if cov.get("available"):
        d = {x["专业"]: x for x in cov["专业"]}
        chk("市政 4,989/5,203=95.9%",
            d["市政"]["通过"] == 4989 and d["市政"]["覆盖率"] == 95.9, str(d.get("市政")))
        chk("园林 410/413=99.3%",
            d["园林"]["通过"] == 410 and d["园林"]["覆盖率"] == 99.3, str(d.get("园林")))

    log0 = get("/api/editlog?dir=" + urllib.parse.quote(DIR))
    n0 = log0["total"]
    p1 = post("/api/edit/composition", {"dir": DIR, "code": "040203006001",
                                        "comps": "A1-1:0.01|D1-14:0.02", "operator": "web-test"})
    chk("Web 保存组价 rc=0", p1["rc"] == 0, p1.get("output"))
    log1 = get("/api/editlog?dir=" + urllib.parse.quote(DIR))
    chk("操作日志 +1（set-composition）",
        log1["total"] == n0 + 1 and log1["rows"][0]["action"] == "set-composition",
        str(log1["rows"][0]))
    chk("操作人=web-test", log1["rows"][0]["operator"] == "web-test", str(log1["rows"][0]["operator"]))

    # 输入错不能变成 500/栈：含量非数字、逗号当分隔符，都必须 rc=1 + 可读中文原因
    for _label, _comps in (("含量非数字", "A1-1:abc"), ("逗号当分隔符", "A1-1:2,D1-14:1")):
        pb = post("/api/edit/composition", {"dir": DIR, "code": "040203006001",
                                            "comps": _comps, "operator": "web-test"})
        _txt = (pb.get("output") or "") + json.dumps(pb, ensure_ascii=False)
        chk("输入错（%s）→ rc=1 + 中文原因，无 Python 栈" % _label,
            pb.get("rc") == 1 and "不是数字" in (pb.get("output") or "")
            and "Traceback" not in _txt and "InvalidOperation" not in _txt,
            str(pb)[:180])

    p2 = post("/api/edit/conv", {"dir": DIR, "code": "040203006001", "quota": "1-21",
                                 "series": "江西2017序列定额", "book": "房屋建筑",
                                 "operator": "web-test"})
    chk("Web 应用换算 rc=0", p2["rc"] == 0, p2.get("output"))
    log2 = get("/api/editlog?dir=" + urllib.parse.quote(DIR))
    chk("操作日志 +2（apply-conv）",
        log2["total"] == n0 + 2 and log2["rows"][0]["action"] == "apply-conv",
        str(log2["rows"][0]))

    rev = post("/api/edit/revoke", {"dir": DIR, "kind": "conv", "operator": "web-test"})
    chk("Web 撤销换算 rc=0", rev["rc"] == 0, rev.get("output"))
    rep_id = [x["id"] for x in log2["rows"] if x["action"] == "apply-conv"][0]
    rp = post("/api/edit/replay", {"dir": DIR, "id": rep_id, "operator": "web-test"})
    chk("Web 重放换算 rc=0", rp["rc"] == 0, rp.get("output"))
    log3 = get("/api/editlog?dir=" + urllib.parse.quote(DIR))
    chk("日志含 replay-conv", any(x["action"] == "replay-conv" for x in log3["rows"]))

    st = get("/api/edit/state?dir=" + urllib.parse.quote(DIR) + "&code=040203006001")
    chk("撤销历史：组价条数>0", len(st.get("comps") or []) > 0, str(len(st.get("comps") or [])))
    chk("撤销历史：清单回显", (st.get("item") or {}).get("code") == "040203006001", str(st.get("item")))
    chk("撤销历史：换算列表含状态字段",
        all("status" in c for c in (st.get("convs") or [])) and len(st.get("convs") or []) >= 1,
        str(len(st.get("convs") or [])))

    hist = get("/api/edit/history?dir=" + urllib.parse.quote(DIR))
    chk("重放历史可读（>=2 条）", hist["count"] >= 2, str(hist["count"]))
    chk("历史动作仅组价/换算",
        {x["action"] for x in hist["rows"]} <= {"set-composition", "apply-conv"},
        str({x["action"] for x in hist["rows"]}))
    target = next((x for x in hist["rows"] if x["action"] == "apply-conv"), hist["rows"][0])
    pv = get("/api/edit/preview?dir=" + urllib.parse.quote(DIR) + "&id=%d" % target["id"])
    chk("重放预览：可重放标记", pv.get("replayable") is True, str(pv.get("replayable")))
    chk("重放预览：before/after 与说明",
        bool(pv.get("before")) and bool(pv.get("after")) and "将" in (pv.get("note") or ""),
        str(pv.get("note")))
    if target["action"] == "set-composition":
        chk("预览 after 含组价条数", len(pv["after"].get("comps") or []) >= 1, str(pv["after"]))
    else:
        chk("预览 after 含换算系数", (pv["after"].get("conv") or {}).get("coef") is not None,
            str(pv["after"]))

    # ---- 收尾：原件必须一字未改，副本清掉 ----
    sha_after = sha256(orig_db)
    chk("真实工程库未被自测改动（sha256 一致）", sha_after == sha_before,
        "%s -> %s" % (sha_before[:12], sha_after[:12]))
    chk("真实工程库 mtime 未变", abs(os.path.getmtime(orig_db) - mtime_before) < 0.001,
        "%s -> %s" % (mtime_before, os.path.getmtime(orig_db)))
    shutil.rmtree(COPY, ignore_errors=True)
    chk("自测副本已清理", not os.path.exists(COPY), COPY)

    print("")
    print("WEB_P63_SELFTEST=%s pass=%d fail=%d" % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
