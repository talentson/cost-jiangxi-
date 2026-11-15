# -*- coding: utf-8 -*-
"""生成界面自测所需的最小样例（可重建，不依赖历史残留）。

产物（默认放在 out\\_selftest_fixtures\\）：
  demo_project\\project.db      非空工程（3 条清单），给「非空工程导入被拒」「非真实工程出报告被拒」用
  审减对比表_最小样例.xlsx      文件名叫「审减对比」的最小清单表，给「报告类表导入显式告警」用

用法：
  & python tools\\web\\make_selftest_fixtures.py            # 缺什么造什么，已存在则跳过
  & python tools\\web\\make_selftest_fixtures.py --force    # 全部重建

退出码：0 = 样例齐备（造的或本来就有的）；1 = 造失败。
"""
import io
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(WS, "out", "_selftest_fixtures")
DEMO = os.path.join(OUT, "demo_project")
XLSX = os.path.join(OUT, "审减对比表_最小样例.xlsx")
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")

CSV = """编码,名称,单位,工程量
040203006001,沥青混凝土路面,m2,1200.5
040101001001,挖一般土方,m3,320
041001001001,拆除路面,m2,80
"""


def run(argv, **kw):
    env = dict(os.environ, JXJIA_WS=WS, PYTHONUTF8="1")
    return subprocess.run(argv, capture_output=True, timeout=300, env=env, **kw)


def make_demo(force):
    """3 条清单的非空工程：CLI init + import-csv（与用户建工程同一条路径）。"""
    if os.path.isdir(DEMO) and not force:
        p = os.path.join(DEMO, "project.db")
        if os.path.exists(p):
            print("  已有 demo_project（跳过）：%s" % p)
            return True
        shutil.rmtree(DEMO, ignore_errors=True)
    if force and os.path.isdir(DEMO):
        shutil.rmtree(DEMO, ignore_errors=True)
    r = run([PY, CLI, "init", "--dir", DEMO, "--name", "界面自测样例工程"])
    if r.returncode != 0:
        print("  init 失败 rc=%s out=%s" % (r.returncode, (r.stdout or b"").decode("utf-8", "replace")[-300:]))
        return False
    tmp_csv = os.path.join(OUT, "_fixture_items.csv")
    with io.open(tmp_csv, "w", encoding="utf-8-sig", newline="") as f:
        f.write(CSV)
    r = run([PY, CLI, "import-csv", "--dir", DEMO, "--csv", tmp_csv])
    try:
        os.remove(tmp_csv)
    except OSError:
        pass
    if r.returncode != 0:
        print("  import-csv 失败 rc=%s out=%s"
              % (r.returncode, (r.stdout or b"").decode("utf-8", "replace")[-300:]))
        return False
    import sqlite3
    con = sqlite3.connect(os.path.join(DEMO, "project.db"))
    try:
        n = con.execute("select count(*) from boq_item").fetchone()[0]
        cols = [r[1] for r in con.execute("pragma table_info(project)")]
        kind = (con.execute("select project_kind from project limit 1").fetchone()
                if "project_kind" in cols else None)
    finally:
        con.close()
    ok = n == 3 and (kind is None or kind[0] != "real")
    print("  demo_project：清单 %d 条，project_kind=%s → %s"
          % (n, kind[0] if kind else None, "OK" if ok else "不符"))
    return ok


def make_xlsx(force):
    """最小清单表，文件名含「审减对比」→ 导入门禁应给 WARN（文件名判定，见 app.REPORT_LIKE）。"""
    if os.path.exists(XLSX) and not force:
        print("  已有 xlsx 样例（跳过）：%s" % XLSX)
        return True
    try:
        from openpyxl import Workbook
    except Exception as e:
        print("  openpyxl 不可用：%s" % e)
        return False
    wb = Workbook()
    ws = wb.active
    ws.title = "审减对比"
    ws.append(["序号", "项目编码", "项目名称", "计量单位", "工程量"])
    ws.append([1, "040203006001", "沥青混凝土路面", "m2", 1200.5])
    ws.append([2, "040101001001", "挖一般土方", "m3", 320])
    ws.append([3, "041001001001", "拆除路面", "m2", 80])
    os.makedirs(os.path.dirname(XLSX), exist_ok=True)
    wb.save(XLSX)
    print("  xlsx 样例：%s（%d 字节）" % (XLSX, os.path.getsize(XLSX)))
    return os.path.getsize(XLSX) > 0


def main(argv):
    force = "--force" in argv
    os.makedirs(OUT, exist_ok=True)
    print("FIXTURE_DIR=%s" % OUT)
    ok_demo = make_demo(force)
    ok_xlsx = make_xlsx(force)
    print("")
    print("FIXTURES=%s demo=%s xlsx=%s" % ("PASS" if (ok_demo and ok_xlsx) else "FAIL",
                                          "OK" if ok_demo else "FAIL",
                                          "OK" if ok_xlsx else "FAIL"))
    print("用法：JXJIA_SELFTEST_DEMO=%s" % DEMO)
    print("      JXJIA_SELFTEST_XLSX=%s" % XLSX)
    return 0 if (ok_demo and ok_xlsx) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
