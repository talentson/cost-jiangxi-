# -*- coding: utf-8 -*-
"""夹具唯一性判据：全树只许存在**一份**带 `synthetic_fixture` 标记的工程库。

派工依据（Chief 2026-11-16 W2）：今天已经吃过「同一个数两个来源」七次亏，**夹具也不能有两份**。

现场就是这条判据的由来：

```
out/_验收/W2_合成夹具     project_summary: B=12,345.67  O=23,456.78  src=synthetic_fixture
                          fee_result:  B 有源 / O 有源 / total=58,919.68        ← 可信（重跑过 fee）
_tmp/w2_fixture           project_summary: B=1,234.56   O=7,890.12
                          fee_result:  B=0.00 / O=0.00 / total=None / A 与旧 demo 同值
                          ← 陈旧写入：先写 fee_result、之后才插汇总，且只跑了报表生成器
```

两份数值不同，谁都能引一份得出互相矛盾的「已验证」。所以判据不是"别造夹具"，
而是"**同一时刻只认一份**"，并且必须伴随可执行证据（`src=synthetic_fixture`）。

三态：
  PASS  —— 恰好 1 个夹具库，且在 `out\\_验收\\` 下
  FAIL  —— >1 个；或唯一那份不在 `out\\_验收\\` 下（说明它是散落的临时副本）
  UNVER —— 0 个（恢复路径当前无对象，判不了；不是通过）

用法：
    python tools\\qa\\fixture_gate.py
退出码：0 PASS / 1 FAIL / 2 用法错误（0 个夹具记 0 退出但状态 UNVER）
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MARK = "synthetic_fixture"
FIXTURE_DIR = "out/_验收"
SCAN_ROOTS = ("out", "_tmp")
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "pylibs")


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def _is_pytest_tmp(path):
    """排除 pytest 临时目录：**父段是 `_tmp`** 且自身以 `pytest-` 开头。

    不能用「路径含 pytest- 就排除」——pytest 的 tmp_path 自身就在
    `C:/Users/…/Temp/pytest-of-admin/pytest-6/…`，那样会把测试造的合法夹具一起排掉
    （实测扫 0 个库 → UNVER）。只认 `_tmp/pytest-*` 这一种形态，真实与测试场景都成立。
    """
    segs = path.replace("\\", "/").split("/")
    for i, s in enumerate(segs):
        if s.startswith("pytest-") and i > 0 and segs[i - 1] == "_tmp":
            return True
    return False


def _iter_dbs(roots, skip_pytest_tmp=True):
    for root in roots:
        base = os.path.join(WS, root)
        if not os.path.isdir(base):
            continue
        for d, dirs, files in os.walk(base):
            # 真实扫描要排除 pytest 临时目录（否则判据把自己的测试残留当真夹具）；
            # 但判据的自测用例本身就跑在 `_tmp/pytest-of-*/` 下，那时必须传 False，
            # 否则会把自己的合法夹具也排掉（第一版就是这样，5 条用例全红）。
            if skip_pytest_tmp and _is_pytest_tmp(d):
                dirs[:] = []
                continue
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                if f.lower().endswith((".db", ".sqlite", ".sqlite3")):
                    yield os.path.join(d, f)


def probe(db):
    """返回 (是否夹具, 证据 dict)。只读打开，URI 用 as_uri 转义（`#` 曾把库读错）。"""
    ev = {"path": _rel(db), "summary_marked": 0, "payload_marked": False}
    try:
        con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
    except sqlite3.DatabaseError:
        return False, ev
    try:
        tabs = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "project_summary" in tabs:
            cols = [d[1] for d in con.execute("pragma table_info(project_summary)")]
            if "src" in cols:
                ev["summary_marked"] = con.execute(
                    "select count(*) from project_summary where lower(src) like ?",
                    ("%" + MARK + "%",)).fetchone()[0]
        if "fee_result" in tabs:
            for (payload,) in con.execute("select payload from fee_result"):
                if payload and MARK in str(payload):
                    ev["payload_marked"] = True
                    break
    except sqlite3.DatabaseError:
        pass
    finally:
        con.close()
    return (ev["summary_marked"] > 0 or ev["payload_marked"]), ev


def check(roots=None, skip_pytest_tmp=True):
    roots = roots or SCAN_ROOTS
    found = []
    scanned = 0
    for db in _iter_dbs(roots, skip_pytest_tmp):
        scanned += 1
        ok, ev = probe(db)
        if ok:
            found.append(ev)
    # 用目录名包含判断，不用前缀：跨盘符时 _rel() 返回绝对路径，前缀比较会失效
    # （第一版就是这样把 tmp 里那份合法夹具判成「散落副本」的）。
    in_fixture_dir = [x for x in found
                      if ("/_验收/" in "/" + x["path"].replace("\\", "/") + "/")]
    if len(found) == 0:
        return {"status": "UNVER",
                "detail": "扫 %d 个库，未发现 synthetic_fixture 夹具——恢复路径当前无对象（不是通过）" % scanned,
                "cmd": "python tools\\qa\\fixture_gate.py",
                "obs": {"fixtures": [], "scanned": scanned}}
    if len(found) > 1:
        return {"status": "FAIL",
                "detail": "发现 %d 份合成夹具（只许 1 份）：%s —— 两份数值不同会得出互相矛盾的「已验证」，"
                          "多余者须标 STALE 或删除" % (len(found), "、".join(x["path"] for x in found)),
                "cmd": "python tools\\qa\\fixture_gate.py",
                "obs": {"fixtures": found, "scanned": scanned}}
    only = found[0]
    if not only["path"].replace("\\", "/").find("/_验收/") >= 0:
        return {"status": "FAIL",
                "detail": "唯一夹具在 %s，不在 %s（说明它是散落的临时副本，随时会被清掉）"
                          % (only["path"], FIXTURE_DIR),
                "cmd": "python tools\\qa\\fixture_gate.py",
                "obs": {"fixtures": found, "scanned": scanned}}
    return {"status": "PASS",
            "detail": "唯一夹具 %s（summary 标记 %d 行%s）"
                      % (only["path"], only["summary_marked"],
                         "，payload 亦带标记" if only["payload_marked"] else ""),
            "cmd": "python tools\\qa\\fixture_gate.py",
            "obs": {"fixtures": found, "scanned": scanned}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="夹具唯一性判据")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    r = check()
    print("FIXTURE_UNIQUE=%s  %s" % (r["status"], r["detail"]))
    for x in (r["obs"].get("fixtures") or []):
        print("   %-40s summary标记=%d payload标记=%s"
              % (x["path"], x["summary_marked"], x["payload_marked"]))
    print("   扫描库数：%d" % r["obs"].get("scanned", 0))
    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False, indent=1)
        print("   落盘：%s" % outp)
    return 1 if r["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
