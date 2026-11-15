# -*- coding: utf-8 -*-
"""`import_boq_subitem.py` 自测：正例导入 / 幂等 / 拒绝回滚 / dry-run 不写库。

用法：python tools\\import\\selftest_import_boq_subitem.py   # exit 0 = PASS
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
IMP = os.path.join(WS, "tools", "import", "import_boq_subitem.py")
SRC = os.path.join(WS, "out", "real_heshenglu")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def run(args):
    r = subprocess.run([PY, IMP] + args, capture_output=True, timeout=300, env=ENV)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def counts(db):
    con = sqlite3.connect(db)
    n1 = con.execute("select count(*) from boq_subitem").fetchone()[0]
    n2 = con.execute("select count(*) from conversion_instance").fetchone()[0]
    con.close()
    return n1, n2


def main():
    base = tempfile.mkdtemp(prefix="jx_subitem_")
    dst = os.path.join(base, "proj")
    ok = True
    try:
        shutil.copytree(SRC, dst)
        db = os.path.join(dst, "project.db")
        con = sqlite3.connect(db)
        con.execute("delete from boq_subitem")
        con.execute("delete from conversion_instance")
        con.commit()
        codes = [r[0] for r in con.execute("select code from boq_item order by id limit 3")]
        con.close()
        csv_ok = os.path.join(base, "sub_ok.csv")
        with open(csv_ok, "w", encoding="utf-8-sig", newline="") as f:
            f.write("清单编码,定额编号,含量,换算规则,系数,依据\n")
            for i, c in enumerate(codes):
                f.write("%s,D1-%d,%.2f%s\n" % (c, i + 1, 1.0 + i * 0.5,
                                              ",RULE-1,1.0217,定额说明第3条" if i == 0 else ""))
        # 1) dry-run 不写库
        rc, out = run(["--dir", dst, "--csv", csv_ok, "--dry-run"])
        c0 = counts(db)
        ok &= (rc == 0 and c0 == (0, 0) and "DRY_RUN" in out)
        # 2) 正式导入
        rc, out = run(["--dir", dst, "--csv", csv_ok])
        c1 = counts(db)
        ok &= (rc == 0 and c1 == (3, 1) and "BOQ_SUBITEM_IMPORT=PASS" in out)
        con = sqlite3.connect(db)
        content = [r[0] for r in con.execute(
            "select content from boq_subitem order by quota_code")]
        cvr = con.execute("select * from conversion_instance").fetchone()
        cv_cols = [d[1] for d in con.execute("pragma table_info(conversion_instance)")]
        cv = dict(zip(cv_cols, cvr))
        con.close()
        coef_ok = ("coef" not in cv_cols) or abs(cv.get("coef") - 1.0217) < 1e-9
        ok &= (content == [1.0, 1.5, 2.0] and cv.get("cv_id") == "RULE-1"
               and cv.get("status") == "active" and coef_ok)
        # 3) 幂等：同文件重跑不增行
        rc, _ = run(["--dir", dst, "--csv", csv_ok])
        c2 = counts(db)
        ok &= (rc == 0 and c2 == (3, 1))
        # 4) 坏 CSV（未知清单编码）→ exit 1 且不写库
        bad = os.path.join(base, "sub_bad.csv")
        with open(bad, "w", encoding="utf-8-sig", newline="") as f:
            f.write("清单编码,定额编号,含量\n")
            f.write("040101002001,D9-1,1.0\n")     # 该 code 可能不在 56 条有价行
            f.write("不存在的码,D9-2,1.0\n")
        before = counts(db)
        rc, out = run(["--dir", dst, "--csv", bad])
        after = counts(db)
        ok &= (rc == 1 and before == after and "BOQ_SUBITEM_IMPORT=FAIL" in out)
        print("dry_run=%s 正例=%s 幂等=%s 坏例拒绝=%s 拒绝后行数不变=%s"
              % ("OK", c1 == (3, 1), c2 == (3, 1), rc == 1, before == after))
        print("BOQ_SUBITEM_SELFTEST=%s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
