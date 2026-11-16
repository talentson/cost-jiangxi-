# -*- coding: utf-8 -*-
"""13 路真实项目独立验收（W3）。

派工依据（Chief 2026-11-16 W3）：独立验收从现在只验合盛路一路，扩到 13 路真实项目。

判据（每个工程逐条，全部只读）：
  D1 库完整性      page_count>0 且 sqlite_master 非空
  D2 汇总行存在    project_summary 行数 > 0
  D3 五大项可取    分部分项 / 措施项目合计 / 规费 / 税金 / 工程总造价 五个标签都能找到
  D4 表-04 闭合    工程总造价 == Σ(分部分项 + 措施 + 其他 + 规费 + 税金)（±0.01）
  D5 明细可复算    boq_item 的合价列之和 == 分部分项汇总（±1.00，取整/统计口径留给明细层）
  D6 fee_result    若有 payload → total_gate（C1/C1b/C2/C3/C4/C5）

三态：PASS / UNVER（缺对象，不是通过）/ FAIL。
用法：
    python tools\\qa\\qa_13projects.py
    python tools\\qa\\qa_13projects.py --json out\\qa\\W3_13路验收.json
退出码：0 无 FAIL / 1 有 FAIL / 2 用法错误。
"""
import argparse
import glob
import json
import os
import sqlite3
import sys
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))
import total_gate as TG  # noqa: E402

ROOT = os.path.join(WS, "out", "projects", "real")
LABELS = {
    "A": ("分部分项",),
    "M": ("措施项目合计",),
    "O": ("其他项目清单计价合计",),
    "I": ("规费",),
    "K": ("税金",),
    "TOTAL": ("工程总造价",),
}


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def _open(db):
    return sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)


def _summary_map(con):
    """label → (amount, seq)。只取一级行（seq 无小数点），避免把 5.1 这类子项当成汇总。"""
    out = {}
    try:
        rows = con.execute("select label, amount, seq from project_summary").fetchall()
    except sqlite3.DatabaseError:
        return out
    for label, amount, seq in rows:
        s = str(seq or "")
        if "." in s:
            continue
        for key, names in LABELS.items():
            if key in out:
                continue
            if any(n in str(label) for n in names):
                out[key] = amount
    return out


def _discount_factor(con, tabs):
    """下浮系数：先读 fee_result payload 的 下浮.系数，读不到返回 None。

    为什么需要它：表-04 的「工程总造价」是**下浮后**金额，而 Σ(五项) 是**下浮前**。
    第一版直接比 Σ五项 == 总造价，13 路全部 FAIL，差值恰好是该工程的下浮额
    （丰源路 5,992,251.43 × 0.945 = 5,662,677.55 ≈ 5,662,677.60）。
    这是「比较前先确认两边同一口径」的又一次——**判据自己错，不是数据错**。
    """
    if "fee_result" not in tabs:
        return None
    try:
        rows = con.execute("select payload from fee_result").fetchall()
    except sqlite3.DatabaseError:
        return None
    for (payload,) in rows:
        try:
            p = json.loads(payload)
        except (TypeError, ValueError):
            continue
        d = p.get("下浮") or {}
        k = d.get("系数")
        if k not in (None, ""):
            try:
                return TG.D(k)
            except (TG.InvalidOperation, ValueError):
                continue
    return None


def _scope(con, tabs):
    """判定这个库该不该用「单位工程五档闭合」这套判据。

    实测两个不该用的：
      兴丰和园5#-2004  boq_standard='2004'，caliber='2004定额工料法'，有 138 条 boq_item 但**无 project_summary**
                       —— 2004 口径走 xls 直读、不经项目库，缺汇总属正常残留，不是缺陷
      白改黑-项目级     note='项目级汇总，来自【项1】与增减分析'，unit_project=13、boq_item=0
                       —— 项目级汇总不是单位工程，五档闭合不适用

    按「允许差异要列清单带原因，不用容差」：这两类记 NA 并把原因写出来，
    既不判 FAIL（会逼人去"修"正常状态），也不判 PASS（会掩盖真缺源）。
    """
    if "project" not in tabs:
        return "unit", "无 project 表，按单位工程处理"
    try:
        row = con.execute("select boq_standard, note from project limit 1").fetchone()
    except sqlite3.DatabaseError:
        return "unit", ""
    std, note = (row or (None, None))
    if str(std).strip() == "2004":
        return "2004", "boq_standard=2004：2004 口径走 xls 直读、不经项目库，project.db 无汇总属正常"
    if note and "项目级" in str(note):
        return "项目级", "项目级汇总库（%s）：非单位工程，五档闭合不适用" % str(note)[:28]
    return "unit", ""


