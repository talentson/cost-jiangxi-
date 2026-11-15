# -*- coding: utf-8 -*-
"""真实工程审核报告生成：审减对比表（xlsx/ods/pdf）+ 审核报告（fodt/odt/pdf）。

数据源：project.db（out\\projects\\real\\白改黑-<路名>\\project.db，由 import_real_project.py 导入）
同源约束：报告附表合计 == 对比表明细合计 == project.db version_info(v2−v1) == 源表增减分析该路增减。
单价口径：2017 单价一律标「源自源表·未复算」；2004 子目 REAL 另列，不与 2017 混列。

用法：
  & $py tools\\reports\\gen_real_audit.py --all
  & $py tools\\reports\\gen_real_audit.py --dir out\\projects\\real\\白改黑-合盛路
"""
import argparse
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_report_fodt as fodt  # noqa: E402

ROOT = os.environ.get("JXJIA_WS") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ_ROOT = os.path.join(ROOT, "out", "projects", "real")
OUT_ROOT = os.path.join(ROOT, "out", "reports", "real_audit")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
SOFFICE_COM = r"C:\Program Files\LibreOffice\program\soffice.com"


def office_candidates():
    """soffice.exe 在有残留实例时会静默失败（rc=1、无输出）；soffice.com 正常。
    两个都试，谁真的产出文件算谁。"""
    out = [os.environ.get("JXJIA_SOFFICE") or SOFFICE]
    if os.path.exists(SOFFICE_COM):
        out.append(SOFFICE_COM)
    return [x for x in out if x]
PROFILE = os.environ.get("JXJIA_LO_PROFILE") or os.path.join(ROOT, "_lo_profile_report")
TEMP = os.environ.get("JXJIA_TEMP") or os.path.join(ROOT, "_tmp")

REASON_CN = {
    "QTY_CHANGE": "清单工程量变化",
    "PRICE_CHANGE": "清单单价调整",
    "QTY_PRICE_CHANGE": "清单量与价同时调整",
    "ITEM_MISMATCH": "清单错套",
    "ITEM_ADD": "清单增加",
    "ITEM_DELETE": "清单删除",
    "SUB_MISMATCH": "子目错套",
    "SUB_DELETE": "子目删除",
    "SUB_ADD": "子目增加",
    "SUB_QTY_CHANGE": "子目工程量变化",
    "OTHER": "其他/未分类",
}


def D(x):
    return Decimal(str(x)) if x is not None else Decimal(0)


def m2(x):
    return D(x).quantize(Decimal("0.01"))


def out_utf8():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def load(db):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    if "audit_diff" not in tabs or "version_info" not in tabs:
        con.close()
        return None, None, None, None, None
    proj = con.execute("select * from project limit 1").fetchone()
    ver = {r["ver"]: dict(r) for r in con.execute("select * from version_info")}
    diffs = [dict(r) for r in con.execute("select * from audit_diff order by diff_amount")]
    checks = [dict(r) for r in con.execute("select * from check_result")]
    cols = [r[1] for r in con.execute("PRAGMA table_info(boq_subitem)")]
    sel = ["quota_code", "content"]
    for c in ("price_grade", "unit_price", "price_src"):
        sel.append(c if c in cols else "NULL as " + c)
    subs = [dict(r) for r in con.execute("select %s from boq_subitem" % ",".join(sel))]
    con.close()
    return proj, ver, diffs, checks, subs


