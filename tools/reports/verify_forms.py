# -*- coding: utf-8 -*-
"""报表层版式体例门禁：13 路真实工程「审减对比表 + 竣工结算审核报告」逐份核。

为什么单独一个门禁：`verify_reports.py` 只核合成样例的 10 份 PDF 关键数，
13 路真实件的**版式体例**（列序、封面、七要素、签字页、口径声明）与**同源**（对比表合计
= 报告审减 = 总造价差）此前没有机器判据，属「未验」。这里补上。

判据（每路 17 项）：
  X1 对比表表头 14 列精确一致（列序不许变）
  X2 金额列两位小数（数值单元格必须挂 #,##0.00 格式；工程量列不参与）
  X3 原因码格式 ^[A-Z][A-Z_]+$（禁止空、禁止中文、禁止 None）
  X4 Σ明细审减额 == 「明细审减合计」行（差 0.00）
  X4b「其中：单价措施审减」行 == 明细合计 − 分部分项审减（差异必须具名）
  X4c「差额（措施/规费/税金）」行 == 总造价审减 − 明细审减合计（两个口径不许混比）
  X5 报告 PDF 七要素齐：标题/依据/范围/结论/审减明细/签字页/口径声明
  X6 报告有封面块（工程名称+单位工程+送审/审定/审减三数）
  X7 报审三数两位小数带千分位
  X8 审减率可由 审减/送审 复算（±0.02）
  X9 报告审减金额 == 对比表「v2 审定 − v1 送审（总造价）」（同源）
  X10 无占位/异常串（None、nan、{{、TODO、Traceback）
  X11 PDF 页数 ≥2 且文件 >10KB
  X12 每行原因说明非空
  X13 明细无零审减行（送审=审定的清单只计数留痕，不列明细）
  X14 范围句「共 N 条：M 条有审减、K 条为零」须与明细对得上（N=M+K，D-03）
  X15 机器可读口径字段与表内同行一致（JSON == xlsx 行，Chief 2026-11-11 要求）

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\verify_forms.py
退出码 0=PASS 1=FAIL 2=没有可核的件
"""

import glob
import io
import json
import os
import re
import sqlite3
import sys
from decimal import Decimal

import openpyxl
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
ROOT = os.path.join(WS, "out", "reports", "real_audit")
SUMMARY_JSON = os.path.join(ROOT, "真实审核报告_汇总.json")
REPORT_MD = os.path.join(WS, "out", "reports", "真实件版式体例门禁.json")
SUMMARY = {}


def load_summary():
    """逐路机器可读口径字段（gen_real_audit 写出）。缺文件时为空，X15 会如实 FAIL。"""
    global SUMMARY
    try:
        rows = json.load(io.open(SUMMARY_JSON, encoding="utf-8"))
    except Exception:
        SUMMARY = {}
        return
    SUMMARY = {r.get("road"): r for r in rows if r.get("road")}

HEAD14 = ["序号", "项目编码", "项目名称", "计量单位", "送审工程量", "送审综合单价",
          "送审合价", "审定量", "审定综合单价", "审定合价", "审减额", "审减率(%)",
          "原因码", "原因/说明"]
ELEMENTS = ["一、审核依据", "二、审核范围", "三、审核结论", "四、审减明细",
            "五、签字页", "口径声明"]
MONEY = re.compile(r"^-?\d+\.\d{2}$")
RCODE = re.compile(r"^[A-Z][A-Z_]+$")
OK, BAD, DETAIL = [], [], []


def chk(road, code, name, cond, detail=""):
    (OK if cond else BAD).append("%s %s" % (road, code))
    if not cond:
        DETAIL.append({"road": road, "code": code, "check": name, "detail": detail})
    print("%-12s %-4s %-46s %s %s"
          % (road, code, name, "PASS" if cond else "FAIL", "" if cond else detail))


def source_rows(road):
    """源表清单条数：直接数 project.db 的 audit_diff（导入侧逐行落库，是源表【分部1】的行）。"""
    base = os.path.join(WS, "out", "projects", "real")
    if not os.path.isdir(base):
        return None
    for d in sorted(os.listdir(base)):
        if road in d:
            db = os.path.join(base, d, "project.db")
            if os.path.exists(db):
                try:
                    con = sqlite3.connect(db)
                    n = con.execute("select count(*) from audit_diff").fetchone()[0]
                    con.close()
                    return n
                except Exception:
                    return None
    return None


