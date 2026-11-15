# -*- coding: utf-8 -*-
"""回归入口：临时项目从 init 一路跑到 export-xml，打印关键数，成功退出码 0。

不写固定目录（除 --keep 指定），默认在 out\\demo_run_<时间戳> 建临时项目，跑完保留供检查。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\demo_run.py [--keep DIR]

输出（机器可读 + 人可读）：
  DEMO items=10 subitems=11 conversions=6
  DEMO total_2013=140092.10 total_2024=140054.42
  DEMO caliber_2013=可用 caliber_2024=待核实
  DEMO reports=4 xml_bytes=26851 xml_schema=PASS
  DEMO_RESULT=PASS
退出码：0 全通过；1 任一步失败。
"""

import argparse
import datetime
import os
import re
import sqlite3
import subprocess
import sys

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
CSV = os.path.join(WS, "tools", "cli_sample", "清单与组价样例.csv")


def run(args, timeout=600):
    r = subprocess.run([PY, CLI] + args, capture_output=True, timeout=timeout,
                       env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    ok = (r.returncode == 0)
    return ok, out + ("\n" + err if err.strip() else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", default="")
    a = ap.parse_args()
    proj = a.keep or os.path.join(
        WS, "out", "demo_run_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(proj, exist_ok=True)
    print("DEMO_DIR=%s" % proj)
    fails = []

    def step(tag, args):
        ok, out = run(args)
        print("STEP %-14s %s%s" % (tag, "OK" if ok else "FAIL",
                                   "" if ok else "\n" + out[-800:]))
        if not ok:
            fails.append(tag)
        return ok, out

    step("init", ["init", "--dir", proj, "--name", "demo_run 合成工程"])
    ok, out = step("import-csv", ["import-csv", "--dir", proj, "--csv", CSV])
    m = re.search(r"items=(\d+) subitems=(\d+) conversions=(\d+)", out)
    items_n, subs_n, conv_n = (m.groups() if m else ("?", "?", "?"))

    # 计税确认（人工项）：未确认时 export-xml / report 会被门禁阻断，回归里显式确认
    step("confirm-tax", ["confirm-tax", "--dir", proj, "--tax", "一般",
                         "--basis", "demo_run 回归：样例合同约定一般计税", "--by", "demo_run"])

    ok24, out24 = step("fee-2024", ["fee", "--dir", proj, "--regime", "2024"])
    ok13, out13 = step("fee-2013", ["fee", "--dir", proj, "--regime", "2013"])
    m13 = re.search(r"总造价=([\d.]+)", out13)
    m24 = re.search(r"总造价=([\d.]+)", out24)
    tot13 = m13.group(1) if m13 else "?"
    tot24 = m24.group(1) if m24 else "?"
    cal24 = "待核实" if "CALIBER_STATUS=待核实" in out24 else "未标记"
    cal13 = "可用" if "CALIBER_STATUS=可用" in out13 else "未标记"

    okr, outr = step("report", ["report", "--dir", proj])
    reports = len(re.findall(r"^REPORT ", outr, re.M))
    okx, outx = step("export-xml", ["export-xml", "--dir", proj, "--version", "V3.5"])
    mx = re.search(r"size=(\d+) schema=(\w+)", outx)
    xml_bytes, schema = (mx.groups() if mx else ("?", "?"))

    # 直接查库核对
    db = os.path.join(proj, "project.db")
    con = sqlite3.connect(db)
    n_item = con.execute("select count(*) from boq_item").fetchone()[0]
    n_sub = con.execute("select count(*) from boq_subitem").fetchone()[0]
    n_cv = con.execute("select count(*) from conversion_instance").fetchone()[0]
    con.close()

    print("DEMO items=%s subitems=%s conversions=%s" % (n_item, n_sub, n_cv))
    print("DEMO total_2013=%s total_2024=%s" % (tot13, tot24))
    print("DEMO caliber_2013=%s caliber_2024=%s" % (cal13, cal24))
    print("DEMO reports=%d xml_bytes=%s xml_schema=%s" % (reports, xml_bytes, schema))
    print("DEMO dir=%s" % proj)

    checks = [
        ("清单数=10", n_item == 10),
        ("换算数=6", n_cv == 6),
        ("2013 总造价", tot13 == "140092.10"),
        ("2024 口径标待核实", cal24 == "待核实"),
        ("报表数=4", reports == 4),
        ("XML schema PASS", schema == "PASS"),
        ("无失败步骤", not fails),
    ]
    bad = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print("CHECK %-24s %s" % (n, "PASS" if ok else "FAIL"))
    print("DEMO_RESULT=%s" % ("PASS" if not bad else "FAIL:" + ",".join(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
