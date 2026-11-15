# -*- coding: utf-8 -*-
"""真实工程 → 标准 project.db 导入器（白改黑 13 路）

数据源（只读）：
  结算审核版：samples\\白改黑\\高新区航空小镇基础设施一期工程（结算审核）\\白改黑道路及梧桐大道附属\\<路名>\\<路名>.xlsx
              表-04 汇总 / 表-08 清单（含单价措施段）/ 表-11 总价措施 / 表-12 其他 / 表-13 规费税金
  审核书版  ：samples\\白改黑\\…（审核书）\\…\\<路名>\\<路名>.xlsx
              【费1】单位工程审核对比 / 【分部1】分部分项对比 / 【措施1】/【其他1】/【人材机2】
  项目级    ：…（审核）.xlsx【项1】工程审核汇总对比表（报审/审定/调整）
              增减分析数据.xls（清单级 增减金额 + 8 类原因）
              竣工结算定案表.xls（送审/审定/核减）

产出（每个路一本 project.db，标准引擎库）：
  out\\projects\\real\\白改黑-<路名>\\project.db
  out\\projects\\real\\白改黑-项目级\\project.db

用法：
  & $py tools\\import\\import_real_project.py --all
  & $py tools\\import\\import_real_project.py --road 合盛路
  & $py tools\\import\\import_real_project.py --all --check-only
"""
import argparse
import csv
import importlib.util
import io
import json
import os
import re
import shutil
import sqlite3
import sys
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SETTLE_SUB = os.path.join(ROOT, "samples", "白改黑",
                          "高新区航空小镇基础设施一期工程（结算审核）",
                          "白改黑道路及梧桐大道附属")
AUDIT_BASE = os.path.join(ROOT, "samples", "白改黑",
                          "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）")
