# -*- coding: utf-8 -*-
"""P4 五张核心报表：模板生成 → 填数 → 导出 ODS/PDF。

报表（对应广联达江西 2017 前台清单报表方案）：
  表-01 总说明
  表-05 主要材料及价差
  表-08 分部分项工程和单价措施项目清单与计价表
  表-09 综合单价分析表
  表-11 总价措施项目清单与计价表

数据源：复用 tools\\engine\\calc_boq_poc.py 的计算（10 条清单 / 三源换算 / 2017 一般口径），
材料信息价用样例输入（PRICE_INFO），**不是真实信息价**。

产物：
  tools\\reports\\template\\表-01.ods … 表-11.ods      （模板，可人工改版式）
  out\\reports\\表-01_总说明.ods / .pdf …             （样例输出）

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\gen_reports.py
"""

import datetime
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

# 注意：tools\engine 下也有一个 lo_uno.py（数据侧版本，无 LoSession），
# 这里必须显式加载 tools\libreoffice\lo_uno.py（引擎的 UNO 会话封装）。
_spec = importlib.util.spec_from_file_location(
    "lo_uno_engine", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import calc_boq_poc as engine  # noqa: E402
import caliber_profile as CP
import proj_summary as _PS   # noqa: E402（表-05 抬头/表尾的单一事实源）

TEMPLATE_DIR = os.path.join(HERE, "template")
OUT_DIR = os.path.join(WS, "out", "reports")
Q = Decimal("0.01")
D = engine.D
money = engine.money

# 信息价（★ 样例输入，非真实信息价；用于演示「主要材料及价差」）
PRICE_INFO = {"砖": "400", "砂浆M5": "235", "水泥砂浆1:3": "250", "混凝土C15": "420",
              "混凝土C25": "455", "混凝土C30": "470", "模板": "48", "SBS卷材": "30",
              "胶粘剂": "13", "钢筋": "4350", "水": "5.0"}
MATERIAL_UNIT = {"砖": "千块", "砂浆M5": "m3", "水泥砂浆1:3": "m3", "混凝土C15": "m3",
                 "混凝土C25": "m3", "混凝土C30": "m3", "模板": "m2", "SBS卷材": "m2",
                 "胶粘剂": "kg", "钢筋": "t", "水": "m3"}
REGIME = "2013"          # 2017 一般口径（广联达 2017 报表体系对应 2013 清单口径）


# ---------------------------------------------------------------- 数据
def collect():
    """算一遍 2017 一般口径，产出五张表所需数据。"""
    items, A, A1, A1_adj, A2 = [], D(0), D(0), D(0), D(0)
    materials = {}
    analyses = []
    seq = 0
    for b in engine.BOQ:
        hits, _misses = engine.resolve_features(b)
        conv_ids = [h["换算"] for h in hits]
        sub_amounts, sub_rows = D(0), []
        for quota_code, content in b["comps"]:
            ids = [c for c in conv_ids if engine.CONVERSIONS[c]["quota"] == quota_code]
            cons, traces, checks, direct = engine.apply_conversions(
                quota_code, ids, REGIME)
            up = engine.unit_price(cons, REGIME)
            sub_qty = money(D(b["qty"]) * D(content))
            sub_amount = money(up["金额"] * sub_qty)
            sub_amounts += sub_amount
            sub_rows.append({"quota": quota_code, "name": engine.QUOTA[quota_code][0],
                             "unit": engine.QUOTA[quota_code][1],
                             "qty": sub_qty, "up": up, "amount": sub_amount,
                             "checks": checks})
            for c in cons:
                m = c["name"]
                if c["kind"] == "材料":
                    qty_total = c["qty"] * sub_qty / D(1)   # 子目工程量已是定额单位数
                    rec = materials.setdefault(m, {"qty": D(0), "price": money(c["price"])})
                    rec["qty"] += qty_total
        amount = money(sum((s["amount"] for s in sub_rows), D(0)))
        up_total = money(amount / D(b["qty"]))
        amount = money(up_total * D(b["qty"]))      # 与 calc_boq_poc.build 同口径
        seq += 1
        items.append({"seq": seq, "code": b["code"], "name": b["name"],
                      "unit": b["unit"], "qty": b["qty"], "unit_price": up_total,
                      "amount": amount, "subs": sub_rows})
        analyses.append({"seq": seq, "code": b["code"], "name": b["name"],
                         "subs": sub_rows, "unit_price": up_total, "amount": amount})
        A += amount
    A = money(A)

    # 表-05 主要材料及价差（信息价为样例输入）
    mat_rows = []
    for name, rec in materials.items():
        info = D(PRICE_INFO.get(name, "0"))
        diff_unit = money(info - rec["price"])
        mat_rows.append({"name": name, "unit": MATERIAL_UNIT.get(name, ""),
                         "qty": rec["qty"], "price": rec["price"],
                         "info": info, "diff": diff_unit,
                         "diff_amount": money(diff_unit * rec["qty"])})
    mat_rows.sort(key=lambda r: -r["diff_amount"])

    # 表-11 总价措施（2013 口径三项，基数 = 定额人工费 + 单价措施人工）
    # B1／B／O 一律取 project_summary（proj_summary 是唯一实现）；取不到 → None（缺源），
    # 基数、措施合计、总造价随之不出数——不写 0，也不回落演示常量。
    r = engine.R["2013"]
    B1 = _PS.item("B1")
    B = _PS.item("B")
    O = _PS.item("O")
    # 重新统计 A1（人工费合计）与 A2
    a1 = D(0)
    a2 = D(0)
    for it in items:
        for s in it["subs"]:
            a1 += D(s["up"]["人工费"]) * s["qty"]
            a2 += D(s["up"]["机械费"]) * s["qty"]
    base = None if B1 is None else money(a1 + B1)
    measures = [
        {"name": "安全文明环保费", "rate": D(r["安全文明环保"]), "base": base},
        {"name": "临时设施费", "rate": D(r["临时设施"]), "base": base},
        {"name": "其他总价措施费", "rate": D(r["其他总价措施"]), "base": base},
    ]
    for m in measures:
        m["amount"] = None if base is None else money(m["base"] * m["rate"] / 100)
    measures_total = (None if base is None
                      else money(sum((m["amount"] for m in measures), D(0))))
    total = (None if None in (B, O, measures_total)
             else money(A + B + measures_total + O))
    return {"items": items, "materials": mat_rows, "measures": measures,
            "A": A, "A1": money(a1), "A2": money(a2), "B1": B1,
            "B": B, "O": O,
            "measures_total": measures_total, "total_partial": total,
            "缺源": [k for k, v in (("B", B), ("B1", B1), ("O", O)) if v is None],
            "analyses": analyses}


# ---------------------------------------------------------------- 模板
def _page(doc, sheet):
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sheet.PageStyle)
        ps.Width, ps.Height = 21000, 29700
        ps.IsLandscape = False
        ps.LeftMargin = ps.RightMargin = 1100
        ps.TopMargin = ps.BottomMargin = 1300
        ps.ScaleToPagesX = 1
        ps.ScaleToPagesY = 0
    except Exception:
        pass