def build_xlsx(proj, ver, diffs, out_dir, road, boq_reduce=None, zero_count=0):
    os.makedirs(out_dir, exist_ok=True)
    xlsx = os.path.join(out_dir, "审减对比表_%s.xlsx" % road)
    wb = Workbook()
    ws = wb.active
    ws.title = "审减对比"
    thin = Side(style="thin", color="A6A6A6")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="E8EEF7")

    ws.merge_cells("A1:N1")
    c = ws.cell(row=1, column=1,
                value="%s 竣工结算审核 送审 vs 审定 审减对比表" % (proj["project_name"] or ""))
    c.font = Font(bold=True, size=13)
    c.alignment = Alignment(horizontal="center")
    ws.merge_cells("A2:N2")
    ws.cell(row=2, column=1,
            value="单位工程：%s　金额单位：元　版本：v1=审核书送审 / v2=审核书审定　数据源：审核书 + 增减分析数据"
                  % (proj["road"] or proj["name"])).font = Font(size=9)

    heads = ["序号", "项目编码", "项目名称", "计量单位", "送审工程量", "送审综合单价", "送审合价",
             "审定量", "审定综合单价", "审定合价", "审减额", "审减率(%)", "原因码", "原因/说明"]
    width = [6, 16, 30, 8, 12, 12, 14, 12, 12, 14, 13, 10, 18, 22]
    for i, (h, w) in enumerate(zip(heads, width), 1):
        cell = ws.cell(row=4, column=i, value=h)
        cell.font = Font(bold=True)
        cell.fill = hdr_fill
        cell.border = border
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
        ws.column_dimensions[ws.cell(row=4, column=i).column_letter].width = w
    r = 5
    total = {"a1": Decimal(0), "a2": Decimal(0), "d": Decimal(0)}
    for i, d in enumerate(diffs, 1):
        a1, a2, dd = m2(d["amount1"]), m2(d["amount2"]), m2(d["diff_amount"])
        total["a1"] += a1
        total["a2"] += a2
        total["d"] += dd
        vals = [i, d["code"], d["name"], d["unit"],
                float(d["qty1"]) if d["qty1"] is not None else None,
                float(d["price1"]) if d["price1"] is not None else None, float(a1),
                float(d["qty2"]) if d["qty2"] is not None else None,
                float(d["price2"]) if d["price2"] is not None else None, float(a2),
                float(dd),
                float(m2(d["diff_rate"])) if d["diff_rate"] is not None else None,
                d["reason_code"], (d["reason_detail"] or "")[:60]]
        for j, v in enumerate(vals, 1):
            cell = ws.cell(row=r, column=j, value=v)
            cell.border = border
            if j in (5, 6, 7, 8, 9, 10, 11, 12):
                cell.number_format = "#,##0.00"
            if j in (3, 14):
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    # 合计行
    ws.cell(row=r, column=1, value="合计").font = Font(bold=True)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    for col, v in ((6, None), (7, float(total["a1"])), (9, None), (10, float(total["a2"])),
                   (11, float(total["d"]))):
        if v is not None:
            cell = ws.cell(row=r, column=col, value=v)
            cell.number_format = "#,##0.00"
            cell.font = Font(bold=True)
    ws.cell(row=r, column=14, value="同源自检：见下").font = Font(size=9)
    r += 2
    v1 = D(ver.get("v1", {}).get("total"))
    v2 = D(ver.get("v2", {}).get("total"))
    checks = [
        ("明细送审合价合计", total["a1"]),
        ("明细审定合价合计", total["a2"]),
        ("明细审减合计", total["d"]),
        ("v2 审定 − v1 送审（总造价）", m2(v2 - v1)),
        ("分部分项审减（费1 分部分项 审定−送审）", m2(D(ver.get("v2", {}).get("a")) - D(ver.get("v1", {}).get("a")))),
    ]
    if boq_reduce is not None:
        # 明细含「可计量清单」里的单价措施行，比分部分项多出的部分单独具名，
        # 否则滨江西路这类会"差 22.99"却看不出差在哪。
        checks.append(("其中：单价措施审减（明细合计 − 分部分项）",
                       m2(total["d"] - boq_reduce)))
    # 两个口径的差额也要具名：总造价审减 − 明细审减合计 = 措施/规费/税金，
    # 否则底稿复核会把 1,124,498.18 这种差额当错误来追。
    checks.append(("差额（措施/规费/税金）= 总造价审减 − 明细审减合计",
                   m2(m2(v2 - v1) - total["d"])))
    ws.cell(row=r, column=1, value="口径与同源自检").font = Font(bold=True)
    r += 1
    for name, val in checks:
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=7, value=float(val)).number_format = "#,##0.00"
        r += 1
    if zero_count:
        ws.cell(row=r, column=1,
                value="零差异清单（送审=审定，审减额 0）%d 条，未列入明细，仅计数留痕"
                      % zero_count).font = Font(size=9)
        r += 1
    ws.cell(row=r, column=1, value="说明：明细为分部分项与可计量清单（送审 vs 审定）；"
                                   "总造价审减另含措施/规费/税金。2017 单价源自源表·未复算。").font = Font(size=9)
    wb.save(xlsx)
    return xlsx, total


