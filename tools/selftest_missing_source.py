# -*- coding: utf-8 -*-
"""缺源即拒出 自测（Chief 2026-11-10 复测用例）。

用合盛路真实工程库做母本，逐个删掉五类费用源之一，验证：
  - exit 2
  - 输出含 FEE_RESULT=TOTAL_UNVERIFIED 与「缺源即拒出」
  - fee_result 行数不增
  - 不产 out/direct_fee.json
  - 输出不含 total=（不出总造价结论）

复现：python tools\\_selftest_missing_source.py
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import datetime

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
SRC = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def run_fee(d):
    r = subprocess.run([PY, CLI, "fee", "--dir", d, "--mode", "direct"],
                       capture_output=True, timeout=600, env=ENV)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def count_fee_result(db):
    con = sqlite3.connect(db)
    n = con.execute("select count(*) from fee_result").fetchone()[0]
    con.close()
    return n


def case(base, name, dels, expect):
    d = os.path.join(base, name)
    shutil.copytree(os.path.dirname(SRC), d)
    outd = os.path.join(d, "out")
    if os.path.isdir(outd):
        shutil.rmtree(outd)
    con = sqlite3.connect(os.path.join(d, "project.db"))
    for sql in dels:
        con.execute(sql)
    con.execute("delete from fee_result")          # 验收「不写 fee_result」：从 0 起点
    con.commit()
    con.close()
    before = count_fee_result(os.path.join(d, "project.db"))
    rc, out = run_fee(d)
    after = count_fee_result(os.path.join(d, "project.db"))
    ok = (rc == 2 and "TOTAL_UNVERIFIED" in out and expect in out
          and "total=" not in out and after == before
          and not os.path.exists(os.path.join(outd, "direct_fee.json")))
    detail = "rc=%s fee_result %d→%d json=%s" % (
        rc, before, after,
        os.path.exists(os.path.join(outd, "direct_fee.json")))
    return ok, detail, out


def run_export(d):
    r = subprocess.run([PY, CLI, "export-xml", "--dir", d],
                       capture_output=True, timeout=600, env=ENV)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def case_export(base):
    d = os.path.join(base, "export_fee_deleted")
    shutil.copytree(os.path.dirname(SRC), d)
    outd = os.path.join(d, "out")
    if os.path.isdir(outd):
        shutil.rmtree(outd)
    con = sqlite3.connect(os.path.join(d, "project.db"))
    con.execute("delete from fee_item")
    con.commit()
    con.close()
    rc, out = run_export(d)
    xml = [f for f in os.listdir(outd) if f.endswith(".xml")] if os.path.isdir(outd) else []
    ok = rc == 2 and "缺源即拒出" in out and not xml
    return ok, "rc=%s xml=%s" % (rc, xml), out


def main():
    base = os.path.join(WS, "out", "_gatetest_missing_" +
                        datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base, exist_ok=True)
    cases = [
        ("删 measure_item（措施）", ["delete from measure_item"], "缺源即拒出"),
        ("删表-04 工程总造价行",
         ["delete from project_summary where label like '%工程总造价%'"],
         "缺源即拒出"),
        ("删 fee_item 税金行", ["delete from fee_item where name='税金'"], "缺源即拒出"),
        ("删 fee_item 全表（规费/社保/公积金/排污/税金）", ["delete from fee_item"],
         "缺源即拒出"),
    ]
    results = []
    for name, dels, expect in cases:
        try:
            ok, detail, out = case(base, name.replace("/", "_").replace(" ", "_")[:24], dels, expect)
        except Exception as e:
            ok, detail, out = False, "%s: %s" % (type(e).__name__, e), ""
        results.append((name, ok, detail))
        print("%-40s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
        if not ok:
            print(out[:1200])
    try:
        ok, detail, out = case_export(base)
    except Exception as e:
        ok, detail, out = False, "%s: %s" % (type(e).__name__, e), ""
    results.append(("删 fee_item 五行 → export-xml 阻断", ok, detail))
    print("%-40s %s  %s" % ("删 fee_item 五行 → export-xml 阻断",
                            "PASS" if ok else "FAIL", detail))
    if not ok:
        print(out[:1200])
    bad = [n for n, ok, _ in results if not ok]
    print("\nMISSING_SOURCE_SELFTEST=%s (%d/%d)" % (
        "FAIL:" + ",".join(bad) if bad else "PASS", len(results) - len(bad), len(results)))
    print("DIR=%s" % base)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
