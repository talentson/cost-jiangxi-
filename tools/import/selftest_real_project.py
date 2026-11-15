# -*- coding: utf-8 -*-
"""真实工程导入器 + P6.3 编辑 · 验收自测。

覆盖：
  A 13 路 project.db：清单行数、合价合计、v1/v2/v3、审减合计=源表、check_result 无 FAIL
  B 表-08 逐行：库里 ref_amount 与源表解析值一致（差 0.00）
  C CLI：status 打开真实项目、audit-diff 输出
  D 报告产物：≥3 路 审减对比表（ods/pdf）+ 审核报告（odt/pdf），同源自检 PASS
  E P6.3：组价/换算/oplog 留痕，单价等级 REAL / SRC_COPIED
退出码 0 = 全过。
"""
import glob
import importlib.util
import io
import json
import os
import sqlite3
import subprocess
import sys
from decimal import Decimal

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
ROOT = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(ROOT, "tools", "cli.py")
PROJ_ROOT = os.path.join(ROOT, "out", "projects", "real")
REPORT_ROOT = os.path.join(ROOT, "out", "reports", "real_audit")
ROADS = ["丰源路", "兴园路", "创元路", "合盛路", "梧桐大道附属", "正佳路", "滨江西路",
         "瓷苑路", "直航路", "致远路", "长城创域路", "长虹路", "龙井路"]
OK, BAD = [], []


def D(x):
    return Decimal(str(x)) if x is not None else Decimal(0)