def convert(src, out_dir, fmts=("ods", "pdf")):
    os.makedirs(TEMP, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = TEMP
    env["TMP"] = TEMP
    url = "file:///" + PROFILE.replace("\\", "/").replace(" ", "%20")
    outs = []
    for fmt in fmts:
        target = os.path.join(out_dir, os.path.splitext(os.path.basename(src))[0] + "." + fmt)
        for exe in office_candidates():
            try:
                os.remove(target)
            except OSError:
                pass
            subprocess.run([exe, "--headless", "--norestore", "--nologo",
                            "-env:UserInstallation=" + url,
                            "--convert-to", fmt, "--outdir", out_dir, src],
                           env=env, capture_output=True, timeout=300)
            if os.path.exists(target):
                break
        outs.append(target)
    return outs


def gen_one(db, out_root=OUT_ROOT):
    proj, ver, diffs, checks, subs = load(db)
    if proj is None:
        return None
    road = proj["road"] or proj["name"]
    out_dir = os.path.join(out_root, road)
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    # 审减额为 0 的清单（送审=审定）不列入明细，只计数留痕：它不是审减，
    # 混在对比表里会让「逐行核对」看不出信号。
    zero_count = sum(1 for d in diffs if m2(d["diff_amount"]) == 0)
    diffs = [d for d in diffs if m2(d["diff_amount"]) != 0]
    # 分部分项审减只算 kind='分部分项'（单价措施单列，否则滨江西路会多 22.99）
    cols = [r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(audit_diff)")]
    boq_reduce = None
    if "kind" in cols:
        con = sqlite3.connect(db)
        boq_reduce = m2(con.execute(
            "select sum(diff_amount) from audit_diff where kind='分部分项'").fetchone()[0] or 0)
        con.close()
    xlsx, total = build_xlsx(proj, ver, diffs, out_dir, road, boq_reduce, zero_count)
    ods, pdf = convert(xlsx, out_dir)

    v1 = D(ver.get("v1", {}).get("total"))
    v2 = D(ver.get("v2", {}).get("total"))
    reduce_total = m2(v2 - v1)
    if boq_reduce is None:
        boq_reduce = total["d"]
    src_reduce = m2(D(ver.get("v2", {}).get("a")) - D(ver.get("v1", {}).get("a")))
    # 理由分布
    by_reason = {}
    for d in diffs:
        k = d["reason_code"] or "OTHER"
        by_reason.setdefault(k, Decimal(0))
        by_reason[k] += m2(d["diff_amount"])
    top_reason = sorted(by_reason.items(), key=lambda x: abs(x[1]), reverse=True)[:4]
    ratio = (reduce_total / v1 * 100) if v1 else None

    same_source = (boq_reduce == src_reduce)
    headers = ["序号", "项目编码", "项目名称", "送审合价", "审定合价", "审减额", "原因码"]
    rows = []
    for i, d in enumerate(diffs[:22], 1):
        rows.append([str(i), d["code"], (d["name"] or "")[:18],
                     "%.2f" % float(m2(d["amount1"])), "%.2f" % float(m2(d["amount2"])),
                     "%.2f" % float(m2(d["diff_amount"])), d["reason_code"]])
    rows.append(["合计", "", "前 22 条", "%.2f" % float(total["a1"]), "%.2f" % float(total["a2"]),
                 "%.2f" % float(total["d"]), ""])
    meta = [
        "工程名称：%s" % (proj["project_name"] or ""),
        "单位工程：%s" % road,
        "送审金额（v1）：%s 元" % ("{:,.2f}".format(float(v1))),
        "审定金额（v2）：%s 元" % ("{:,.2f}".format(float(v2))),
        "审减金额：{:,.2f} 元（审减率 {:.2f}%）".format(float(reduce_total),
                                                    float(ratio) if ratio is not None else 0),
        "审核日期：2021-04-02（源表签署表）",
        "数据来源：审核书【费1】【分部1】+ 增减分析数据 + 竣工结算定案表",
    ]
    basis = [
        "《建设工程工程量清单计价规范》GB 50500-2013（2013 清单口径）",
        "《江西省建筑与装饰、通用安装、市政工程费用定额》（2017 版）",
        "委托方提供的送审结算书、竣工图、现场签证与增减分析数据（2021-04-02 审定）",
        "本机导入链路：项目库 project.db（v1 送审 / v2 审定 / v3 结算审核），逐行带来源行号",
    ]
    n_all = len(diffs) + zero_count          # 源表【分部1】清单条数
    unit_reduce = m2(total["d"] - boq_reduce)   # 明细里单价措施那部分
    gap_all = m2(reduce_total - total["d"])     # 总造价审减 − 明细审减合计（措施/规费/税金）
    scope = ("本次审核范围为本单位工程施工图范围内分部分项与可计量清单的送审与审定对比，"
             "共 %d 条清单：其中 %d 条有审减（已列明细）、%d 条审减为零未列明细；"
             "措施项目、规费、税金按审核书口径同表列示。"
             % (n_all, len(diffs), zero_count))
    concl = ("经审核，送审金额 {:,.2f} 元，审定金额 {:,.2f} 元，审减 {:,.2f} 元，审减率 {:.2f}%。"
             "审减主要构成：{}。分部分项审减 {:,.2f} 元，与增减分析数据「分部分项」行"
             "{}。"
             ).format(float(v1), float(v2), float(reduce_total),
                      float(ratio) if ratio is not None else 0,
                      "、".join("%s %s 元" % (REASON_CN.get(k, k), "{:,.2f}".format(float(v)))
                               for k, v in top_reason),
                      float(boq_reduce),
                      "一致（差 0.00）" if same_source else "存在差异，见附表自检")
    footer = [
        "自检：明细审减合计 = %s；分部分项审减 = %s；与源表增减分析「分部分项」%s；"
        "总造价审减（v2−v1）= %s。"
        % ("{:,.2f}".format(float(total["d"])), "{:,.2f}".format(float(src_reduce)),
           "差 0.00" if same_source else "不一致",
           "{:,.2f}".format(float(reduce_total))),
        "两个口径不要混比：明细审减合计 %s（分部分项与可计量清单，%d 条有差异）；"
        "总造价审减 %s（另含措施/规费/税金 %s）；明细中单价措施审减 %s。"
        "四者关系：明细合计 + 差额 = 总造价审减，差额不是错误。"
        % ("{:,.2f}".format(float(total["d"])), len(diffs),
           "{:,.2f}".format(float(reduce_total)), "{:,.2f}".format(float(gap_all)),
           "{:,.2f}".format(float(unit_reduce))),
        "口径声明：2017 序列单价源自源表·未复算（copied_from_source），报表不与 2004 REAL 复算单价混列；"
        "措施/规费为源表照抄，税金为基数×费率复算。",
        "2004 REAL 覆盖（数据侧 2026-11-09）：安装 39/39、土建 39/39、装饰 35/35（基础定额抽样）；"
        "市政 4,989/5,203=95.9%、园林 410/413=99.3%（全量定额记录）。换算变体标 SRC_COPIED，不冒充 REAL。",
        "本报告由 jxjia 引擎自动生成，明细与对比表同源（同一份 audit_diff 数据）。",
    ]
    if subs:
        footer.append("编辑痕迹：本项目已有 %d 条组价编辑（price_grade=%s）。"
                      % (len(subs), ",".join(sorted(set(s["price_grade"] or "" for s in subs)))))
    base = "竣工结算审核报告_%s" % road
    cover = {
        "main": "竣工结算审核报告",
        "sub": "%s · %s" % (proj["project_name"] or "", road),
        "fields": [
            "送审金额（v1）：{:,.2f} 元".format(float(v1)),
            "审定金额（v2）：{:,.2f} 元".format(float(v2)),
            "审减金额：{:,.2f} 元（审减率 {:.2f}%）".format(
                float(reduce_total), float(ratio) if ratio is not None else 0),
            "审核方式：送审 vs 审定 对比审核（逐清单）",
            "数据来源：审核书【费1】【分部1】+ 增减分析数据 + 竣工结算定案表",
        ],
        "footer": ["审核单位：jxjia 计价引擎（自动生成）", "报告日期：2026-11-09"],
    }
    f, o, p = fodt.build_round_report(out_dir, base, "竣工结算审核报告（%s）" % road,
                                      meta, basis, scope, concl, headers, rows, footer,
                                      subtitle="（真实工程：白改黑道路及梧桐大道附属工程；"
                                               "数据源为审核书与增减分析数据，非合成样例）",
                                      cover=cover)
    return {"road": road, "dir": out_dir, "xlsx": xlsx, "ods": ods, "pdf": pdf,
            "report_odt": o, "report_pdf": p,
            "v1": float(v1), "v2": float(v2), "reduce": float(reduce_total),
            "boq_reduce": float(boq_reduce), "src_reduce": float(src_reduce),
            "same_source": same_source, "diffs": len(diffs),
            "zero_diff": zero_count,
            "source_rows": n_all,
            # ---- 机器可读的口径字段（chief 2026-11-11 要求：透明结论也必须可机检）----
            "明细审减合计": float(total["d"]),
            "总造价审减": float(reduce_total),
            "措施规费税金差额": float(gap_all),
            "其中_单价措施审减": float(unit_reduce),
            "分部分项审减": float(boq_reduce),
            "源表清单条数": n_all,
            "有审减条数": len(diffs),
            "零差异条数": zero_count,
            "核对式": {
                "其中_单价措施审减": "明细审减合计 - 分部分项审减",
                "措施规费税金差额": "总造价审减 - 明细审减合计",
                "源表清单条数": "有审减条数 + 零差异条数",
            },
            "top_reason": {k: float(v) for k, v in top_reason}}


def main(argv=None):
    out_utf8()
    ap = argparse.ArgumentParser(description="真实工程审核报告（审减对比表 + 审核报告）")
    ap.add_argument("--dir", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    a = ap.parse_args(argv)
    targets = []
    if a.dir:
        targets.append(os.path.join(a.dir, "project.db"))
    if a.all:
        for name in sorted(os.listdir(PROJ_ROOT)):
            db = os.path.join(PROJ_ROOT, name, "project.db")
            if os.path.exists(db) and "项目级" not in name:
                targets.append(db)
    if not targets:
        ap.error("需要 --dir 或 --all")
    os.makedirs(a.out, exist_ok=True)
    results, bad = [], 0
    for db in targets:
        r = gen_one(db, a.out)
        if r is None:
            continue
        results.append(r)
        flag = "PASS" if r["same_source"] else "FAIL"
        if not r["same_source"]:
            bad += 1
        print("%-4s %-10s v1=%14.2f v2=%14.2f 审减=%12.2f 分部分项审减=%12.2f 源表=%12.2f 差=%s"
              % (flag, r["road"], r["v1"], r["v2"], r["reduce"], r["boq_reduce"],
                 r["src_reduce"], "0.00" if r["same_source"] else "≠0"))
        print("     产物：%s（ods/pdf）+ %s（odt/pdf）"
              % (os.path.basename(r["ods"]), os.path.basename(r["report_odt"])))
    with open(os.path.join(a.out, "真实审核报告_汇总.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("")
    print("REAL_AUDIT_REPORTS=%d FAIL=%d" % (len(results), bad))
    print("GEN_REAL_AUDIT=%s" % ("PASS" if bad == 0 else "FAIL"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
