# -*- coding: utf-8 -*-
"""真实审核报告抽检：封面数字 / 正文审减率 / 附表与 audit_diff 同源 / 每行 reason_code。

抽检对象：合盛路、丰源路、梧桐大道附属（out\\reports\\real_audit\\<路名>\\）
产物：out\\reports\\real_audit\\抽检_真实审核报告.md（+ .json）
退出码 0 = 3/3 PASS。
"""
import io
import json
import os
import sqlite3
import sys
from decimal import Decimal

ROOT = os.environ.get("JXJIA_WS") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REP = os.path.join(ROOT, "out", "reports", "real_audit")
PROJ = os.path.join(ROOT, "out", "projects", "real")
ROADS = ["合盛路", "丰源路", "梧桐大道附属"]
OK, BAD = [], []


def sysout():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def D(x):
    return Decimal(str(x)) if x is not None else Decimal(0)


def fmt(x):
    return "{:,.2f}".format(float(x))


def chk(road, name, cond, detail=""):
    (OK if cond else BAD).append("%s·%s" % (road, name))
    print("%-8s %-46s %s %s" % (road, name, "PASS" if cond else "FAIL", "" if cond else detail))


def pdf_text(path):
    import pymupdf
    doc = pymupdf.open(path)
    pages = [doc[i].get_text() for i in range(doc.page_count)]
    doc.close()
    return pages


def load(road):
    db = os.path.join(PROJ, "白改黑-" + road, "project.db")
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    ver = {r["ver"]: dict(r) for r in con.execute("select * from version_info")}
    diffs = [dict(r) for r in con.execute("select * from audit_diff")]
    con.close()
    return ver, diffs