def _style(cell, bold=False, size=10, bg=None, align=None, borders=False, wrap=False):
    try:
        if bold:
            cell.CharWeight = 150.0
            cell.CharWeightAsian = 150.0
        cell.CharHeight = float(size)
        cell.CharHeightAsian = float(size)
        if bg is not None:
            cell.CellBackColor = bg
        if align is not None:
            cell.HoriJustify = align
        if wrap:
            cell.IsTextWrapped = True
        if borders:
            b = lo_uno.uno.createUnoStruct("com.sun.star.table.BorderLine2")
            b.Color, b.LineStyle, b.LineWidth, b.OuterLineWidth = 0x808080, 0, 18, 18
            cell.TopBorder, cell.BottomBorder = b, b
            cell.LeftBorder, cell.RightBorder = b, b
    except Exception:
        pass


def _widths(sheet, widths):
    cols = sheet.getColumns()
    for i, w in enumerate(widths):
        cols.getByIndex(i).Width = w


def _title(sheet, addr, text):
    rng = sheet.getCellRangeByName(addr)
    try:
        rng.merge(True)
    except Exception:
        pass
    col = ord(addr[0]) - ord("A")
    row = int("".join(ch for ch in addr.split(":")[0] if ch.isdigit())) - 1
    cell = sheet.getCellByPosition(col, row)
    cell.String = text
    _style(cell, bold=True, size=13, align=2)


