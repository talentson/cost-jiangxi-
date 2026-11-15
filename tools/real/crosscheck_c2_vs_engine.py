# -*- coding: utf-8 -*-
"""30 本联检：`audit_check` 的 C2 判定 ↔ 引擎直价「下浮 flags」（两条独立实现互锁）。

背景（Chief 2026-11-10 要求）：0.945 更正后，audit_check（数据侧机检）与引擎
（`direct_source` + `下浮率登记.json`）是两条独立实现；本脚本把两者锁在一起：
  A. 30 本构成：13 结算审核版(t04) + 13 审核书版(fei1) + 4 汇总级(跳过)；
  B. 13 本 t04：audit C2 `DISCOUNT_APPLIED / 0.945 / 依据待核实`
     ↔ 引擎 `DISCOUNT_APPLIED(0.945)` + `DISCOUNT_BASIS_UNVERIFIED`，且税基/表列/差额一致；
  C. 13 本 fei1：audit C2 判定与金额 ↔ 数据侧独立复核基线（送审/审定各自闭合、含 0.945）；
     引擎侧无 project.db（审核书版未入库），故第二路用独立复核基线；
  D. 4 汇总级：audit_check 必须判「跳过」（不是单位工程书）。

用法：
  python tools\\real\\crosscheck_c2_vs_engine.py     # 优先读 out\\audit_check 最新 _summary.json（Chief 每次运行落盘），无则现跑
  python tools\\real\\crosscheck_c2_vs_engine.py --audit-summary <指定 summary.json>
产物：out\\real\\联检_C2与引擎下浮_30本.md / .json；exit 0 = 全 PASS。
"""
import argparse
import csv
import glob
import json
import os
import sqlite3
import subprocess
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
AUDIT = os.path.join(WS, "tools", "real", "audit_check.py")
SAMPLES = os.path.join(WS, "samples", "白改黑")
BASELINE = os.path.join(WS, "out", "real", "独立复核_下浮0945_基线一至七.csv")
OUT = os.path.join(WS, "out", "real")
ENGINE = os.path.join(WS, "tools", "engine")
sys.path.insert(0, ENGINE)
import calc_boq_poc as engine  # noqa: E402
import direct_source  # noqa: E402

D = engine.D
money = engine.money
TOL = Decimal("0.02")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def latest_chief_summary():
    """优先读 Chief 每次运行 audit_check 落在 out\\audit_check\\check_*\\_summary.json 的最新一份。"""
    cands = glob.glob(os.path.join(WS, "out", "audit_check", "check_*", "_summary.json"))
    if cands:
        return max(cands, key=os.path.getmtime)
    return run_audit()