def check(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def run(args, timeout=180):
    p = subprocess.run([PY, CLI] + args, capture_output=True, timeout=timeout)
    out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
    return p.returncode, out


def load_importer():
    spec = importlib.util.spec_from_file_location(
        "imp", os.path.join(ROOT, "tools", "import", "import_real_project.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    imp = load_importer()
    total_boq = total_reduce = 0
    for road in ROADS:
        db = os.path.join(PROJ_ROOT, "白改黑-" + road, "project.db")
        check("A %s project.db 存在" % road, os.path.exists(db))
        if not os.path.exists(db):
            continue
        con = sqlite3.connect(db)
        con.row_factory = sqlite3.Row
        n = con.execute("select count(*) from boq_item").fetchone()[0]
        amt = con.execute("select sum(ref_amount) from boq_item").fetchone()[0]
        nv = con.execute("select count(*) from version_info").fetchone()[0]
        nf = con.execute("select count(*) from check_result where verdict='FAIL'").fetchone()[0]
        red = con.execute("select sum(diff_amount) from audit_diff where kind='分部分项'").fetchone()[0]
        con.close()
        st = imp.settle_parse(road)
        boq = [x for x in st["t08"] if x.get("kind") == "分部分项"]
        src_amt = sum((x["amount"] or Decimal(0)) for x in boq)
        check("A %s 清单行数=%d（源 %d）" % (road, n, len(boq)), n == len(boq))
        check("A %s 合价合计差 0.00" % road, abs(D(amt) - src_amt) <= Decimal("0.01"),
              "%s vs %s" % (amt, src_amt))
        check("A %s 版本 3 条 / 校验无 FAIL" % road, nv == 3 and nf == 0, "nv=%s nf=%s" % (nv, nf))
        total_boq += n
        total_reduce += float(D(red))

    # 审减总额 vs 项目级增减分析（分部分项层）
    pl = imp.proj_level_parse()
    ana = {}
    cur = None
    for r in pl["analysis"]:
        nm = r["name"].strip()
        if nm in ROADS and not r["code"]:
            cur = nm
            continue
        if cur and r["name"].strip() == "分部分项":
            ana[cur] = r["diff"]
    ok = all(abs(float(ana.get(road) or 0)) >= 0 for road in ROADS)
    check("A 13 路清单合计=%d（+1 单价措施=581）" % total_boq, total_boq == 580, str(total_boq))
    check("A 分部分项审减合计=%.2f" % total_reduce,
          abs(float(sum(ana.values())) - total_reduce) <= 0.05,
          "源表 %s vs DB %.2f" % (sum(ana.values()), total_reduce))

    # B 表-08 逐行：独立比对（DB ref_amount vs 源表解析，逐行、差 0.00）
    db = os.path.join(PROJ_ROOT, "白改黑-合盛路", "project.db")
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    rows_db = {r["code"]: D(r["ref_amount"]) for r in con.execute("select code,ref_amount from boq_item")}
    con.close()
    src = imp.settle_parse("合盛路")
    rows_src = {x["code"]: D(x["amount"]) for x in src["t08"] if x.get("kind") == "分部分项"}
    bad_rows = [c for c in rows_src if abs(rows_db.get(c, Decimal(0)) - rows_src[c]) > Decimal("0.01")]
    check("B 表-08 逐行合价 diff=0.00（%d 行，不符 %d）" % (len(rows_src), len(bad_rows)),
          not bad_rows and len(rows_src) == len(rows_db), str(bad_rows[:5]))

    # C CLI
    rc, out = run(["status", "--dir", os.path.join(PROJ_ROOT, "白改黑-合盛路")])
    check("C status 打开真实项目", rc == 0 and "kind=real" in out and "road=合盛路" in out)
    check("C status 显示三版本", all(k in out for k in ("v1", "v2", "v3")))
    check("C status 显示审减原因分布", "SUB_QTY_CHANGE" in out)
    rc, out = run(["audit-diff", "--dir", os.path.join(PROJ_ROOT, "白改黑-合盛路"), "--limit", "3"])
    check("C audit-diff 可输出（合盛路 59 行）", rc == 0 and "清单行=59" in out, out[:200])

    # D 报告产物
    roads_with_reports = [d for d in os.listdir(REPORT_ROOT)
                          if os.path.isdir(os.path.join(REPORT_ROOT, d))]
    check("D 审核报告目录 >= 13", len(roads_with_reports) >= 13, str(len(roads_with_reports)))
    for road in ("合盛路", "滨江西路", "兴园路"):
        d = os.path.join(REPORT_ROOT, road)
        files = os.listdir(d) if os.path.isdir(d) else []
        pdf_ok = any(f.startswith("审减对比表_") and f.endswith(".pdf") for f in files) and \
                 any(f.startswith("审减对比表_") and f.endswith(".ods") for f in files)
        rep_ok = any(f.startswith("竣工结算审核报告_") and f.endswith(".pdf") for f in files) and \
                 any(f.startswith("竣工结算审核报告_") and f.endswith(".odt") for f in files)
        check("D %s 对比表 ods+pdf" % road, pdf_ok, str(files[:6]))
        check("D %s 审核报告 odt+pdf" % road, rep_ok, str(files[:6]))
    summary = os.path.join(REPORT_ROOT, "真实审核报告_汇总.json")
    if os.path.exists(summary):
        with open(summary, encoding="utf-8") as f:
            rows = json.load(f)
        bad = [r["road"] for r in rows if not r["same_source"]]
        check("D 同源自检全 PASS（%d 路）" % len(rows), not bad, str(bad))

    # E P6.3
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    subs = con.execute("select quota_code,price_grade from boq_subitem").fetchall()
    cv = con.execute("select rule_uid,coef,status from conversion_instance").fetchall()
    op = con.execute("select action,count(*) n from operation_log group by action").fetchall()
    con.close()
    check("E 组价含 REAL(2004)+SRC_COPIED(2017)",
          {s["price_grade"] for s in subs} >= {"REAL", "SRC_COPIED"},
          str([dict(s) for s in subs]))
    check("E 换算实例带 rule_uid 与系数",
          bool(cv) and all(c["rule_uid"] and c["coef"] for c in cv), str([dict(c) for c in cv]))
    check("E operation_log 记录 set-composition/apply-conv",
          {o["action"] for o in op} >= {"set-composition", "apply-conv"}, str([dict(o) for o in op]))

    # ---- F 2004 真实工程（兴丰和园5#）----
    db2004 = os.path.join(PROJ_ROOT, "兴丰和园5#-2004", "project.db")
    check("F 兴丰和园5#-2004 project.db 存在", os.path.exists(db2004))
    if os.path.exists(db2004):
        con = sqlite3.connect(db2004)
        con.row_factory = sqlite3.Row
        n = con.execute("select count(*) from boq_item").fetchone()[0]
        amt = con.execute("select sum(ref_amount) from boq_item").fetchone()[0]
        grades = {r[0]: r[1] for r in con.execute(
            "select price_grade,count(*) from boq_item group by price_grade")}
        nf = con.execute("select count(*) from check_result where verdict='FAIL'").fetchone()[0]
        con.close()
        check("F 2004 清单 138 行 / Σ=1,894,954.24",
              n == 138 and abs(D(amt) - Decimal("1894954.24")) <= Decimal("0.01"),
              "%s / %s" % (n, amt))
        check("F 单价五级分布 REAL46/SRC55/CON25/MAT5/PEND7",
              grades.get("REAL") == 46 and grades.get("SRC_COPIED") == 55
              and grades.get("CONTRACT") == 25 and grades.get("MATERIAL") == 5
              and grades.get("PENDING") == 7, str(grades))
        check("F 2004 校验 FAIL=0", nf == 0, str(nf))

    # ---- G 样本登记（40# 待解析）----
    reg_path = os.path.join(PROJ_ROOT, "_样本导入登记.json")
    check("G 样本登记存在", os.path.exists(reg_path))
    if os.path.exists(reg_path):
        with open(reg_path, encoding="utf-8") as f:
            reg = {x["工程"]: x for x in json.load(f)["条目"]}
        check("G 40# 标待解析（只有 .gcs）",
              reg.get("40#", {}).get("status") == "待解析" and reg["40#"]["xls"] == 0,
              str(reg.get("40#")))
        check("G 兴丰和园5# 可导入", reg.get("兴丰和园5#", {}).get("status") == "可导入",
              str(reg.get("兴丰和园5#")))

    # ---- H 撤销/重放（CLI，合盛路）----
    he_dir = os.path.join(PROJ_ROOT, "白改黑-合盛路")
    rc, out = run(["replay-edit", "--dir", he_dir, "--id", "1"])
    check("H replay-edit rc=0", rc == 0 and "重放组价" in out, out[-200:])
    rc, out = run(["editlog", "--dir", he_dir, "--json"])
    check("H 日志含 replay-composition", "replay-composition" in out)
    rc, out = run(["revoke-edit", "--dir", he_dir, "--kind", "conv"])
    check("H revoke-edit 可执行（无实例时明确拒绝也算正确）",
          rc in (0, 5) and ("撤销" in out or "没有可撤销" in out), out[-200:])

    # ---- I 真实审核报告封面 ----
    try:
        import pymupdf
    except Exception:
        pymupdf = None
    pdf = os.path.join(REPORT_ROOT, "合盛路", "竣工结算审核报告_合盛路.pdf")
    check("I 合盛路审核报告 pdf 存在", os.path.exists(pdf))
    if pymupdf and os.path.exists(pdf):
        doc = pymupdf.open(pdf)
        p1 = doc[0].get_text()
        check("I 报告含封面页（≥3 页）", doc.page_count >= 3, str(doc.page_count))
        check("I 封面有标题/送审金额", "竣工结算审核报告" in p1 and "送审金额" in p1,
              p1[:120].replace("\n", " | "))
        doc.close()

    print("")
    print("REAL_PROJECT_SELFTEST=%s pass=%d fail=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