def _header_row(sheet, row0, headers, widths=None):
    for c, h in enumerate(headers):
        cell = sheet.getCellByPosition(c, row0)
        cell.String = h
        _style(cell, bold=True, bg=0xE8EEF7, align=1, borders=True, wrap=True)


def _new_doc(sess, name):
    doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                            (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = name
    return doc, sh


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def build_template_05(sess):
    """表-05 模板（2013 单口径链）：标题 + 抬头三级（①价源／②匹配率／③入库期）
    + 列头 + 3 行空网格 + 表尾三句。

    抬头/表尾文本一律取 caliber_profile（单一事实源），本函数只负责版式；
    列头行因此从第 3 行下移到第 5 行（0 基索引 4），fill_05 的起始行同步为 5。
    """
    heads = CP.headers_of("2013", "表-05")
    lines = CP.header_lines_of("2013", "表-05")
    foots = CP.foot_lines_of("2013", "表-05")
    doc, sh = _new_doc(sess, "主要材料及价差")
    ncols = len(heads)
    widths = CP.widths_of("表-05", ncols)
    for i, w in enumerate(widths):
        sh.getColumns().getByIndex(i).Width = w
    _title(sh, "A1:%s1" % chr(ord("A") + ncols - 1),
           CP.title_of("2013", "表-05"))
    r = 2                      # 标题下留一行空白，再排抬头区
    for ln in lines:            # 抬头区在列头之上
        rng = sh.getCellRangeByName("A%d:%s%d"
                                    % (r + 1, chr(ord("A") + ncols - 1), r + 1))
        try:
            rng.merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, r)
        c.String = ln
        _style(c, size=8.5, align=0, wrap=True, bg=0xF6F8FC, borders=True)
        try:
            sh.getRows().getByIndex(r).OptimalHeight = True
        except Exception:
            try:
                sh.getRows().getByIndex(r).Height = 1200
            except Exception:
                pass
        r += 1
    try:
        sh.getRows().getByIndex(r).OptimalHeight = True
    except Exception:
        sh.getRows().getByIndex(r).Height = 1100
    _header_row(sh, r, heads, widths)
    r += 1
    for _ in range(3):          # 空网格（不装数）
        for i in range(ncols):
            _style(sh.getCellByPosition(i, r), size=9, borders=True)
        r += 1
    r += 1
    for ln in foots:            # 表尾三句，顺序固定
        rng = sh.getCellRangeByName("A%d:%s%d"
                                    % (r + 1, chr(ord("A") + ncols - 1), r + 1))
        try:
            rng.merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, r)
        c.String = ln
        _style(c, size=8.5, align=0, wrap=True)
        r += 1
    _page(doc, sh)
    return _save(doc, "表-05_主要材料及价差模板.ods")