def main():
    sysout()
    os.makedirs(REP, exist_ok=True)
    results = []
    for road in ROADS:
        d = os.path.join(REP, road)
        rpt = os.path.join(d, "竣工结算审核报告_%s.pdf" % road)
        cmp_pdf = os.path.join(d, "审减对比表_%s.pdf" % road)
        ok0 = len(OK), len(BAD)
        if not (os.path.exists(rpt) and os.path.exists(cmp_pdf)):
            chk(road, "报告/对比表 PDF 存在", False, "%s | %s" % (rpt, cmp_pdf))
            results.append({"road": road, "pass": False, "reason": "缺 PDF"})
            continue
        ver, diffs = load(road)
        v1 = D(ver["v1"]["total"])
        v2 = D(ver["v2"]["total"])
        reduce = v2 - v1
        ratio = (reduce / v1 * 100) if v1 else Decimal(0)
        boq_sum = sum((D(x["diff_amount"]) for x in diffs), Decimal(0))
        codes = {}
        for x in diffs:
            codes[x["reason_code"]] = codes.get(x["reason_code"], 0) + 1

        pages = pdf_text(rpt)
        cmp_pages = pdf_text(cmp_pdf)
        all_rpt = "\n".join(pages)
        all_cmp = "\n".join(cmp_pages)

        # C1 封面数字
        p1 = pages[0]
        chk(road, "封面含送审金额 %s" % fmt(v1), fmt(v1) in p1, p1[:150].replace("\n", " | "))
        chk(road, "封面含审定金额 %s" % fmt(v2), fmt(v2) in p1)
        chk(road, "封面含审减额 %s" % fmt(reduce), fmt(reduce) in p1)
        chk(road, "封面含审减率 %.2f%%" % float(ratio), ("%.2f%%" % float(ratio)) in p1)
        # C2 正文结论复现同组数字
        chk(road, "正文审减额与版本一致", fmt(reduce) in all_rpt)
        chk(road, "正文审减率一致", ("%.2f%%" % float(ratio)) in all_rpt)
        # C3 附表与 audit_diff 同源
        chk(road, "报告附表合计 = audit_diff 合计 %s" % fmt(boq_sum), fmt(boq_sum) in all_rpt,
            all_rpt[-300:].replace("\n", " | "))
        # C4 对比表合计 = audit_diff；且分部分项审减与报告一致
        chk(road, "对比表含合计 %s" % fmt(boq_sum), fmt(boq_sum) in all_cmp)
        chk(road, "对比表与报告同一合计", fmt(boq_sum) in all_cmp and fmt(boq_sum) in all_rpt)
        # C5 逐行 reason_code：DB 每个码的出现次数 = 对比表 PDF 中该码计数（±0）
        import re
        for code, n in codes.items():
            cnt = len(re.findall(r"(?<![A-Z_])" + re.escape(code) + r"(?![A-Z_])", all_cmp))
            chk(road, "reason_code %s 行数 %d" % (code, n), cnt == n, "PDF=%d" % cnt)
        # C6 清单编码逐行可查（DB code 均在对比表中出现）
        miss = [x["code"] for x in diffs if x["code"] not in all_cmp]
        chk(road, "对比表逐清单编码齐全（%d 行）" % len(diffs), not miss, str(miss[:5]))
        # C7 对比表行数 = audit_diff 行数（用序号列 + 表格行文本近似：数编码出现次数）
        chk(road, "对比表未缺行（编码出现 ≥ 行数）",
            all_cmp.count("SUB_") + all_cmp.count("QTY_") + all_cmp.count("ITEM_") +
            all_cmp.count("PRICE_") + all_cmp.count("OTHER") >= len(diffs))
        # C8 无占位符/空值痕迹
        bad_txt = [t for t in ("nan", "None", "{", "}", "NaN") if t in all_rpt or t in all_cmp]
        chk(road, "报告/对比表无占位符", not bad_txt, str(bad_txt))
        # C9 逐页非空
        empty = [i + 1 for i, t in enumerate(pages) if not t.strip()]
        chk(road, "报告逐页非空（%d 页）" % len(pages), not empty, str(empty))
        empty2 = [i + 1 for i, t in enumerate(cmp_pages) if not t.strip()]
        chk(road, "对比表逐页非空（%d 页）" % len(cmp_pages), not empty2, str(empty2))

        passed = len(BAD) == ok0[1]
        results.append({"road": road, "pass": passed,
                        "v1": str(v1), "v2": str(v2), "reduce": str(reduce),
                        "ratio": float(ratio), "audit_rows": len(diffs),
                        "report_pages": len(pages), "compare_pages": len(cmp_pages),
                        "reason_codes": codes})

    print("")
    print("SPOTCHECK=%s pass=%d fail=%d" % ("PASS" if not BAD else "FAIL", len(OK), len(BAD)))
    md = ["# 真实审核报告抽检（3 本）", "",
          "对象：合盛路、丰源路、梧桐大道附属；产物：`out\\reports\\real_audit\\<路名>\\`",
          "", "## 结论", "",
          "**%s**：%d 项检查，通过 %d，失败 %d。" % (
              "3/3 PASS" if not BAD else "存在问题", len(OK) + len(BAD), len(OK), len(BAD)), "",
          "| 路名 | v1 送审 | v2 审定 | 审减 | 审减率 | 清单行 | 报告页 | 对比表页 | 判定 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        md.append("| %s | %s | %s | %s | %.2f%% | %d | %d | %d | %s |" % (
            r["road"], fmt(D(r.get("v1"))), fmt(D(r.get("v2"))), fmt(D(r.get("reduce"))),
            r.get("ratio", 0), r.get("audit_rows", 0), r.get("report_pages", 0),
            r.get("compare_pages", 0), "PASS" if r["pass"] else "FAIL"))
    md += ["", "## 逐项检查（%d 项）" % (len(OK) + len(BAD)), ""]
    md += ["- PASS `%s`" % x for x in OK]
    if BAD:
        md += ["", "## 失败项", ""] + ["- FAIL `%s`" % x for x in BAD]
    md += ["", "## 抽检方法", "",
           "1. 封面页：`送审金额 / 审定金额 / 审减金额 / 审减率` 四项与 project.db `version_info` 逐字比对（千分位两位小数）；",
           "2. 正文：结论段审减额与审减率必须复现同一组数字；附表合计 = `audit_diff` 合计；",
           "3. 对比表：合计行 = `audit_diff` 合计；每个 `reason_code` 在 PDF 中的出现次数 = 库内该码行数；逐清单编码齐全；",
           "4. 逐页非空 + 无 nan/None/花括号占位符；",
           "5. 复现：`& $py tools\\reports\\spotcheck_real_audit.py`。"]
    out = os.path.join(REP, "抽检_真实审核报告.md")
    io.open(out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    io.open(os.path.join(REP, "抽检_真实审核报告.json"), "w", encoding="utf-8").write(
        json.dumps({"results": results, "ok": OK, "bad": BAD,
                    "verdict": "PASS" if not BAD else "FAIL"}, ensure_ascii=False, indent=1))
    print("REPORT=%s" % out)
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