def num(x):
    if x is None:
        return None
    s = str(x).replace(",", "").strip()
    if s in ("", "-", "—"):
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def check_one(road, d):
    xlsx = os.path.join(d, "审减对比表_%s.xlsx" % road)
    report_pdf = os.path.join(d, "竣工结算审核报告_%s.pdf" % road)
    if not (os.path.exists(xlsx) and os.path.exists(report_pdf)):
        chk(road, "X0", "对比表/报告件存在", False, "%s | %s" % (xlsx, report_pdf))
        return

    ws = openpyxl.load_workbook(xlsx, data_only=True).active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    hi = next((i for i, r in enumerate(rows) if r and str(r[0]).strip() == "序号"), None)
    chk(road, "X1", "对比表表头 14 列", hi is not None
        and [str(c).strip() for c in rows[hi][:14]] == HEAD14,
        "表头=%s" % (None if hi is None else [str(c) for c in rows[hi][:14]]) if hi is not None
        else "未找到表头行")
    if hi is None:
        return

    detail_rows, foot = [], {}
    for i, r in enumerate(rows[hi + 1:], start=hi + 2):   # 1-based Excel 行号
        a = str(r[0] or "").strip()
        if a.isdigit():
            detail_rows.append((i, r))
        elif a:
            foot[a] = r
    # 金额列（1-based Excel 列号）：送审综合单价 6 / 送审合价 7 / 审定综合单价 9 /
    # 审定合价 10 / 审减额 11；工程量列 5、8 允许 3 位小数，不参与判。
    bad_money = []
    for rn, _r in detail_rows:
        for col in (6, 7, 9, 10, 11):
            cell = ws.cell(row=rn, column=col)
            v = cell.value
            if v is None:
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                if "0.00" not in (cell.number_format or ""):
                    bad_money.append((rn, col, "fmt=%s" % cell.number_format))
            elif not MONEY.match(str(v).replace(",", "")):
                bad_money.append((rn, col, str(v)))
    chk(road, "X2", "金额列两位小数（数值用 0.00 格式）", not bad_money, str(bad_money[:3]))
    bad_rc = [r[12] for _n, r in detail_rows if not RCODE.match(str(r[12] or "").strip())]
    chk(road, "X3", "原因码格式", not bad_rc, str(bad_rc[:3]))
    empty_note = [str(r[0]) for _n, r in detail_rows if not str(r[13] or "").strip()]
    chk(road, "X12", "每行原因说明非空", not empty_note, "空说明行=%s" % empty_note[:5])
    zero_rows = [str(r[0]) for _n, r in detail_rows if (num(r[10]) or Decimal(0)) == 0]
    chk(road, "X13", "明细无零审减行（0 差异只计数不列明细）", not zero_rows,
        "零审减行=%s" % zero_rows[:5])

    s_detail = sum((num(r[10]) or Decimal(0)) for _n, r in detail_rows)
    boq_row = next((r for k, r in foot.items() if k.startswith("分部分项审减")), None)
    total_row = next((r for k, r in foot.items() if k.startswith("v2 审定")), None)
    det_row = next((r for k, r in foot.items() if k.startswith("明细审减合计")), None)
    unit_row = next((r for k, r in foot.items() if k.startswith("其中：单价措施审减")), None)
    boq = num(boq_row[6]) if boq_row else None
    tot = num(total_row[6]) if total_row else None
    det = num(det_row[6]) if det_row else None
    unit = num(unit_row[6]) if unit_row else None
    chk(road, "X4", "Σ明细审减 == 明细审减合计行", det is not None
        and abs(det - s_detail) <= Decimal("0.005"), "行=%s Σ=%s" % (det, s_detail))
    chk(road, "X4b", "单价措施审减行 == 明细合计 − 分部分项", unit is not None
        and det is not None and boq is not None and abs(unit - (det - boq)) <= Decimal("0.005"),
        "行=%s 算式=%s" % (unit, None if (det is None or boq is None) else det - boq))
    gap_row = next((r for k, r in foot.items() if k.startswith("差额（措施/规费/税金）")), None)
    gap = num(gap_row[6]) if gap_row else None
    chk(road, "X4c", "差额行 == 总造价审减 − 明细审减合计", gap is not None
        and tot is not None and det is not None and abs(gap - (tot - det)) <= Decimal("0.005"),
        "行=%s 算式=%s" % (gap, None if (tot is None or det is None) else tot - det))

    doc = pymupdf.open(report_pdf)
    text = "".join(p.get_text() for p in doc)
    pages = doc.page_count
    flat = text.replace("\n", "")
    miss = [e for e in ELEMENTS if e.replace("一、", "一、") not in flat]
    chk(road, "X5", "报告七要素", not miss, "缺=%s" % miss)
    chk(road, "X6", "封面块（工程/单位工程/三数）",
        all(k in flat for k in ("工程名称：", "单位工程：", "送审金额", "审定金额", "审减金额")), "")
    m1 = re.search(r"送审金额（v1）：([\d,]+\.\d{2})", flat)
    m2 = re.search(r"审定金额（v2）：([\d,]+\.\d{2})", flat)
    m3 = re.search(r"审减金额：(-?[\d,]+\.\d{2})", flat)
    chk(road, "X7", "报审三数两位小数带千分位", bool(m1 and m2 and m3),
        "v1=%s v2=%s 减=%s" % (m1 and m1.group(1), m2 and m2.group(1), m3 and m3.group(1)))
    if m1 and m3:
        v1 = num(m1.group(1))
        red = num(m3.group(1))
        rate = (red / v1 * 100) if v1 else None
        m4 = re.search(r"审减率\s*(-?[\d.]+)%", flat)
        chk(road, "X8", "审减率可复算", rate is not None and m4 is not None
            and abs(Decimal(m4.group(1)) - rate.quantize(Decimal("0.01"))) <= Decimal("0.02"),
            "复算=%s 件内=%s" % (rate and rate.quantize(Decimal("0.01")),
                                m4 and m4.group(1)))
    chk(road, "X9", "报告审减 = 对比表总造价差", red is not None and tot is not None
        and abs(red - tot) <= Decimal("0.01"), "报告=%s 表=%s" % (red, tot))
    junk = [w for w in ("None", "nan", "{{", "TODO", "Traceback") if w in flat]
    chk(road, "X10", "无占位/异常串", not junk, str(junk))
    size = os.path.getsize(report_pdf)
    chk(road, "X11", "PDF ≥2 页且 >10KB", pages >= 2 and size > 10240,
        "pages=%d size=%d" % (pages, size))

    # ---- X14 范围句条数必须与明细对得上（D-03）----
    sm = SUMMARY.get(road) or {}
    m = re.search(r"共\s*(\d+)\s*条清单：其中\s*(\d+)\s*条有审减（已列明细）、"
                  r"\s*(\d+)\s*条审减为零未列明细", flat)
    zero = sm.get("零差异条数")
    chk(road, "X14", "范围句 总条数=有审减+零差异", bool(m) and zero is not None
        and int(m.group(1)) == len(detail_rows) + zero
        and int(m.group(2)) == len(detail_rows)
        and int(m.group(3)) == zero,
        "句=%s 明细=%d 零差异=%s" % (m.groups() if m else None, len(detail_rows), zero))

    # ---- X15 机器可读字段与表内行一致（Chief 2026-11-11：透明结论也要可机检）----
    need = ("其中_单价措施审减", "措施规费税金差额", "明细审减合计", "总造价审减")
    miss_f = [k for k in need if k not in sm]
    pairs = [("其中_单价措施审减", unit), ("措施规费税金差额", gap),
             ("明细审减合计", det), ("总造价审减", tot)]
    mism = [(k, sm.get(k), str(v)) for k, v in pairs
            if k in sm and (v is None or abs(Decimal(str(sm[k])) - v) > Decimal("0.005"))]
    chk(road, "X15", "JSON 口径字段 == 表内同行", not miss_f and not mism,
        "缺字段=%s 不一致=%s" % (miss_f, mism))

    # ---- X16 范围句的 N 必须等于源表 audit_diff 条数（D-03 的锚点，不信口头条数）----
    n_db = source_rows(road)
    chk(road, "X16", "范围句 N == project.db audit_diff 条数", bool(m) and n_db is not None
        and int(m.group(1)) == n_db, "句=%s 库=%s" % (m and m.group(1), n_db))
    doc.close()


def main():
    roads = sorted(x for x in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, x)))
    if not roads:
        print("没有可核的真实件目录：%s" % ROOT)
        return 2
    print("真实件目录 %d 个：%s" % (len(roads), "、".join(roads)))
    load_summary()
    print("机器可读口径字段：%s（%d 路）"
          % (SUMMARY_JSON, len(SUMMARY)))
    for road in roads:
        check_one(road, os.path.join(ROOT, road))
    per = len(OK) + len(BAD)
    res = {
        "roads": len(roads), "checks": per, "pass": len(OK), "fail": len(BAD),
        "per_road": per // max(1, len(roads)),
        "results": "PASS" if not BAD else "FAIL",
        "failures": DETAIL,
        "复现": "python tools\\reports\\verify_forms.py",
    }
    io.open(REPORT_MD, "w", encoding="utf-8").write(
        json.dumps(res, ensure_ascii=False, indent=1))
    print("REPORT_FORMS_RESULT=%s pass=%d fail=%d 每路 %d 项 共 %d 路"
          % (res["results"], len(OK), len(BAD), res["per_road"], len(roads)))
    print("落盘：%s" % REPORT_MD)
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