def check_one(db):
    name = os.path.basename(os.path.dirname(db))
    res = {"工程": name, "库": _rel(db), "判据": {}, "notes": []}
    J = res["判据"]

    try:
        con = _open(db)
    except sqlite3.DatabaseError as e:
        J["D1"] = ("FAIL", "打不开：%s" % e)
        return res
    try:
        pc = con.execute("pragma page_count").fetchone()[0]
        tabs = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table'")]
        J["D1"] = ("PASS", "page_count=%d，%d 张表" % (pc, len(tabs))) if (pc and tabs) \
            else ("UNVER", "空库（page_count=%d，%d 张表）" % (pc, len(tabs)))
        if not tabs:
            return res

        scope, why = _scope(con, tabs)
        res["口径"] = scope
        if scope != "unit":
            for k in ("D2", "D3", "D4", "D5", "D6"):
                J[k] = ("NA", why)
            return res

        n_sum = con.execute("select count(*) from project_summary").fetchone()[0] \
            if "project_summary" in tabs else -1
        J["D2"] = ("PASS", "%d 行" % n_sum) if n_sum > 0 else \
            ("UNVER", "无 project_summary 表或表为空（n=%d）——按契约不出总造价" % n_sum)

        sm = _summary_map(con)
        missing = [k for k in LABELS if k not in sm]
        J["D3"] = ("PASS", "五项齐全") if not missing else \
            ("FAIL" if not sm else "UNVER", "缺 %s" % ",".join(missing))

        if not missing:
            parts = [TG.D(sm[k]) for k in ("A", "M", "O", "I", "K")]
            s = sum(parts, TG.Decimal("0"))
            tot = TG.D(sm["TOTAL"])
            diff = s - tot
            if abs(diff) <= TG.Decimal("0.01"):
                J["D4"] = ("PASS", "Σ五项=%s = 总造价%s（无下浮）" % (s, tot))
            else:
                k = _discount_factor(con, tabs)
                if k is not None and abs(s * k - tot) <= TG.Decimal("0.01"):
                    J["D4"] = ("PASS", "Σ五项=%s × %s = %s = 总造价（下浮口径，差 %s 即下浮额）"
                               % (s, k, s * k, diff))
                elif k is not None:
                    J["D4"] = ("FAIL", "Σ五项×%s=%s ≠ 总造价%s（差 %s）"
                               % (k, s * k, tot, s * k - tot))
                else:
                    J["D4"] = ("UNVER", "Σ五项=%s ≠ 总造价%s（差 %s），且无下浮系数可核"
                               % (s, tot, diff))
        else:
            J["D4"] = ("UNVER", "五大项不全，无闭合对象")

        # D5 明细可复算（合价列名各库不一：ref_amount / amount / total_price）
        if "boq_item" in tabs and "A" in sm and sm["A"] is not None:
            cols = [d[1] for d in con.execute("pragma table_info(boq_item)")]
            amt_col = next((c for c in cols if c.lower() in
                            ("ref_amount", "amount", "total_price", "hejia")), None)
            if amt_col:
                s_boq = con.execute('select sum("%s") from boq_item' % amt_col).fetchone()[0]
                if s_boq is None:
                    J["D5"] = ("UNVER", "boq_item.%s 全空" % amt_col)
                else:
                    d = TG.D(s_boq) - TG.D(sm["A"])
                    J["D5"] = ("PASS" if abs(d) <= TG.Decimal("1.00") else "FAIL",
                               "Σ%s=%s vs 分部分项%s（差 %s）" % (amt_col, TG.D(s_boq), sm["A"], d))
            else:
                J["D5"] = ("UNVER", "boq_item 无合价列（列：%s）" % ",".join(cols[:8]))
        else:
            J["D5"] = ("UNVER", "无 boq_item 或分部分项为空")

        # D6 fee_result
        if "fee_result" in tabs:
            row = con.execute("select regime, total, payload from fee_result"
                              " order by rowid desc limit 1").fetchone()
            if row:
                regime, total_col, payload = row
                try:
                    p = json.loads(payload)
                except (TypeError, ValueError):
                    p = None
                if p:
                    summary = TG.load_summary(db)
                    r = TG.check(p, summary=summary)
                    J["D6"] = (r["verdict"],
                               "regime=%s %s" % (regime,
                                                 "；".join("%s:%s" % (f["code"], f["msg"][:60])
                                                          for f in r["findings"][:2]) or "无 findings"))
                    if total_col is not None and str(total_col).strip().lower() in ("none", "null"):
                        res["notes"].append("fee_result.total 存成字符串 %r（应 NULL）" % total_col)
                else:
                    J["D6"] = ("UNVER", "payload 不可解析")
            else:
                J["D6"] = ("UNVER", "fee_result 空表")
        else:
            J["D6"] = ("UNVER", "无 fee_result 表")
    except sqlite3.DatabaseError as e:
        res["notes"].append("读库异常：%s" % e)
    finally:
        con.close()
    return res