def build_templates(sess, only=None):
    """生成 5 个 ODS 模板（含表头与占位符），存 tools\\reports\\template\\。

    only="表-05" 时只重写表-05 一个模板（不碰其他模板、不产出任何报表件）。
    """
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    if only:
        if only != "表-05":
            raise SystemExit("build_templates 目前只支持 only='表-05'（收到 %r）" % only)
        return {"表-05": build_template_05(sess)}
    paths = {}

    # 表-01 总说明
    doc, sh = _new_doc(sess, "总说明")
    _widths(sh, [2600, 9000, 4000])
    _title(sh, "A1:C1", "总  说  明")
    rows = [
        ("工程名称", "{{工程名称}}"),
        ("编制日期", "{{编制日期}}"),
        ("计价口径", "{{计价口径}}"),
        ("计税方法", "{{计税方法}}"),
        ("编制依据", "{{编制依据}}"),
        ("工程总造价", "{{总造价}}"),
        ("说明", "{{说明}}"),
    ]
    for i, (k, v) in enumerate(rows):
        a = sh.getCellByPosition(0, 2 + i)
        b = sh.getCellByPosition(1, 2 + i)
        a.String, b.String = k, v
        _style(a, bold=True, align=1)
        _style(b, wrap=True, borders=True)
        try:
            sh.getRows().getByIndex(2 + i).Height = 1200 if k in ("编制依据", "说明") else 700
        except Exception:
            pass
    _page(doc, sh)
    paths["表-01"] = _save(doc, "表-01_总说明模板.ods")

    # 表-05 主要材料及价差（标题+抬头三级+列头+空网格+表尾三句，见 build_template_05）
    paths["表-05"] = build_template_05(sess)

    # 表-08 分部分项与单价措施
    doc, sh = _new_doc(sess, "分部分项与单价措施")
    _widths(sh, [800, 3000, 5800, 1100, 2000, 2700, 2700])
    _title(sh, "A1:G1", "分部分项工程和单价措施项目清单与计价表")
    sh.getRows().getByIndex(2).Height = 1000
    _header_row(sh, 2, ["序号", "项目编码", "项目名称", "计量单位",
                        "工程量", "综合单价（元）", "合价（元）"])
    _page(doc, sh)
    paths["表-08"] = _save(doc, "表-08_分部分项与单价措施模板.ods")

    # 表-09 综合单价分析
    doc, sh = _new_doc(sess, "综合单价分析")
    _widths(sh, [700, 2400, 3900, 1600, 3600, 1600, 1800,
                 1500, 1500, 1500, 1500, 1300, 1500, 1700])
    _title(sh, "A1:N1", "综合单价分析表")
    sh.getRows().getByIndex(2).Height = 1100
    _header_row(sh, 2, ["序号", "清单编码", "清单名称", "定额编号", "定额名称",
                        "定额单位", "子目工程量", "人工费", "材料费", "机械费",
                        "管理费", "附加税", "利润", "子目合计"])
    _page(doc, sh)
    paths["表-09"] = _save(doc, "表-09_综合单价分析模板.ods")

    # 表-11 总价措施
    doc, sh = _new_doc(sess, "总价措施")
    _widths(sh, [800, 4800, 4000, 1800, 2800])
    _title(sh, "A1:E1", "总价措施项目清单与计价表")
    sh.getRows().getByIndex(2).Height = 1000
    _header_row(sh, 2, ["序号", "项目名称", "计算基数（元）", "费率%", "金额（元）"])
    _page(doc, sh)
    paths["表-11"] = _save(doc, "表-11_总价措施模板.ods")
    return paths


def _save(doc, fname):
    path = os.path.join(TEMPLATE_DIR, fname)
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    doc.storeToURL(lo_uno.file_url(path),
                   (lo_uno.prop("FilterName", "calc8"),
                    lo_uno.prop("Overwrite", True)))
    doc.close(True)
    return path


# ---------------------------------------------------------------- 填数
def _open(sess, path):
    return sess.desktop.loadComponentFromURL(
        lo_uno.file_url(path), "_blank", 0, (lo_uno.prop("Hidden", True),))


def _fill_placeholders(doc, mapping):
    for sheet in doc.getSheets():
        for r in range(0, 30):
            for c in range(0, 6):
                cell = sheet.getCellByPosition(c, r)
                try:
                    s = cell.getString()
                except Exception:
                    continue
                if s and "{{" in s:
                    key = s.strip().strip("{}")
                    if key in mapping:
                        cell.setString(str(mapping[key]))


def fill_01(sess, tpl, mapping):
    doc = _open(sess, tpl)
    _fill_placeholders(doc, mapping)
    return _export(doc, "表-01_总说明")


def _find_header_row(sh, heads, limit=20):
    """按列头文本定位列头行（抬头行数变了也不会错位）。找不到返回 None。"""
    n = len(heads)
    for r in range(limit):
        try:
            if all(sh.getCellByPosition(i, r).String == heads[i] for i in range(n)):
                return r
        except Exception:
            return None
    return None