def run_audit():
    """没有 Chief 的 summary 时才自己现跑，输出到 out\\_crosscheck_audit。"""
    outdir = os.path.join(WS, "out", "_crosscheck_audit")
    r = subprocess.run([PY, AUDIT, SAMPLES, "--out", outdir],
                       capture_output=True, timeout=1800,
                       env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    if r.returncode not in (0, 1):
        raise SystemExit("audit_check 失败：%s" % r.stderr.decode("utf-8", "replace")[-500:])
    cands = sorted(glob.glob(os.path.join(outdir, "check_*", "_summary.json")))
    if not cands:
        raise SystemExit("audit_check 未产出 _summary.json")
    return cands[-1]


def engine_direct(road):
    """只读跑引擎直价判据，返回 evaluate 关键字段（不写库）。"""
    proj = os.path.join(WS, "out", "projects", "real", "白改黑-" + road)
    db = os.path.join(proj, "project.db")
    if not os.path.exists(db):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        f = direct_source.facts(con, D)
        return direct_source.evaluate(f, D, money)
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit-summary", default=None)
    a = ap.parse_args()
    sp = a.audit_summary or latest_chief_summary()
    summary = json.load(open(sp, encoding="utf-8"))
    base_rows = list(csv.DictReader(open(BASELINE, encoding="utf-8-sig")))
    base = {(r["road"], r["版本"]): r for r in base_rows}

    t04 = [x for x in summary if x.get("模板") == "t04" and x.get("状态") != "跳过"]
    fei1 = [x for x in summary if x.get("模板") == "fei1" and x.get("状态") != "跳过"]
    skipped = [x for x in summary if x.get("状态") == "跳过"]
    rows, bad = [], []

    def rec(book, tmpl, ok, detail, c2=None, extra=None):
        rows.append({"文件": book, "模板": tmpl, "PASS": bool(ok),
                     "要点": detail, "C2": c2 or {}, "引擎": extra or {}})
        if not ok:
            bad.append("%s(%s)" % (book, detail))

    for x in t04:
        road = os.path.splitext(x["文件"])[0]
        c2 = x["检查"]["C2_混口径"]
        ev = engine_direct(road)
        if ev is None:
            rec(x["文件"], "t04", False, "缺 project.db")
            continue
        flags = ev["下浮flags"]
        disc = ev["下浮"] or {}
        checks = {
            "C2=DISCOUNT_APPLIED": c2.get("判定") == "DISCOUNT_APPLIED",
            "系数0.945": str(c2.get("下浮系数")) == "0.945",
            "依据待核实": c2.get("依据状态") == "待核实",
            "引擎flag APPLIED": "DISCOUNT_APPLIED(0.945)" in flags,
            "引擎flag 依据待核实": "DISCOUNT_BASIS_UNVERIFIED" in flags,
            "税基一致": abs(D(c2.get("税基")) - money(ev["tax_base"])) <= TOL,
            "表列一致": abs(D(c2.get("表列总造价")) - D(ev["source_total"])) <= TOL,
            "差额一致": abs(D(c2.get("差额") or 0) - D(disc.get("源表差_下浮后") or 0)) <= TOL,
            "下浮后=表列": abs(D(ev["total"]) - D(ev["source_total"])) <= TOL,
        }
        ok = all(checks.values())
        rec(x["文件"], "t04", ok, "全部一致" if ok else
            "不一致：" + "；".join(k for k, v in checks.items() if not v),
            c2, {"flags": flags, "total": str(ev["total"]),
                 "税基": str(money(ev["tax_base"])), "表列": str(ev["source_total"])})

    for x in fei1:
        road = os.path.splitext(x["文件"])[0]
        c2 = x["检查"]["C2_混口径"]
        dv = x["检查"].get("双值") or {}
        b_s = base.get((road, "送审"))
        b_a = base.get((road, "审定"))
        q_s = D(dv.get("七", {}).get("送审")) if dv.get("七") else None
        q_a = D(dv.get("七", {}).get("审定")) if dv.get("七") else None
        checks = {
            "C2=DISCOUNT_APPLIED": c2.get("判定") == "DISCOUNT_APPLIED",
            "系数0.945": str(c2.get("下浮系数")) == "0.945",
            "依据待核实": c2.get("依据状态") == "待核实",
            "审定税基=基线": (b_a is not None and abs(D(c2.get("税基")) - D(b_a["税基"])) <= TOL),
            "审定表列=基线": (b_a is not None and abs(D(c2.get("表列总造价")) - D(b_a["表列七"])) <= TOL),
            "差额≤0.02": abs(D(c2.get("差额") or 0)) <= TOL,
            "双值七审定=基线": (b_a is not None and q_a is not None
                          and abs(q_a - D(b_a["表列七"])) <= TOL),
            "双值七送审=基线": (b_s is not None and q_s is not None
                          and abs(q_s - D(b_s["表列七"])) <= TOL),
            "送审闭合含0.945": (b_s is not None and b_s["闭合"] == "PASS"
                          and b_s["含0.945"] == "Y"),
            "审定闭合含0.945": (b_a is not None and b_a["闭合"] == "PASS"
                          and b_a["含0.945"] == "Y"),
        }
        ok = all(checks.values())
        rec(x["文件"], "fei1", ok, "全部一致" if ok else
            "不一致：" + "；".join(k for k, v in checks.items() if not v),
            c2, {"双值七": {"送审": str(q_s), "审定": str(q_a)}})

    skip_ok = len(skipped) == 4 and all(s.get("状态") == "跳过" for s in skipped)
    rec("汇总级 4 本（表-02/表-03/【单项1】/【项1】）", "汇总级", skip_ok,
        "4 本均判跳过" if skip_ok else "跳过数=%d（应为 4）" % len(skipped))

    struct_ok = (len(t04) == 13 and len(fei1) == 13 and len(skipped) == 4
                 and len(summary) == 30)
    rec("30 本构成", "结构", struct_ok,
        "13 t04 + 13 fei1 + 4 跳过 = 30" if struct_ok else
        "t04=%d fei1=%d 跳过=%d 合计=%d（应为 13/13/4/30）"
        % (len(t04), len(fei1), len(skipped), len(summary)))

    result = "PASS" if not bad else "FAIL:" + ",".join(bad)
    md = ["# 联检：audit_check C2 ↔ 引擎下浮 flags（30 本，2026-11-10）", "",
          "> 两条独立实现互锁：`tools\\real\\audit_check.py`（C2 总造价口径）与"
          " `tools\\engine\\direct_source.py` + `out\\real\\下浮率登记.json`（引擎直价）。",
          "> 13 本结算审核版有 `project.db` → 双路逐字段比对；13 本审核书版未入库 →"
          " 第二路用数据侧独立复核基线（送审/审定各自闭合）。", "",
          "| 书 | 模板 | 结果 | 要点 |", "|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %s | %s | %s |" % (
            r["文件"], r["模板"], "PASS" if r["PASS"] else "**FAIL**", r["要点"]))
    md += ["", "**合计**：%d 项断言行，%d 失败；26 本单位工程 C2 全部 "
           "`DISCOUNT_APPLIED(0.945)`、依据待核实；4 本汇总级正确跳过。" % (len(rows), len(bad)),
           "", "RESULT=%s" % result]
    mp = os.path.join(OUT, "联检_C2与引擎下浮_30本.md")
    open(mp, "w", encoding="utf-8").write("\n".join(md) + "\n")
    jp = os.path.join(OUT, "联检_C2与引擎下浮_30本.json")
    json.dump({"result": result, "audit_summary": sp, "rows": rows,
               "counts": {"t04": len(t04), "fei1": len(fei1), "skipped": len(skipped),
                          "total": len(summary)}},
              open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    for r in rows:
        print("%-42s %-6s %s  %s" % (r["文件"][:42], r["模板"],
                                     "PASS" if r["PASS"] else "FAIL", r["要点"]))
    print("\nRESULT=%s（断言 %d 行，失败 %d）" % (result, len(rows), len(bad)))
    print("MD=%s\nJSON=%s\nAUDIT_SUMMARY=%s" % (mp, jp, sp))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
