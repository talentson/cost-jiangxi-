# -*- coding: utf-8 -*-
"""`import_gcs_40.py` 自测：CSV 契约校验 / 第一本 Σ 目标检查 / 写 2004 库 / 坏 CSV 拒绝 / stub 模式。

用法：python tools\\import\\selftest_import_gcs_40.py   # exit 0 = PASS
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
IMP = os.path.join(WS, "tools", "import", "import_gcs_40.py")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def run(args):
    r = subprocess.run([PY, IMP] + args, capture_output=True, timeout=300, env=ENV)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def main():
    base = tempfile.mkdtemp(prefix="jx_gcs40_")
    ok = True
    try:
        good = os.path.join(base, "good.csv")
        with open(good, "w", encoding="utf-8-sig", newline="") as f:
            f.write("file,row_no,code,name,unit,qty,price,amount,kind,section\n")
            # 第一本必须 Σ=1,885,909.00
            f.write("40#基础以上建筑.csv,1,010101001001,平整场地,m2,1885909,1.00,1885909.00,分部分项,土方\n")
            f.write("40#基础以上装饰.csv,1,011101001001,抹灰,m2,100,25.50,2550.00,分部分项,装饰\n")
            f.write("40#基础以上装饰.csv,2,011102001001,块料楼地面,m2,50,80.00,4000.00,分部分项,装饰\n")
        rc, out = run(["--from-csv", good])
        ok &= (rc == 0 and "GCS_CSV_IMPORT=READY" in out and "1885909.00" in out)
        csv_ok = ok
        # 写 2004 库
        dbdir = os.path.join(base, "proj40")
        rc, out = run(["--from-csv", good, "--write-db", dbdir])
        db = os.path.join(dbdir, "project.db")
        n = None
        if os.path.exists(db):
            con = sqlite3.connect(db)
            n = (con.execute("select count(*) from boq_item").fetchone()[0],
                 con.execute("select count(*) from unit_project").fetchone()[0],
                 con.execute("select round(sum(ref_amount),2) from boq_item").fetchone()[0])
            con.close()
        write_ok = (rc == 0 and n == (3, 2, 1892459.0))
        ok &= write_ok
        # 第一本 Σ 不符 → exit 1
        bad = os.path.join(base, "bad.csv")
        with open(bad, "w", encoding="utf-8-sig", newline="") as f:
            f.write("file,row_no,code,name,unit,qty,price,amount\n")
            f.write("40#基础以上建筑.csv,1,010101001001,平整场地,m2,1,1.00,1.00\n")
        rc, out = run(["--from-csv", bad])
        bad_ok = (rc == 1 and "Σ 与目标不符" in out)
        ok &= bad_ok
        # 无 CSV 的 stub 模式仍 exit 2
        rc, _ = run(["--dir", os.path.join(WS, "samples", "40#")])
        stub_ok = (rc == 2)
        ok &= stub_ok
        print("CSV校验=%s 写库=%s 坏Σ拒绝=%s stub=exit2 %s" % (
            "PASS" if csv_ok else "FAIL", "PASS" if write_ok else "FAIL",
            "PASS" if bad_ok else "FAIL", "PASS" if stub_ok else "FAIL"))
        print("GCS40_SELFTEST=%s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