def fill_05(sess, tpl, data):
    """填数：列头行按文本定位（抬头 5 行 → 列头在第 7 行），数据自下一行起；表尾三句跟数据后。"""
    doc = _open(sess, tpl)
    sh = doc.getSheets().getByIndex(0)
    heads = CP.headers_of("2013", "表-05")
    hr = _find_header_row(sh, heads)
    if hr is None:
        raise SystemExit("表-05 模板里找不到列头行（应含 %s）" % heads[:3])
    # 模板在数据区下方预置了「空网格 + 表尾三句」（含 A:H 合并单元格）。数据行一多就会落进
    # 这些合并区，只有首列可写、其余被覆盖 —— 表现为「有行号、没数据」。所以填数前把
    # 列头以下的行整段删掉，再按实际条数重写数据与表尾。
    try:
        total = sh.getRows().getCount()
        if total > hr + 1:
            sh.getRows().removeByIndex(hr + 1, total - (hr + 1))
    except Exception as exc:
        raise SystemExit("表-05 清空数据区失败：%s" % exc)
    row = hr + 1
    for i, m in enumerate(data["materials"]):
        vals = [i + 1, m["name"], m["unit"], float(m["qty"]), float(m["price"]),
                float(m["info"]), float(m["diff"]), float(m["diff_amount"])]
        for c, v in enumerate(vals):
            cell = sh.getCellByPosition(c, row)
            if isinstance(v, str):
                cell.String = v
            else:
                cell.setValue(v)
                # 数量允许 3 位小数（0.00###）：2 位会把 10.554 截成 10.55，工程量对不上
                cell.NumberFormat = _fmt(doc, "0" if c == 0 else
                                         ("0.00###" if c in (3, 6) else "#,##0.00"))
            _style(cell, size=9, borders=True,
                   align=(1 if c in (0, 2) else (3 if c >= 3 else None)))
        row += 1
    # 表尾三句：跟在最后一个数据行之后（顺序固定，取口径包）
    row += 1
    for ln in CP.foot_lines_of("2013", "表-05"):
        rng = sh.getCellRangeByName("A%d:H%d" % (row + 1, row + 1))
        try:
            rng.merge(True)
        except Exception:
            pass
        c = sh.getCellByPosition(0, row)
        c.String = ln
        _style(c, size=8.5, align=0, wrap=True)
        row += 1
    return _export(doc, "表-05_主要材料及价差")


def fill_08(sess, tpl, data):
    doc = _open(sess, tpl)
    sh = doc.getSheets().getByIndex(0)
    row = 3
    for it in data["items"]:
        vals = [it["seq"], it["code"], it["name"], it["unit"],
                float(it["qty"]), float(it["unit_price"]), float(it["amount"])]
        for c, v in enumerate(vals):
            cell = sh.getCellByPosition(c, row)
            if isinstance(v, str):
                cell.String = v
            else:
                cell.setValue(v)
                cell.NumberFormat = _fmt(doc, "0" if c == 0 else ("0.00###" if c == 4 else "#,##0.00"))
            _style(cell, size=9, borders=True,
                   align=(1 if c in (0, 3) else (3 if c >= 4 else None)))
        row += 1
    # 单价措施行
    _b = data.get("B")
    vals = ["", "011701001001", "单价措施项目（脚手架等）", "项", 1.0,
            ("缺源·不出数" if _b is None else float(_b)),
            ("缺源·不出数" if _b is None else float(_b))]
    for c, v in enumerate(vals):
        cell = sh.getCellByPosition(c, row)
        if isinstance(v, str):
            cell.String = v
        else:
            cell.setValue(v)
            cell.NumberFormat = _fmt(doc, "#,##0.00" if c >= 5 else "0.00###")
        _style(cell, size=9, borders=True, align=(1 if c in (0, 3) else (3 if c >= 4 else None)))
    row += 1
    a = sh.getCellByPosition(0, row)
    b = sh.getCellByPosition(1, row)
    g = sh.getCellByPosition(6, row)
    try:
        sh.getCellRangeByName("A%d:B%d" % (row + 1, row + 1)).merge(True)
    except Exception:
        pass
    a.String = "合计"
    if data.get("B") is None:
        g.String = "缺源·不出数"        # 单价措施无汇总行 → 合计不成立，不写 A+0
    else:
        g.setValue(float(data["A"] + data["B"]))
    g.NumberFormat = _fmt(doc, "#,##0.00")
    for cell in (a, g):
        _style(cell, bold=True, bg=0xF5F5F5, borders=True, align=3)
    return _export(doc, "表-08_分部分项与单价措施")