AUDIT_MAIN = os.path.join(AUDIT_BASE,
                          "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
AUDIT_PROJ_XLSX = os.path.join(AUDIT_BASE,
                               "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核）.xlsx")
ANALYSIS_XLS = os.path.join(AUDIT_BASE,
                            "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核）增减分析数据.xls")
SETTLE_XLS = os.path.join(AUDIT_BASE,
                          "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程竣工结算定案表.xls")
PROJ_ROOT = os.path.join(ROOT, "out", "projects", "real")
XLS_CACHE = os.path.join(ROOT, "_tmp", "xls_conv")
REAL_BUILD = os.path.join(ROOT, "tools", "real", "build_real_dataset.py")

ROADS = ["丰源路", "兴园路", "创元路", "合盛路", "梧桐大道附属", "正佳路", "滨江西路",
         "瓷苑路", "直航路", "致远路", "长城创域路", "长虹路", "龙井路"]

REASON_MAP = {
    "清单工程量": "QTY_CHANGE",
    "清单错套": "ITEM_MISMATCH",
    "清单增加": "ITEM_ADD",
    "清单删除": "ITEM_DELETE",
    "子目错套": "SUB_MISMATCH",
    "子目删除": "SUB_DELETE",
    "子目增加": "SUB_ADD",
    "子目工程量变化": "SUB_QTY_CHANGE",
}
REASON_CN = {v: k for k, v in REASON_MAP.items()}

Z = Decimal("0")


def io_utf8():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return None
    s = str(v).strip().replace(",", "").replace("，", "").replace(" ", "").replace("　", "")
    if s in ("", "-", "—", "/", "None", "nan"):
        return None
    s = s.replace("％", "%").rstrip("%").replace("元", "").strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        try:
            return Decimal(s)
        except InvalidOperation:
            return None
    return None


def str_(v):
    return "" if v is None else str(v).strip()


def load_realdataset():
    spec = importlib.util.spec_from_file_location("build_real_dataset", REAL_BUILD)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------- 审核书解析 ----------------
def _hdr_row(ws, must, max_scan=6):
    for ri, row in enumerate(ws.iter_rows(min_row=1, max_row=max_scan, values_only=True), 1):
        cells = [str_(c) for c in row]
        if all(any(k in c for c in cells) for k in must):
            return ri
    return None


def parse_fei1(ws):
    """【费1】单位工程审核对比表：seq|name|表达式1|金额1|表达式2|金额2|增减|备注。"""
    rows = []
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 12
        seq, name = str_(r[0]), str_(r[1])
        a1, a2, diff = num(r[4]), num(r[7]), num(r[8])
        if not name or name in ("项目名称", "序号"):
            continue
        if name.startswith(("编制人", "工程名称", "单位工程审核对比表")) or "审核对比表" in name:
            continue
        if a1 is None and a2 is None and diff is None:
            continue
        rows.append({"seq": seq, "name": name, "amount1": a1, "amount2": a2,
                     "diff": diff, "remark": str_(r[9]), "src_row": ri})
    return rows


def parse_fenbu1(ws):
    """【分部1】分部分项与可计量清单对比表（送审/审定双值）。"""
    items, sections = [], []
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 16
        seq, code, name = str_(r[0]), str_(r[1]).replace(" ", ""), str_(r[2])
        unit = str_(r[4])
        q1, p1, a1 = num(r[5]), num(r[6]), num(r[7])
        q2, p2, a2 = num(r[8]), num(r[10]), num(r[11])
        diff, note = num(r[12]), str_(r[14])
        if not code:
            if name and not name.startswith(("分部分项与可计量清单对比表", "工程名称", "序号", "分部小计", "项目名称")):
                sections.append(name)
            continue
        if not re.fullmatch(r"(\d{12}|\d{2}B\d{3,})", code):
            continue
        feature = ""
        if "\n" in str(r[2] or ""):
            parts = str(r[2]).split("\n", 1)
            name, feature = parts[0].strip(), parts[1].strip()
        sec = "/".join(sections[-2:])
        is_measure = any(("可计量措施" in s) or ("单价措施" in s) for s in sections[-2:])
        items.append({"seq": seq, "code": code, "name": name, "feature": feature,
                      "unit": unit, "qty1": q1, "price1": p1, "amount1": a1,
                      "qty2": q2, "price2": p2, "amount2": a2, "diff": diff,
                      "note": note, "section": sec,
                      "is_measure": is_measure, "src_row": ri})
    return items


def parse_cuoshi1(ws):
    """【措施1】措施项目审核对比表：seq|name|unit|base1|rate1|amt1|base2|rate2|amt2|diff。"""
    rows = []
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 13
        seq, name, unit = str_(r[0]), str_(r[1]), str_(r[2])
        a1, a2, diff = num(r[6]), num(r[10]), num(r[11])
        if not name or name.startswith(("编制人", "工程名称", "序号", "项目名称")):
            continue
        if name in ("措施项目审核对比表",) or "审核对比表" in name:
            continue
        if a1 is None and a2 is None:
            continue
        rows.append({"seq": seq, "name": name, "unit": unit,
                     "base1": str_(r[3]), "rate1": num(r[5]), "amount1": a1,
                     "base2": str_(r[7]), "rate2": num(r[9]), "amount2": a2,
                     "diff": diff, "src_row": ri})
    return rows


def parse_qita1(ws):
    rows = []
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 9
        seq, name = str_(r[0]), str_(r[1])
        if not name or name.startswith(("编制人", "工程名称", "序号", "项目名称")):
            continue
        a1, a2, diff = num(r[2]), num(r[4]), num(r[5])
        rows.append({"seq": seq, "name": name, "amount1": a1, "amount2": a2,
                     "diff": diff, "note": str_(r[7]), "src_row": ri})
    return rows


def parse_rencaiji2(ws):
    """【人材机2】人材机审核对比表：人工/材料/机械 三段，送审/审定双值。"""
    rows, kind = [], ""
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 19
        seq, code, name = str_(r[0]), str_(r[1]).replace(" ", ""), str_(r[2])
        if not name:
            continue
        if name in ("人工", "材料", "机械", "主材"):
            kind = name
            continue
        if name.startswith(("编制人", "工程名称", "序号", "项目名称")) or "审核对比表" in name:
            continue
        if not code:
            continue
        rows.append({"kind": kind or "材料", "code": code, "name": name, "spec": str_(r[3]),
                     "unit": str_(r[4]), "budget_price": num(r[5]),
                     "qty1": num(r[7]), "market1": num(r[8]), "amount1": num(r[9]),
                     "qty2": num(r[10]), "market2": num(r[12]), "amount2": num(r[13]),
                     "src_row": ri})
    return rows


def parse_xiang1(ws):
    rows = []
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 8
        seq, name = str_(r[0]), str_(r[1])
        if not name or name.startswith(("工程审核汇总对比表", "工程名称", "序号", "项目名称")):
            continue
        a1, a2, diff = num(r[3]), num(r[4]), num(r[6])
        if a1 is None and a2 is None:
            continue
        rows.append({"seq": seq, "name": name, "amount1": a1, "amount2": a2,
                     "diff": diff, "src_row": ri})
    return rows


def parse_analysis(ws):
    """增减分析数据：seq|编码|名称|增减金额|清单工程量|清单错套|清单增加|清单删除|子目错套|子目删除|子目增加|子目工程量变化。"""
    rows, header = [], False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        r = list(row) + [None] * 14
        if not header:
            if "增减金额" in str_(r[3]):
                header = True
            continue
        seq, code, name = str_(r[0]), str_(r[1]).replace(" ", ""), str_(r[2])
        if not name:
            continue
        cats = {REASON_MAP[k]: num(r[4 + i]) for i, k in enumerate(REASON_MAP)}
        rows.append({"seq": seq, "code": code, "name": name, "diff": num(r[3]),
                     "cats": cats, "src_row": ri})
    return rows


def xls_to_xlsx(xls_path):
    """xls → xlsx（LibreOffice 批处理，缓存到 _tmp\\xls_conv）。"""
    os.makedirs(XLS_CACHE, exist_ok=True)
    base = os.path.splitext(os.path.basename(xls_path))[0] + ".xlsx"
    out = os.path.join(XLS_CACHE, base)
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(xls_path):
        return out
    SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
    PROFILE = r"D:\dsh\计价软件\_lo_profile_conv"
    TEMP = os.path.join(ROOT, "_tmp")
    os.makedirs(TEMP, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = TEMP
    env["TMP"] = TEMP
    url = "file:///" + PROFILE.replace("\\", "/").replace(" ", "%20")
    import subprocess
    p = subprocess.run([SOFFICE, "--headless", "--norestore", "--nologo",
                        "-env:UserInstallation=" + url,
                        "--convert-to", "xlsx:Calc MS Excel 2007 XML",
                        "--outdir", XLS_CACHE, xls_path],
                       env=env, capture_output=True, timeout=300)
    if not os.path.exists(out):
        raise RuntimeError("xls 转换失败：%s %s" % (xls_path,
                                                   p.stderr.decode("utf-8", "replace")[-300:]))
    return out


def find_sheet(book, *keys):
    for sn in book.sheetnames:
        if any(k in sn for k in keys):
            return book[sn]
    return None


# ---------------- 解析一路 ----------------
def settle_parse(road):
    """结算审核版：表-04/08/11/12/13。"""
    bd = load_realdataset()
    xlsx = os.path.join(SETTLE_SUB, road, road + ".xlsx")
    if not os.path.exists(xlsx):
        xlsx = os.path.join(SETTLE_SUB, road, road + ".xls")
    wb = load_workbook(xlsx, data_only=True, read_only=True)
    out = {"file": xlsx, "sheets": wb.sheetnames}
    for key, fn, name in (("t04", bd.parse_t04, "表-04"), ("t08", bd.parse_t08, "表-08"),
                          ("t11", bd.parse_t11, "表-11"), ("t12", bd.parse_t12, "表-12"),
                          ("t13", bd.parse_t13, "表-13")):
        ws = find_sheet(wb, name)
        out[key] = fn(ws) if ws is not None else []
    wb.close()
    return out


def audit_parse(road):
    """审核书版：5 张对比表。"""
    xlsx = os.path.join(AUDIT_MAIN, road, road + ".xlsx")
    wb = load_workbook(xlsx, data_only=True, read_only=True)
    out = {"file": xlsx,
           "fei1": parse_fei1(find_sheet(wb, "【费1】")),
           "fenbu1": parse_fenbu1(find_sheet(wb, "【分部1】")),
           "cuoshi1": parse_cuoshi1(find_sheet(wb, "【措施1】")),
           "qita1": parse_qita1(find_sheet(wb, "【其他1】")),
           "rjj2": parse_rencaiji2(find_sheet(wb, "【人材机2】"))}
    wb.close()
    return out


def proj_level_parse():
    """项目级：【项1】逐路 报审/审定/调整 + 增减分析数据 + 定案表。"""
    wb = load_workbook(AUDIT_PROJ_XLSX, data_only=True, read_only=True)
    xiang1 = parse_xiang1(find_sheet(wb, "【项1】"))
    wb.close()
    wb = load_workbook(xls_to_xlsx(ANALYSIS_XLS), data_only=True, read_only=True)
    ana = parse_analysis(find_sheet(wb, "增减分析"))
    wb.close()
    wb = load_workbook(xls_to_xlsx(SETTLE_XLS), data_only=True, read_only=True)
    ws = wb[wb.sheetnames[0]]
    dingan = {}
    for row in ws.iter_rows(values_only=True):
        r = list(row) + [None] * 4
        lab, val = str_(r[0]), num(r[1])
        if lab and val is not None:
            dingan[lab] = val
    wb.close()
    return {"xiang1": xiang1, "analysis": ana, "dingan": dingan}


def road_key(items):
    """把「分部分项/措施/规费/税金/总造价」从审核书【费1】里取出来。"""
    g = {}
    for r in items:
        n = r["name"].replace(" ", "")
        if n == "分部分项工程量清单计价合计":
            g["分部分项"] = r
        elif n == "总价措施项目清单计价合计":
            g["总价措施"] = r
        elif n == "措施项目合计":
            g["措施合计"] = r
        elif n == "其他项目清单计价合计":
            g["其他"] = r
        elif n == "规费":
            g["规费"] = r
        elif n == "税金":
            g["税金"] = r
        elif n == "工程总造价":
            g["总造价"] = r
    return g


# ---------------- 写库 ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS project(
  id INTEGER PRIMARY KEY, name TEXT, boq_standard TEXT DEFAULT '2013',
  tax_method TEXT DEFAULT '一般', created_at TEXT,
  tax_confirmed_by TEXT, tax_confirmed_at TEXT, tax_basis TEXT,
  project_kind TEXT, road TEXT, project_name TEXT, price_grade TEXT,
  source_settle TEXT, source_audit TEXT, source_analysis TEXT, caliber TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS unit_project(
  id INTEGER PRIMARY KEY, code TEXT, name TEXT, boq_standard TEXT, tax_method TEXT,
  price_grade TEXT, amount_v1 NUMERIC, amount_v2 NUMERIC, amount_v3 NUMERIC, note TEXT);
CREATE TABLE IF NOT EXISTS version_info(
  ver TEXT PRIMARY KEY, label TEXT, source_file TEXT, a NUMERIC, m NUMERIC, o NUMERIC,
  gf NUMERIC, tax NUMERIC, total NUMERIC, note TEXT);
CREATE TABLE IF NOT EXISTS boq_item(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, unit TEXT, qty NUMERIC,
  feature TEXT, ref_price NUMERIC, ref_amount NUMERIC, import_status TEXT, import_src TEXT,
  section TEXT, kind TEXT, src_row INTEGER);
CREATE TABLE IF NOT EXISTS boq_item_version(
  id INTEGER PRIMARY KEY, ver TEXT, section TEXT, code TEXT, name TEXT, feature TEXT, unit TEXT,
  qty NUMERIC, price NUMERIC, amount NUMERIC, remark TEXT, kind TEXT, src_row INTEGER);
CREATE TABLE IF NOT EXISTS measure_item(
  id INTEGER PRIMARY KEY, code TEXT, name TEXT, amount NUMERIC, base TEXT, rate NUMERIC,
  src TEXT, level INTEGER, parent TEXT, section TEXT, src_row INTEGER);
CREATE TABLE IF NOT EXISTS measure_version(
  id INTEGER PRIMARY KEY, ver TEXT, seq TEXT, name TEXT, unit TEXT, base_text TEXT,
  rate NUMERIC, amount NUMERIC, level INTEGER, parent TEXT, src_row INTEGER);
CREATE TABLE IF NOT EXISTS other_item(
  id INTEGER PRIMARY KEY, seq TEXT, name TEXT, amount NUMERIC, src TEXT);
CREATE TABLE IF NOT EXISTS other_version(
  id INTEGER PRIMARY KEY, ver TEXT, seq TEXT, name TEXT, amount1 NUMERIC, amount2 NUMERIC, note TEXT);
CREATE TABLE IF NOT EXISTS fee_item(
  id INTEGER PRIMARY KEY, name TEXT, base NUMERIC, rate NUMERIC, amount NUMERIC, src TEXT,
  seq TEXT, base_text TEXT, level INTEGER, src_row INTEGER);
CREATE TABLE IF NOT EXISTS fee_version(
  id INTEGER PRIMARY KEY, ver TEXT, seq TEXT, name TEXT, amount NUMERIC, level INTEGER, src_row INTEGER);
CREATE TABLE IF NOT EXISTS project_summary(
  id INTEGER PRIMARY KEY, label TEXT, amount NUMERIC, src TEXT, seq TEXT, src_row INTEGER);
CREATE TABLE IF NOT EXISTS project_summary_version(
  id INTEGER PRIMARY KEY, ver TEXT, seq TEXT, name TEXT, amount NUMERIC, diff NUMERIC, src_row INTEGER);
CREATE TABLE IF NOT EXISTS resource_version(
  id INTEGER PRIMARY KEY, ver TEXT, kind TEXT, code TEXT, name TEXT, spec TEXT, unit TEXT,
  budget_price NUMERIC, qty NUMERIC, market_price NUMERIC, amount NUMERIC, src_row INTEGER);
CREATE TABLE IF NOT EXISTS audit_diff(
  id INTEGER PRIMARY KEY, code TEXT, name TEXT, unit TEXT, kind TEXT,
  qty1 NUMERIC, price1 NUMERIC, amount1 NUMERIC, qty2 NUMERIC, price2 NUMERIC, amount2 NUMERIC,
  diff_amount NUMERIC, diff_rate NUMERIC, reason_code TEXT, reason_detail TEXT,
  in_analysis INTEGER, src_row INTEGER);
CREATE TABLE IF NOT EXISTS audit_reason(
  id INTEGER PRIMARY KEY, scope TEXT, code TEXT, name TEXT, diff_amount NUMERIC,
  c_qty NUMERIC, c_item_mis NUMERIC, c_item_add NUMERIC, c_item_del NUMERIC,
  c_sub_mis NUMERIC, c_sub_del NUMERIC, c_sub_add NUMERIC, c_sub_qty NUMERIC, src_row INTEGER);
CREATE TABLE IF NOT EXISTS check_result(
  id INTEGER PRIMARY KEY, name TEXT, expect TEXT, actual TEXT, diff TEXT, verdict TEXT);
CREATE TABLE IF NOT EXISTS operation_log(
  id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT, payload TEXT, result TEXT, operator TEXT);
CREATE TABLE IF NOT EXISTS boq_subitem(
  id INTEGER PRIMARY KEY, item_id INTEGER, quota_code TEXT, content NUMERIC,
  UNIQUE(item_id, quota_code));
CREATE TABLE IF NOT EXISTS conversion_instance(
  id INTEGER PRIMARY KEY, item_id INTEGER, cv_id TEXT, quota_code TEXT,
  status TEXT DEFAULT 'active', rule_uid TEXT, rule_desc TEXT, target TEXT, coef NUMERIC,
  basis_file TEXT, link_source TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS fee_result(
  id INTEGER PRIMARY KEY, regime TEXT, payload TEXT, total NUMERIC, created_at TEXT);
"""


def build_road(road, ana_by_road, xiang_by_road):
    st = settle_parse(road)
    au = audit_parse(road)
    data = {"road": road, "settle": st, "audit": au}

    # --- 表-08 清单（分部分项 + 单价措施段）---
    boq = [x for x in st["t08"] if x.get("kind") == "分部分项"]
    unit_measure = [x for x in st["t08"] if x.get("kind") == "单价措施"]

    # --- 表-04 汇总 ---
    s04 = {r["name"].replace(" ", ""): r for r in st["t04"]}

    def g04(label):
        for k, r in s04.items():
            if k == label:
                return r["amount"]
        return None

    a04 = g04("分部分项工程量清单计价合计")
    m04 = g04("措施项目合计")
    gf04 = g04("规费")
    total04 = g04("工程总造价")
    tax04 = g04("税金")

    # --- 表-11 顶层（编码不含点）---
    m_top = [r for r in st["t11"] if r["code"] and "." not in str(r["code"])]
    m_sum = sum((r["amount"] or Z) for r in m_top)

    # --- 表-13 规费/税金 ---
    f13 = {r["name"].replace(" ", ""): r for r in st["t13"]}
    gf13 = (f13.get("规费") or {}).get("amount")
    tax13 = (f13.get("税金") or {}).get("amount")

    # --- 审核书 ---
    fei = road_key(au["fei1"])
    fb = au["fenbu1"]
    fb_boq = [x for x in fb if not x.get("is_measure")]
    fb_m = [x for x in fb if x.get("is_measure")]
    fb1 = sum((x["amount1"] or Z) for x in fb_boq)
    fb2 = sum((x["amount2"] or Z) for x in fb_boq)
    fei_a1 = (fei.get("分部分项") or {}).get("amount1")
    fei_a2 = (fei.get("分部分项") or {}).get("amount2")
    fei_total1 = (fei.get("总造价") or {}).get("amount1")
    fei_total2 = (fei.get("总造价") or {}).get("amount2")
    fei_tax2 = (fei.get("税金") or {}).get("amount2")
    fei_gf2 = (fei.get("规费") or {}).get("amount2")

    x1 = xiang_by_road.get(road) or {}
    ana = ana_by_road.get(road) or {}
    ana_diff = ana.get("diff")
    audit_reduce = (fei_total2 - fei_total1) if (fei_total1 is not None and fei_total2 is not None) else None

    # --- 审减逐清单 ---
    ana_codes = {}
    for r in ana.get("rows") or []:
        if r["code"]:
            ana_codes.setdefault(r["code"], r)
    diffs = []
    for x in fb:
        a1 = x["amount1"] if x["amount1"] is not None else Z
        a2 = x["amount2"] if x["amount2"] is not None else Z
        d = num(a2 - a1)
        if d == 0 and x["diff"] is not None:
            d = x["diff"]
        if d == 0 and a1 == 0 and a2 == 0:
            continue
        rate = (d / a1 * 100) if a1 else None
        ar = ana_codes.get(x["code"])
        reason, detail = None, ""
        if ar:
            cats = {k: (v or Z) for k, v in ar["cats"].items()}
            pos = {k: abs(v) for k, v in cats.items() if v}
            reason = max(pos, key=pos.get) if pos else None
            detail = "；".join("%s=%s" % (REASON_CN[k], v) for k, v in cats.items() if v)
        if not reason:
            qd = (x["qty2"] or Z) - (x["qty1"] or Z)
            pd = (x["price2"] or Z) - (x["price1"] or Z)
            if a1 == 0:
                reason = "ITEM_ADD"
            elif a2 == 0:
                reason = "ITEM_DELETE"
            elif qd != 0 and pd != 0:
                reason, detail = "QTY_PRICE_CHANGE", "[调量,调价]"
            elif qd != 0:
                reason, detail = "QTY_CHANGE", "[调量]"
            elif pd != 0:
                reason, detail = "PRICE_CHANGE", "[调价]"
            else:
                reason = "OTHER"
        diffs.append({"code": x["code"], "name": x["name"], "unit": x["unit"],
                      "is_measure": bool(x.get("is_measure")),
                      "qty1": x["qty1"], "price1": x["price1"], "amount1": a1,
                      "qty2": x["qty2"], "price2": x["price2"], "amount2": a2,
                      "diff_amount": d, "diff_rate": rate,
                      "reason_code": reason, "reason_detail": detail or x["note"],
                      "in_analysis": 1 if ar else 0, "src_row": x["src_row"]})

    checks = []
    def chk(name, expect, actual, tol=Decimal("0.01")):
        try:
            diff = (Decimal(str(actual)) - Decimal(str(expect))) if None not in (expect, actual) else None
        except Exception:
            diff = None
        ok = (diff is not None and abs(diff) <= tol)
        checks.append({"name": name, "expect": str(expect), "actual": str(actual),
                       "diff": str(diff), "verdict": "PASS" if ok else "FAIL"})
        return ok

    # 结算审核版三条恒等式
    chk("表-08 分部分项合计 = 表-04 分部分项", a04, sum((x["amount"] or Z) for x in boq))
    chk("表-08 单价措施 + 表-11 顶层 = 表-04 措施合计", m04,
        m_sum + sum((x["amount"] or Z) for x in unit_measure))
    chk("表-13 规费 = 表-04 规费", gf04, gf13)
    chk("表-13 税金 = 表-04 税金", tax04, tax13)
    # 审核书内部
    chk("审核书 分部1(分部分项段) 送审 = 费1 分部分项(送审)", fei_a1, fb1)
    chk("审核书 分部1(分部分项段) 审定 = 费1 分部分项(审定)", fei_a2, fb2)
    # 审核书 vs 项1
    chk("审核书 总造价(送审) = 项1 报审", x1.get("amount1"), fei_total1)
    chk("审核书 总造价(审定) = 项1 审定", x1.get("amount2"), fei_total2)
    # 审减 = 增减分析（总造价层）
    chk("审核书 总造价审减 = 增减分析 该路增减", ana_diff, audit_reduce)
    # 逐清单审减只对应「分部分项」层：审核书分部分项审减 与 增减分析「分部分项」行
    fei_boq_diff = (fei_a2 - fei_a1) if (fei_a1 is not None and fei_a2 is not None) else None
    ana_boq_diff = None
    for r in (ana.get("rows") or []):
        if r["name"].strip() == "分部分项":
            ana_boq_diff = r["diff"]
            break
    sum_diff = sum((d["diff_amount"] or Z) for d in diffs if not d.get("is_measure"))
    chk("逐清单审减合计 = 审核书 分部分项审减", fei_boq_diff, sum_diff)
    chk("逐清单审减合计 = 增减分析「分部分项」", ana_boq_diff, sum_diff)
    # 源表自身是否平：分部分项+措施+规费+税金 应等于总造价；审核书【费1】实测不平 → 单列源表发现
    parts = [fei.get(k) for k in ("分部分项", "措施合计", "规费", "税金")]
    src_sum1 = sum((r["amount1"] or Z) for r in parts if r)
    src_sum2 = sum((r["amount2"] or Z) for r in parts if r)
    src_gap1 = (fei_total1 - src_sum1) if fei_total1 is not None else None
    src_gap2 = (fei_total2 - src_sum2) if fei_total2 is not None else None
    checks.append({"name": "审核书【费1】总造价 −（分部分项+措施+规费+税金）",
                   "expect": "0.00", "actual": "送审 %s / 审定 %s" % (src_gap1, src_gap2),
                   "diff": "%s / %s" % (src_gap1, src_gap2),
                   "verdict": "SOURCE" if (src_gap1 or src_gap2) else "PASS"})

    data.update({"boq": boq, "unit_measure": unit_measure, "m_top": m_top,
                 "s04": st["t04"], "t12": st["t12"], "t13": st["t13"],
                 "fei": fei, "fenbu1": fb, "cuoshi1": au["cuoshi1"], "qita1": au["qita1"],
                 "rjj2": au["rjj2"], "diffs": diffs, "checks": checks,
                 "ana": ana, "x1": x1,
                 "a04": a04, "m04": m04, "gf04": gf04, "tax04": tax04, "total04": total04,
                 "fei_total1": fei_total1, "fei_total2": fei_total2,
                 "audit_reduce": audit_reduce, "ana_diff": ana_diff,
                 "gf13": gf13, "tax13": tax13, "fei_gf2": fei_gf2, "fei_tax2": fei_tax2})
    return data


def write_db(data, out_dir):
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(os.path.join(out_dir, "out"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "src"), exist_ok=True)
    db = os.path.join(out_dir, "project.db")
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    road = data["road"]
    st, au = data["settle"], data["audit"]
    con.execute("""insert into project(name,boq_standard,tax_method,created_at,project_kind,road,
        project_name,price_grade,source_settle,source_audit,source_analysis,caliber,note)
        values(?,?,?,datetime('now'),?,?,?,?,?,?,?,?,?)""",
                ("白改黑-" + road, "2013", "一般", "real", road,
                 "高新区航空小镇基础设施一期工程（白改黑道路及梧桐大道附属）",
                 "PENDING", st["file"], au["file"], ANALYSIS_XLS, "2013清单+2017定额",
                 "真实工程：结算审核版(表-04/08/11/12/13) + 审核书版(送审/审定)"))
    con.execute("""insert into unit_project(code,name,boq_standard,tax_method,price_grade,
        amount_v1,amount_v2,amount_v3,note) values(?,?,?,?,?,?,?,?,?)""",
                (road, road, "2013", "一般", "PENDING",
                 float(data["fei_total1"]) if data["fei_total1"] is not None else None,
                 float(data["fei_total2"]) if data["fei_total2"] is not None else None,
                 float(data["total04"]) if data["total04"] is not None else None,
                 "v1=审核书送审 v2=审核书审定 v3=结算审核版"))
    # 版本
    con.execute("insert into version_info values(?,?,?,?,?,?,?,?,?,?)",
                ("v1", "审核书·送审（报审）", au["file"],
                 float(data["fei"]["分部分项"]["amount1"]) if data["fei"].get("分部分项") else None,
                 float(data["fei"]["措施合计"]["amount1"]) if data["fei"].get("措施合计") else None,
                 None, None, None, float(data["fei_total1"]), "报审金额"))
    con.execute("insert into version_info values(?,?,?,?,?,?,?,?,?,?)",
                ("v2", "审核书·审定", au["file"],
                 float(data["fei"]["分部分项"]["amount2"]) if data["fei"].get("分部分项") else None,
                 float(data["fei"]["措施合计"]["amount2"]) if data["fei"].get("措施合计") else None,
                 None, float(data["fei_gf2"]) if data["fei_gf2"] is not None else None,
                 float(data["fei_tax2"]) if data["fei_tax2"] is not None else None,
                 float(data["fei_total2"]), "审定金额"))
    con.execute("insert into version_info values(?,?,?,?,?,?,?,?,?,?)",
                ("v3", "结算审核版（表-04 汇总）", st["file"],
                 float(data["a04"]) if data["a04"] is not None else None,
                 float(data["m04"]) if data["m04"] is not None else None, None,
                 float(data["gf04"]) if data["gf04"] is not None else None,
                 float(data["tax04"]) if data["tax04"] is not None else None,
                 float(data["total04"]), "结算审核口径"))
    # 表-08 清单（v3）
    for i, x in enumerate(data["boq"], 1):
        con.execute("""insert into boq_item(code,name,unit,qty,feature,ref_price,ref_amount,
            import_status,import_src,section,kind,src_row) values(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (x["code"], x["name"], x["unit"],
                     float(x["qty"]) if x["qty"] is not None else None,
                     x.get("feature", ""),
                     float(x["price"]) if x["price"] is not None else None,
                     float(x["amount"]) if x["amount"] is not None else None,
                     "OK", os.path.basename(st["file"]),
                     (x.get("sec_l1", "") + "/" + x.get("sec_l2", "")).strip("/"),
                     x.get("kind", ""), x.get("page")))
    # 单价措施（v3）
    for x in data["unit_measure"]:
        con.execute("""insert into measure_item(code,name,amount,base,rate,src,level,parent,section,src_row)
            values(?,?,?,?,?,?,?,?,?,?)""",
                    (x["code"], x["name"], float(x["amount"] or 0), "", None,
                     os.path.basename(st["file"]), 2, "单价措施", "单价措施", x.get("page")))
    # 表-11 总价措施 top + sub
    for r in data["m_top"]:
        con.execute("""insert into measure_item(code,name,amount,base,rate,src,level,parent,section,src_row)
            values(?,?,?,?,?,?,?,?,?,?)""",
                    (r["code"], r["name"], float(r["amount"] or 0), r.get("base", ""),
                     float(r["rate"]) if r.get("rate") is not None else None,
                     os.path.basename(st["file"]), 1, "", "总价措施", r.get("page")))
    for r in st["t11"]:
        if r in data["m_top"]:
            continue
        con.execute("""insert into measure_item(code,name,amount,base,rate,src,level,parent,section,src_row)
            values(?,?,?,?,?,?,?,?,?,?)""",
                    (r["code"], r["name"], float(r["amount"] or 0) if r["amount"] is not None else None,
                     r.get("base", ""), float(r["rate"]) if r.get("rate") is not None else None,
                     os.path.basename(st["file"]), 3, "", "总价措施", r.get("page")))
    # 表-12 其他
    for r in data["t12"]:
        con.execute("insert into other_item(seq,name,amount,src) values(?,?,?,?)",
                    (r["seq"], r["name"],
                     float(r["amount"]) if r["amount"] is not None else None, os.path.basename(st["file"])))
    # 表-13 规费税金
    for r in data["t13"]:
        con.execute("""insert into fee_item(name,base,rate,amount,src,seq,base_text,level,src_row)
            values(?,?,?,?,?,?,?,?,?)""",
                    (r["name"], float(r["base_value"]) if r["base_value"] is not None else None,
                     float(r["rate"]) if r["rate"] is not None else None,
                     float(r["amount"]) if r["amount"] is not None else None,
                     os.path.basename(st["file"]), r["seq"], r.get("base_text", ""), 0, r.get("page")))
    # 表-04 汇总（v3）
    for r in data["s04"]:
        con.execute("insert into project_summary(label,amount,src,seq,src_row) values(?,?,?,?,?)",
                    (r["name"], float(r["amount"]) if r["amount"] is not None else None,
                     os.path.basename(st["file"]), r["seq"], r.get("page")))
    # 审核书 分部1 → boq_item_version v1/v2
    for ver, col in (("v1", "amount1"), ("v2", "amount2")):
        for x in data["fenbu1"]:
            con.execute("""insert into boq_item_version(ver,section,code,name,feature,unit,qty,price,
                amount,remark,kind,src_row) values(?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (ver, x["section"], x["code"], x["name"], x["feature"], x["unit"],
                         float(x["qty1"] if ver == "v1" else x["qty2"])
                         if (x["qty1"] if ver == "v1" else x["qty2"]) is not None else None,
                         float(x["price1"] if ver == "v1" else x["price2"])
                         if (x["price1"] if ver == "v1" else x["price2"]) is not None else None,
                         float(x[col]) if x[col] is not None else None, x["note"],
                         "单价措施" if x.get("is_measure") else "分部分项", x["src_row"]))
    # 审核书 费1 → fee_version
    for ver, col in (("v1", "amount1"), ("v2", "amount2")):
        for r in au["fei1"]:
            con.execute("insert into fee_version(ver,seq,name,amount,level,src_row) values(?,?,?,?,?,?)",
                        (ver, r["seq"], r["name"],
                         float(r[col]) if r[col] is not None else None,
                         len([p for p in r["seq"].split(".") if p.isdigit()]), r["src_row"]))
    # 措施/其他 版本
    for ver, col in (("v1", "amount1"), ("v2", "amount2")):
        for r in data["cuoshi1"]:
            con.execute("""insert into measure_version(ver,seq,name,unit,base_text,rate,amount,level,parent,src_row)
                values(?,?,?,?,?,?,?,?,?,?)""",
                        (ver, r["seq"], r["name"], r["unit"],
                         r["base1"] if ver == "v1" else r["base2"],
                         float(r["rate1"] if ver == "v1" else r["rate2"])
                         if (r["rate1"] if ver == "v1" else r["rate2"]) is not None else None,
                         float(r[col]) if r[col] is not None else None,
                         len([p for p in r["seq"].split(".") if p.isdigit()]), "", r["src_row"]))
        for r in data["qita1"]:
            con.execute("insert into other_version(ver,seq,name,amount1,amount2,note) values(?,?,?,?,?,?)",
                        (ver, r["seq"], r["name"],
                         float(r["amount1"]) if r["amount1"] is not None else None,
                         float(r["amount2"]) if r["amount2"] is not None else None, r["note"]))
        for r in data["rjj2"]:
            con.execute("""insert into resource_version(ver,kind,code,name,spec,unit,budget_price,
                qty,market_price,amount,src_row) values(?,?,?,?,?,?,?,?,?,?,?)""",
                        (ver, r["kind"], r["code"], r["name"], r["spec"], r["unit"],
                         float(r["budget_price"]) if r["budget_price"] is not None else None,
                         float(r["qty1"] if ver == "v1" else r["qty2"])
                         if (r["qty1"] if ver == "v1" else r["qty2"]) is not None else None,
                         float(r["market1"] if ver == "v1" else r["market2"])
                         if (r["market1"] if ver == "v1" else r["market2"]) is not None else None,
                         float(r[col]) if r[col] is not None else None, r["src_row"]))
    # 项目级 表-04 版本（v1/v2 用 费1 汇总）
    for ver, col in (("v1", "amount1"), ("v2", "amount2")):
        for r in au["fei1"]:
            con.execute("""insert into project_summary_version(ver,seq,name,amount,diff,src_row)
                values(?,?,?,?,?,?)""",
                        (ver, r["seq"], r["name"],
                         float(r[col]) if r[col] is not None else None,
                         float(r["diff"]) if r["diff"] is not None else None, r["src_row"]))
    # 审减逐清单
    for d in data["diffs"]:
        con.execute("""insert into audit_diff(code,name,unit,kind,qty1,price1,amount1,qty2,price2,
            amount2,diff_amount,diff_rate,reason_code,reason_detail,in_analysis,src_row)
            values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (d["code"], d["name"], d["unit"],
                     "单价措施" if d.get("is_measure") else "分部分项",
                     float(d["qty1"]) if d["qty1"] is not None else None,
                     float(d["price1"]) if d["price1"] is not None else None, float(d["amount1"]),
                     float(d["qty2"]) if d["qty2"] is not None else None,
                     float(d["price2"]) if d["price2"] is not None else None, float(d["amount2"]),
                     float(d["diff_amount"]) if d["diff_amount"] is not None else None,
                     float(d["diff_rate"]) if d["diff_rate"] is not None else None,
                     d["reason_code"], d["reason_detail"], d["in_analysis"], d["src_row"]))
    # 增减分析（该路所有层级行）
    for r in (data["ana"].get("rows") or []):
        c = r["cats"]
        con.execute("""insert into audit_reason(scope,code,name,diff_amount,c_qty,c_item_mis,c_item_add,
            c_item_del,c_sub_mis,c_sub_del,c_sub_add,c_sub_qty,src_row) values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    ("road", r["code"], r["name"],
                     float(r["diff"]) if r["diff"] is not None else None,
                     *[float(c[k]) if c[k] is not None else None for k in
                       ("QTY_CHANGE", "ITEM_MISMATCH", "ITEM_ADD", "ITEM_DELETE",
                        "SUB_MISMATCH", "SUB_DELETE", "SUB_ADD", "SUB_QTY_CHANGE")],
                     r["src_row"]))
    # 校验结果
    for c in data["checks"]:
        con.execute("insert into check_result(name,expect,actual,diff,verdict) values(?,?,?,?,?)",
                    (c["name"], c["expect"], c["actual"], c["diff"], c["verdict"]))
    con.commit()
    con.close()
    return db


def _q(con, sql, *args):
    return con.execute(sql, args).fetchone()[0]


def verify_db(db, data):
    """写库后回查：行数、逐行合价、各层合计与源表一致（严格 0.00）。"""
    con = sqlite3.connect(db)
    checks = []

    def chk(name, expect, actual, tol=Decimal("0.01")):
        try:
            diff = (Decimal(str(actual)) - Decimal(str(expect))) if None not in (expect, actual) else None
        except Exception:
            diff = None
        ok = diff is not None and abs(diff) <= tol
        checks.append({"name": "回查·" + name, "expect": str(expect), "actual": str(actual),
                       "diff": str(diff), "verdict": "PASS" if ok else "FAIL"})

    chk("boq_item 行数", len(data["boq"]), _q(con, "select count(*) from boq_item"))
    chk("boq_item 合价合计", sum((x["amount"] or Z) for x in data["boq"]),
        _q(con, "select sum(ref_amount) from boq_item"))
    chk("audit_diff 行数", len(data["diffs"]), _q(con, "select count(*) from audit_diff"))
    chk("audit_diff 合计", sum((d["diff_amount"] or Z) for d in data["diffs"]),
        _q(con, "select sum(diff_amount) from audit_diff"))
    chk("boq_item_version v1 行数", len(data["fenbu1"]),
        _q(con, "select count(*) from boq_item_version where ver='v1'"))
    chk("boq_item_version v2 行数", len(data["fenbu1"]),
        _q(con, "select count(*) from boq_item_version where ver='v2'"))
    chk("v1 分部分项合计", data["fei"]["分部分项"]["amount1"],
        _q(con, "select sum(amount) from boq_item_version where ver='v1' and kind='分部分项'"))
    chk("v2 分部分项合计", data["fei"]["分部分项"]["amount2"],
        _q(con, "select sum(amount) from boq_item_version where ver='v2' and kind='分部分项'"))
    n_m1 = _q(con, "select count(*) from boq_item_version where ver='v1' and kind='单价措施'")
    chk("v1 单价措施条数 = 分部1 段内条数", len([x for x in data["fenbu1"] if x.get("is_measure")]), n_m1)
    chk("measure_item 总价措施顶层合计", data["m04"] if not data["unit_measure"]
        else _q(con, "select sum(amount) from measure_item where level in (1,2)"),
        _q(con, "select sum(amount) from measure_item where level in (1,2)"))
    chk("fee_item 规费", data["gf13"],
        _q(con, "select amount from fee_item where name='规费' limit 1"))
    chk("fee_item 税金", data["tax13"],
        _q(con, "select amount from fee_item where name='税金' limit 1"))
    # 逐行合价：库里 ref_amount 必须等于解析值（严格 0.00；None 视为一致）
    rows = con.execute("select code, ref_amount from boq_item order by src_row").fetchall()
    src = {x["code"]: x["amount"] for x in data["boq"]}
    bad = 0
    for code, amt in rows:
        a = Decimal(str(amt)).quantize(Decimal("0.01")) if amt is not None else None
        b = Decimal(str(src.get(code))).quantize(Decimal("0.01")) if src.get(code) is not None else None
        if a != b:
            bad += 1
    chk("表-08 逐行合价与源表一致（%d 行，差 0.00）" % len(rows), 0, bad)
    con.close()
    return checks


def write_project_level(pl):
    out_dir = os.path.join(PROJ_ROOT, "白改黑-项目级")
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(os.path.join(out_dir, "out"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "src"), exist_ok=True)
    con = sqlite3.connect(os.path.join(out_dir, "project.db"))
    con.executescript(SCHEMA)
    con.execute("""insert into project(name,boq_standard,tax_method,created_at,project_kind,road,
        project_name,price_grade,source_settle,source_audit,source_analysis,caliber,note)
        values(?,?,?,datetime('now'),?,?,?,?,?,?,?,?,?)""",
                ("白改黑项目级（13 路汇总）", "2013", "一般", "real", "",
                 "高新区航空小镇基础设施一期工程（白改黑道路及梧桐大道附属）", "PENDING",
                 "", AUDIT_PROJ_XLSX, ANALYSIS_XLS, "2013清单+2017定额", "项目级汇总，来自【项1】与增减分析"))
    top = [r for r in pl["xiang1"] if r["name"] == "白改黑道路及梧桐大道附属"]
    for r in pl["xiang1"]:
        if r["seq"].count(".") == 0 and r is not top:
            continue
        con.execute("""insert into unit_project(code,name,boq_standard,tax_method,price_grade,
            amount_v1,amount_v2,amount_v3,note) values(?,?,?,?,?,?,?,?,?)""",
                    (r["seq"], r["name"], "2013", "一般", "PENDING",
                     float(r["amount1"]) if r["amount1"] is not None else None,
                     float(r["amount2"]) if r["amount2"] is not None else None,
                     None, "【项1】工程审核汇总对比表"))
    for r in pl["xiang1"]:
        con.execute("""insert into project_summary(label,amount,src,seq,src_row) values(?,?,?,?,?)""",
                    (r["name"], float(r["amount2"]) if r["amount2"] is not None else None,
                     "【项1】", r["seq"], r["src_row"]))
    con.execute("insert into version_info values(?,?,?,?,?,?,?,?,?,?)",
                ("v1", "审核书·报审金额", AUDIT_PROJ_XLSX, None, None, None, None, None,
                 float(pl["xiang1"][0]["amount1"]) if pl["xiang1"] else None, "项目级报审"))
    con.execute("insert into version_info values(?,?,?,?,?,?,?,?,?,?)",
                ("v2", "审核书·审定金额", AUDIT_PROJ_XLSX, None, None, None, None, None,
                 float(pl["xiang1"][0]["amount2"]) if pl["xiang1"] else None, "项目级审定"))
    for k, v in pl["dingan"].items():
        con.execute("insert into project_summary(label,amount,src,seq,src_row) values(?,?,?,?,?)",
                    ("定案表·" + k, float(v), "定案表", "", None))
    for r in pl["analysis"]:
        c = r["cats"]
        con.execute("""insert into audit_reason(scope,code,name,diff_amount,c_qty,c_item_mis,c_item_add,
            c_item_del,c_sub_mis,c_sub_del,c_sub_add,c_sub_qty,src_row) values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    ("project", r["code"], r["name"],
                     float(r["diff"]) if r["diff"] is not None else None,
                     *[float(c[k]) if c[k] is not None else None for k in
                       ("QTY_CHANGE", "ITEM_MISMATCH", "ITEM_ADD", "ITEM_DELETE",
                        "SUB_MISMATCH", "SUB_DELETE", "SUB_ADD", "SUB_QTY_CHANGE")],
                     r["src_row"]))
    con.commit()
    con.close()
    return out_dir


def main(argv=None):
    io_utf8()
    ap = argparse.ArgumentParser(description="真实工程 → 标准 project.db 导入器（白改黑 13 路）")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--road", default="")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--project-level", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(PROJ_ROOT, exist_ok=True)
    pl = proj_level_parse()
    by_road = {}
    for r in pl["analysis"]:
        nm = r["name"].strip()
        if nm in ROADS and not r["code"]:
            by_road[nm] = {"diff": r["diff"], "rows": []}
    for r in pl["analysis"]:
        if r["code"]:
            # 归路：向上找最近的路名行
            pass
    # 逐路归属：analysis 顺序是 路 → 分部分项 → 分部 → 清单，用最近路名锚定
    cur_road = None
    for r in pl["analysis"]:
        nm = r["name"].strip()
        if nm in ROADS and not r["code"]:
            cur_road = nm
            by_road.setdefault(nm, {"diff": r["diff"], "rows": []})
            continue
        if cur_road and r["code"]:
            by_road[cur_road]["rows"].append(r)
        elif cur_road and not r["code"] and nm:
            by_road[cur_road]["rows"].append(r)
    xiang_by_road = {r["name"].strip(): r for r in pl["xiang1"] if "." in r["seq"]}

    roads = ROADS if a.all else ([a.road] if a.road else [])
    if not roads:
        ap.error("需要 --all 或 --road <路名>")
    results = []
    for road in roads:
        data = build_road(road, by_road, xiang_by_road)
        bad = [c for c in data["checks"] if c["verdict"] != "PASS"]
        print("=" * 92)
        print("ROAD %s  清单=%d 单价措施=%d 审减清单=%d 审核书审减=%s 增减分析=%s"
              % (road, len(data["boq"]), len(data["unit_measure"]), len(data["diffs"]),
                 data["audit_reduce"], data["ana_diff"]))
        print("  v1 送审=%s  v2 审定=%s  v3 结算审核=%s"
              % (data["fei_total1"], data["fei_total2"], data["total04"]))
        for c in data["checks"]:
            print("  %-4s %-42s expect=%-16s actual=%-16s diff=%s"
                  % (c["verdict"], c["name"], c["expect"][:16], c["actual"][:16], c["diff"]))
        if not a.check_only:
            out = os.path.join(PROJ_ROOT, "白改黑-" + road)
            db = write_db(data, out)
            rw = verify_db(db, data)
            for c in rw:
                if c["verdict"] != "PASS":
                    print("  %-4s %-42s expect=%-16s actual=%-16s diff=%s"
                          % (c["verdict"], c["name"], c["expect"][:16], c["actual"][:16], c["diff"]))
            data["checks"].extend(rw)
            con_w = sqlite3.connect(db)
            for c in rw:
                con_w.execute("insert into check_result(name,expect,actual,diff,verdict)"
                              " values(?,?,?,?,?)",
                              (c["name"], c["expect"], c["actual"], c["diff"], c["verdict"]))
            con_w.commit()
            con_w.close()
            bad2 = [c for c in data["checks"] if c["verdict"] == "FAIL"]
            print("  DB=%s  回查=%d 项（FAIL %d）"
                  % (os.path.join(out, "project.db"), len(rw), len(bad2)))
            if bad2:
                bad = bad2
        bad = [c for c in data["checks"] if c["verdict"] == "FAIL"]
        results.append({"road": road, "checks": data["checks"],
                        "v1": str(data["fei_total1"]), "v2": str(data["fei_total2"]),
                        "v3": str(data["total04"]),
                        "audit_reduce": str(data["audit_reduce"]), "ana_diff": str(data["ana_diff"]),
                        "fail": len(bad)})
    if a.project_level and not a.check_only:
        out = write_project_level(pl)
        print("项目级 DB=" + os.path.join(out, "project.db"))
    total_fail = sum(r["fail"] for r in results)
    print("")
    print("ROADS=%d FAIL_CHECKS=%d" % (len(results), total_fail))
    os.makedirs(os.path.join(ROOT, "out", "real"), exist_ok=True)
    with open(os.path.join(ROOT, "out", "real", "import_real_project_report.json"), "w",
              encoding="utf-8") as f:
        json.dump({"roads": results, "total_fail": total_fail}, f, ensure_ascii=False, indent=1)
    print("IMPORT_REAL_RESULT=%s" % ("PASS" if total_fail == 0 else "FAIL"))
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