def verdict_of(res):
    st = [v[0] for v in res["判据"].values()]
    if "FAIL" in st:
        return "FAIL"
    if "UNVER" in st:
        return "UNVER"
    if st and all(s == "NA" for s in st):
        return "NA"
    return "PASS"


def main(argv=None):
    ap = argparse.ArgumentParser(description="13 路真实项目独立验收")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)

    dbs = sorted(glob.glob(os.path.join(ROOT, "*", "project.db")))
    if not dbs:
        print("未找到 %s 下的 project.db" % _rel(ROOT))
        return 2
    results = [check_one(db) for db in dbs]
    for r in results:
        r["终态"] = verdict_of(r)

    print("== 13 路真实项目独立验收 ==")
    print("  工程 %d 个（%s）" % (len(results), _rel(ROOT)))
    hdr = "%-20s %-6s " % ("工程", "终态") + " ".join("%-6s" % k for k in ("D1", "D2", "D3", "D4", "D5", "D6"))
    print("  " + hdr)
    for r in results:
        cells = " ".join("%-6s" % r["判据"].get(k, ("-", ""))[0] for k in ("D1", "D2", "D3", "D4", "D5", "D6"))
        print("  %-20s %-6s %s" % (r["工程"], r["终态"], cells))

    print("\n  == 失败与未验明细 ==")
    for r in results:
        for k, (st, msg) in sorted(r["判据"].items()):
            if st in ("FAIL", "UNVER"):
                print("   %-18s %s %s  %s" % (r["工程"], k, st, msg))
        for n in r["notes"]:
            print("   %-18s NOTE %s" % (r["工程"], n))

    n_pass = sum(1 for r in results if r["终态"] == "PASS")
    n_unver = sum(1 for r in results if r["终态"] == "UNVER")
    n_fail = sum(1 for r in results if r["终态"] == "FAIL")
    print("\n  PASS %d ｜ UNVER %d ｜ FAIL %d" % (n_pass, n_unver, n_fail))
    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"工程数": len(results), "结果": results,
                       "汇总": {"PASS": n_pass, "UNVER": n_unver, "FAIL": n_fail}},
                      fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)
    print("QA_13PROJ_RESULT=%s pass=%d unver=%d fail=%d"
          % ("FAIL" if n_fail else "PASS", n_pass, n_unver, n_fail))
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