def fill_09(sess, tpl, data):
    doc = _open(sess, tpl)
    sh = doc.getSheets().getByIndex(0)
    row, seq = 3, 0
    for it in data["analyses"]:
        for s in it["subs"]:
            seq += 1
            up = s["up"]
            vals = [seq, it["code"], it["name"], s["quota"], s["name"], s["unit"],
                    float(s["qty"]), float(up["人工费"]), float(up["材料费"]),
                    float(up["机械费"]), float(up["管理费"]), float(up["附加税"]),
                    float(up["利润"]), float(up["金额"])]
            for c, v in enumerate(vals):
                cell = sh.getCellByPosition(c, row)
                if isinstance(v, str):
                    cell.String = v
                else:
                    cell.setValue(v)
                    cell.NumberFormat = _fmt(doc, "0" if c == 0 else ("0.00###" if c == 6 else "#,##0.00"))
                _style(cell, size=9, borders=True, wrap=(c in (2, 4)),
                       align=(1 if c in (0, 3, 5) else (3 if c >= 6 else None)))
            row += 1
    return _export(doc, "表-09_综合单价分析")


def fill_11(sess, tpl, data):
    doc = _open(sess, tpl)
    sh = doc.getSheets().getByIndex(0)
    row = 3
    for i, m in enumerate(data["measures"]):
        _blank = "缺源·不出数"
        vals = [i + 1, m["name"],
                (float(m["base"]) if m["base"] is not None else _blank),
                float(m["rate"]),
                (float(m["amount"]) if m["amount"] is not None else _blank)]
        for c, v in enumerate(vals):
            cell = sh.getCellByPosition(c, row)
            if isinstance(v, str):
                cell.String = v
            else:
                cell.setValue(v)
                cell.NumberFormat = _fmt(doc, "0" if c == 0 else ("0.00" if c == 3 else "#,##0.00"))
            _style(cell, size=9, borders=True,
                   align=(1 if c == 0 else (3 if c >= 2 else None)))
        row += 1
    a = sh.getCellByPosition(0, row)
    b = sh.getCellByPosition(1, row)
    e = sh.getCellByPosition(4, row)
    a.String, b.String = "合计", "总价措施费合计"
    if data.get("measures_total") is None:
        e.String = "缺源·不出数"        # 基数缺（无单价措施人工汇总行）→ 不出数
    else:
        e.setValue(float(data["measures_total"]))
    e.NumberFormat = _fmt(doc, "#,##0.00")
    for cell in (a, b, e):
        _style(cell, bold=True, bg=0xF5F5F5, borders=True)
    return _export(doc, "表-11_总价措施")


def _fmt(doc, code):
    nfs = doc.getNumberFormats()
    loc = lo_uno.uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "zh", "CN"
    key = nfs.queryKey(code, loc, False)
    if key == -1:
        key = nfs.addNew(code, loc)
    return key


def _export(doc, base):
    os.makedirs(OUT_DIR, exist_ok=True)
    ods = os.path.join(OUT_DIR, base + ".ods")
    pdf = os.path.join(OUT_DIR, base + ".pdf")
    doc.storeToURL(lo_uno.file_url(ods),
                   (lo_uno.prop("FilterName", "calc8"),
                    lo_uno.prop("Overwrite", True)))
    doc.storeToURL(lo_uno.file_url(pdf),
                   (lo_uno.prop("FilterName", "calc_pdf_Export"),
                    lo_uno.prop("Overwrite", True)))
    doc.close(True)
    return ods, pdf


