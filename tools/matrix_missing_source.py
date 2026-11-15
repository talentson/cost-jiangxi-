# -*- coding: utf-8 -*-
"""Chief 2026-11-10 四行缺陷矩阵回归：四种缺法必须全部 exit=2、fee_result 不增。"""
import os
import shutil
import sqlite3
import subprocess
import sys
import datetime

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
SRC = os.path.join(WS, "out", "real_heshenglu")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

CASES = [
    ("A 删 fee_item 全表", ["delete from fee_item"]),
    ("B 删 measure_item", ["delete from measure_item"]),
    ("C 删表-04 工程总造价行", ["delete from project_summary where label like '%工程总造价%'"]),
    ("D 删 fee_item 税金行", ["delete from fee_item where name='税金'"]),
]


def run_fee(d):
    r = subprocess.run([PY, CLI, "fee", "--dir", d, "--mode", "direct"],
                       capture_output=True, timeout=600, env=ENV)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def main():
    base = os.path.join(WS, "out", "_matrix_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(base, exist_ok=True)
    print("| 缺法 | exit | 总造价输出 | fee_result 行数 | 判定 |")
    print("|---|---|---|---|---|")
    bad = []
    for name, dels in CASES:
        d = os.path.join(base, name.split()[0])
        shutil.copytree(SRC, d)
        outd = os.path.join(d, "out")
        if os.path.isdir(outd):
            shutil.rmtree(outd)
        con = sqlite3.connect(os.path.join(d, "project.db"))
        for sql in dels:
            con.execute(sql)
        con.execute("delete from fee_result")      # 从 0 起点，验收「不写 fee_result」
        con.commit()
        before = con.execute("select count(*) from fee_result").fetchone()[0]
        con.close()
        rc, out = run_fee(d)
        con = sqlite3.connect(os.path.join(d, "project.db"))
        after = con.execute("select count(*) from fee_result").fetchone()[0]
        con.close()
        total_line = [ln for ln in out.splitlines() if ln.startswith("OK fee")]
        total = total_line[0].split("total=")[-1] if total_line else "无"
        ok = rc == 2 and not total_line and after == before and "TOTAL_UNVERIFIED" in out
        bad.append(name if not ok else None)
        print("| %s | %s | %s | %s→%s | %s |" % (
            name, rc, total, before, after, "PASS" if ok else "FAIL"))
        if not ok:
            print(out[:900])
    print()
    print("MATRIX_RESULT=%s" % ("PASS" if not any(bad) else "FAIL:" + ",".join(x for x in bad if x)))
    print("DIR=%s" % base)
    return 0 if not any(bad) else 1


if __name__ == "__main__":
    sys.exit(main())