def main():
    # 只重写模板、不产出任何报表件（改模板版式时用；报表产物另行生成）
    #   python tools\reports\gen_reports.py --templates-only 表-05
    args = sys.argv[1:]
    if "--templates-only" in args:
        i = args.index("--templates-only")
        only = args[i + 1] if (i + 1 < len(args) and not args[i + 1].startswith("-")) else None
        prof = tempfile.mkdtemp(prefix="lo_tpl_legacy_%d_" % os.getpid(),
                                dir=_ensure_dir(lo_uno.TEMP_DIR))
        try:
            with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                                   "soffice_tpl_legacy.log"),
                                  profile=prof, kill_existing=False) as sess:
                tpl = build_templates(sess, only)
        finally:
            try:
                import audit_report_fodt as ARF
                ARF._reap_profile(prof)
            except Exception:
                shutil.rmtree(prof, ignore_errors=True)
        print("模板（只写模板，不动报表产物）：")
        for k, v in tpl.items():
            print("  %-6s %8d B  %s" % (k, os.path.getsize(v), v))
        print("TEMPLATES_ONLY=PASS n=%d" % len(tpl))
        return 0
    if "--fill-05" in args:
        # 只把表-05 填数出到指定临时目录（列宽/串列自查用；不写 out\reports）
        i = args.index("--fill-05")
        out_dir = args[i + 1] if (i + 1 < len(args) and not args[i + 1].startswith("-")) \
            else os.path.join(WS, "_tmp", "fill05")
        os.makedirs(out_dir, exist_ok=True)
        global OUT_DIR
        OUT_DIR = out_dir
        tpl05 = os.path.join(TEMPLATE_DIR, "表-05_主要材料及价差模板.ods")
        if not os.path.exists(tpl05):
            raise SystemExit("缺模板：%s（先跑 --templates-only 表-05）" % tpl05)
        data = collect()
        prof = tempfile.mkdtemp(prefix="lo_fill05_%d_" % os.getpid(),
                                dir=_ensure_dir(lo_uno.TEMP_DIR))
        try:
            with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                                   "soffice_fill05.log"),
                                  profile=prof, kill_existing=False) as sess:
                ods, pdf = fill_05(sess, tpl05, data)
        finally:
            try:
                import audit_report_fodt as ARF
                ARF._reap_profile(prof)
            except Exception:
                shutil.rmtree(prof, ignore_errors=True)
        print("FILL05=PASS ods=%s pdf=%s" % (ods, pdf))
        with open(os.path.join(out_dir, "fill05_data.json"), "w", encoding="utf-8") as f:
            json.dump({"materials": [{"name": m["name"], "unit": m["unit"],
                                      "qty": str(m["qty"]), "price": str(m["price"]),
                                      "info": str(m["info"]), "diff": str(m["diff"]),
                                      "diff_amount": str(m["diff_amount"])}
                                     for m in data["materials"]]},
                      f, ensure_ascii=False, indent=1)
        return 0
    data = collect()
    print("数据：清单 %d 条，材料 %d 种，总价措施 %d 项；A=%s B=%s 总价措施=%s"
          % (len(data["items"]), len(data["materials"]), len(data["measures"]),
             data["A"], data["B"], data["measures_total"]))
    mapping = {
        "工程名称": "某单层门房工程（P2 验收合成样例，非真实工程）",
        "编制日期": datetime.date.today().isoformat(),
        "计价口径": "工程量清单计价（2013 清单 / 江西 2017 定额）/ 2017 费用定额",
        "计税方法": "一般计税（增值税 9%）",
        "编制依据": "GB 50500-2013；江西省 2017 费用定额；江西省 2017 消耗量定额；"
                "本机实测取费程序（out\\取费程序_江西2017.csv，912 行/55 程序）",
        "总造价": "见汇总表（本表只列口径与依据）",
        "说明": "金额 2 位小数四舍五入；合价=工程量×综合单价；材料信息价为样例输入，非真实信息价；"
              "换算为三源六实例（系数/材料族替换/厚度·运距），均已人工确认。",
    }
    out = {}
    with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR, "soffice_reports.log")) as sess:
        tpl = build_templates(sess)
        print("模板：")
        for k, v in tpl.items():
            print("  %-6s %8d B  %s" % (k, os.path.getsize(v), v))
        out["表-01"] = fill_01(sess, tpl["表-01"], mapping)
        out["表-05"] = fill_05(sess, tpl["表-05"], data)
        out["表-08"] = fill_08(sess, tpl["表-08"], data)
        out["表-09"] = fill_09(sess, tpl["表-09"], data)
        out["表-11"] = fill_11(sess, tpl["表-11"], data)
    print("\n样例输出：")
    for k, (ods, pdf) in out.items():
        print("  %-6s ODS %8d B  PDF %8d B" % (k, os.path.getsize(ods),
                                               os.path.getsize(pdf)))
    with open(os.path.join(OUT_DIR, "report_files.json"), "w", encoding="utf-8") as f:
        json.dump({k: {"ods": v[0], "pdf": v[1]} for k, v in out.items()},
                  f, ensure_ascii=False, indent=2)
    data["报告文件"] = out
    with open(os.path.join(OUT_DIR, "report_data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    print("P4_REPORT_RESULT=PASS  OUT=%s" % OUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
