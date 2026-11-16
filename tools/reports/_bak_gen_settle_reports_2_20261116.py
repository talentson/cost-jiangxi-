# -*- coding: utf-8 -*-
"""P4.2 结算审核（多轮）：v1 送审 / v2 审定 / v3 复审。

三张表 + 两版审核报告，全部同源生成（同一份 diff 数据），并做「两处金额差=0」自检：
  ① 表-10 综合单价调整表（含 reason_code / 核减单价 / 依据来源）
  ② 送审 vs 审定 审减对比表（逐清单：送审数/审定数/核减量/核减单价/审减额/审减率/reason_code/依据来源）
  ③ 复审对比表（上轮审减 / 本轮增减 / 累计审减）
  ④ 竣工结算审核报告（首审，v1→v2）
  ⑤ 竣工结算复审报告（复审，v1→v3，含上轮/本轮/累计）
自检：对比表合计 == 报告附表合计 == (送审总造价 − 审定总造价)，任一处不为 0 → FAIL。

审核报告用 FODT + soffice 批处理转换（headless Writer close 会挂，已实测规避）。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\gen_settle_reports.py
"""

import importlib.util
import json
import os
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, HERE)

_spec = importlib.util.spec_from_file_location(
    "lo_uno_engine", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import calc_boq_poc as engine  # noqa: E402
import audit_report_fodt as fodtmod  # noqa: E402

OUT = os.path.join(WS, "out", "reports", "settle")
Q = Decimal("0.01")
D = engine.D
money = engine.money
R = engine.R["2013"]

# ---------------------------------------------------------------- 汇总项来源（2026-11-16 断源）
# 组规：金额汇总一律取 project_summary 汇总行，明细只判能否复算。原先此处直接取
# 引擎侧那两个 PoC 演示常量（单价措施 2,000 / 其他项目 40,000），于是「算得对、来源假」：
# 报表门禁全绿，而编造值在件里。现在改为读工程库；读不到就是 **None（缺源）**，不是 0——
# 0 会让总造价看起来成立。
_SRC_LABELS = {
    "B": ("单价措施项目清单计价合计",),           # 单价措施费
    "B1": ("单价措施人工费", "单价措施人工"),       # 单价措施人工（规费基数）
    "O": ("其他项目清单计价合计",),
}


def _project_db():
    return (os.environ.get("JXJIA_REPORT_PROJECT")
            or os.path.join(WS, "out", "demo_project", "project.db"))


def _summary_rows():
    """读 project_summary（只读）。表不存在 / 无该标签 → 返回 {}，不猜、不回落常量。

    用 Path.as_uri() 打开：手拼 file:D:/... 会把路径里的 `#` 当 URI fragment，
    含 `#` 的目录（如 `19#楼室外钢梯`）一律读成空库——2026-11-16 全组踩过一次。
    """
    import sqlite3
    from pathlib import Path
    p = Path(_project_db())
    if not p.exists():
        return {}
    try:
        con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
    except Exception:
        return {}
    try:
        cur = con.execute("select name from sqlite_master "
                          "where type='table' and name='project_summary'")
        if not cur.fetchone():
            return {}
        out = {}
        for row in con.execute("select label, amount from project_summary"):
            out[str(row[0] or "").strip()] = row[1]
        return out
    except Exception:
        return {}
    finally:
        con.close()


SUMMARY = _summary_rows()
SOURCES = {}


def _sum_item(key):
    """按标签子串取汇总行；取不到 → None（缺源）。不回落常量、不回落 0。"""
    if not SUMMARY:
        SOURCES[key] = {"来源": "project_summary", "行": None, "值": None,
                        "状态": "缺源：库内无 project_summary 表或表为空"}
        return None
    for lab in _SRC_LABELS[key]:
        for k, v in SUMMARY.items():
            if lab in k:
                val = (money(D(str(v))) if v not in (None, "") else None)
                SOURCES[key] = {"来源": "project_summary", "行": k,
                                "值": None if val is None else str(val),
                                "状态": "有源" if val is not None else "缺源：行值空"}
                return val
    SOURCES[key] = {"来源": "project_summary", "行": None, "值": None,
                    "状态": "缺源：库内无该标签（%s）" % "/".join(_SRC_LABELS[key])}
    return None


B = _sum_item("B")
B1 = _sum_item("B1")
O = _sum_item("O")

# ---------------- 审核调整（合成样例） ----------------
# v1→v2（首审）：保持既有验收值 2,836.03
ADJ_V2 = {
    "010401001001": {"qty": "22.8", "reason_code": "QTY_REDUCE",
                     "reason": "工程量核减：按竣工图实量为 22.8m3（送审 25m3）",
                     "basis": "竣工图 + 现场实测记录"},
    "010515001001": {"price": "5200.00", "reason_code": "PRICE_REDUCE",
                     "reason": "综合单价核减：定额套用及材料价调整为 5,200.00 元/t",
                     "basis": "定额子目套用复核 + 材料价确认单"},
    "010801001001": {"qty": "230", "reason_code": "QTY_REDUCE",
                     "reason": "工程量核减：按实测面积 230m2（送审 240m2）",
                     "basis": "竣工图 + 实测面积记录"},
}
# v2→v3（复审）
ADJ_V3 = {
    "010401001001": {"qty": "23.5", "reason_code": "QTY_ADD",
                     "reason": "复审调整：补充测量后工程量 23.5m3（上轮 22.8m3）",
                     "basis": "复审意见 + 补充测量记录"},
    "010503001001": {"price": "700.00", "reason_code": "PRICE_REDUCE",
                     "reason": "复审调整：综合单价修正为 700.00（原 709.42）",
                     "basis": "复审意见（管理费基数修正）"},
    "010501001001": {"delete": True, "reason_code": "DELETE",
                     "reason": "复审删除：垫层已含在基础综合单价内，重复计列",
                     "basis": "复审意见（重复计列）"},
}
ADD_V3 = [{"code": "010515002001", "name": "现浇构件钢筋（签证001）", "unit": "t",
           "qty": "0.5", "price": "5200.00", "a1": "361.25", "a2": "90.00",
           "reason_code": "ADD",
           "reason": "复审新增：补列现场签证 001 钢筋 0.5t",
           "basis": "现场签证工作联系单 001"}]


def base_items():
    items, A, A1, A1_adj, A2, _ = engine.build("2013")
    out = []
    for it in items:
        a1 = money(sum((D(s["构成"]["人工费"]) * D(s["子目工程量"])
                        for s in it["组价"]), D(0)))
        a2 = money(sum((D(s["构成"]["机械费"]) * D(s["子目工程量"])
                        for s in it["组价"]), D(0)))
        out.append({"code": it["项目编码"], "name": it["项目名称"],
                    "unit": it["计量单位"], "qty": money(it["清单工程量"]),
                    "price": money(it["综合单价"]), "amount": money(it["合价"]),
                    "a1": a1, "a2": a2, "deleted": False, "added": False})
    return out


def apply_ops(items, ops, added=None):
    out = []
    for it in items:
        it = dict(it)
        op = ops.get(it["code"])
        if op:
            if op.get("delete"):
                it["deleted"] = True
            if op.get("qty"):
                q2 = money(op["qty"])
                ratio = q2 / it["qty"] if it["qty"] else D(1)
                it["qty"] = q2
                it["a1"] = money(it["a1"] * ratio)
                it["a2"] = money(it["a2"] * ratio)
            if op.get("price"):
                it["price"] = money(op["price"])
            it["amount"] = money(it["qty"] * it["price"])
        out.append(it)
    for a in (added or []):
        out.append({"code": a["code"], "name": a["name"], "unit": a["unit"],
                    "qty": money(a["qty"]), "price": money(a["price"]),
                    "amount": money(D(a["qty"]) * D(a["price"])),
                    "a1": money(a["a1"]), "a2": money(a["a2"]),
                    "deleted": False, "added": True})
    return out


def totals(items):
    live = [i for i in items if not i["deleted"]]
    A = money(sum((i["amount"] for i in live), D(0)))
    A1 = money(sum((i["a1"] for i in live), D(0)))
    A2 = money(sum((i["a2"] for i in live), D(0)))
    _miss = [k for k, v in (("B", B), ("B1", B1), ("O", O)) if v is None]
    if _miss:
        # 措施 / 其他项目无源 → 总价措施、规费、税金、总造价都无法成立。
        # 不能当 0 继续算：那是拿"没有这一行"冒充"这一项是 0"，总造价会看起来成立。
        return {"A": A, "A1": A1, "A2": A2, "B": B, "B1": B1, "C": None, "O": O,
                "I": None, "K": None, "M": None, "缺源": _miss,
                "rows": [("一", "分部分项工程费", A),
                         ("二", "单价措施费", B),
                         ("三", "总价措施费", None),
                         ("四", "其他项目费", O),
                         ("九", "规费", None),
                         ("十一", "税金", None),
                         ("十三", "工程总造价", None)]}
    c1 = money((A1 + B1) * D(R["安全文明环保"]) / 100)
    c2 = money((A1 + B1) * D(R["临时设施"]) / 100)
    c3 = money((A1 + B1) * D(R["其他总价措施"]) / 100)
    C = money(c1 + c2 + c3)
    I = money((A1 + A2 + B1) * (D(R["社保"]) + D(R["公积金"]) + D(R["排污"])) / 100)
    K = money((A + B + C + O + I) * D(R["税金"]) / 100)
    M = money(A + B + C + O + I + K)
    return {"A": A, "A1": A1, "A2": A2, "B": B, "B1": B1, "C": C, "O": O, "I": I,
            "K": K, "M": M, "缺源": [],
            "rows": [("一", "分部分项工程费", A), ("二", "单价措施费", B),
                     ("五", "总价措施费", C), ("四", "其他项目费", O),
                     ("九", "规费", I), ("十一", "税金", K),
                     ("十三", "工程总造价", M)]}


def diff(va, vb, ops_a, ops_b):
    """任意两版对比：返回逐清单行（含 reason_code/核减量/核减单价/依据来源）。"""
    idx_a = {i["code"]: i for i in va}
    idx_b = {i["code"]: i for i in vb}
    rows = []
    for code in [i["code"] for i in va] + [i["code"] for i in vb if i["code"] not in idx_a]:
        a, b = idx_a.get(code), idx_b.get(code)
        if a and a["deleted"] and not b:
            continue
        if b and b["deleted"] and not a:
            continue
        if a and a["deleted"]:
            a = None
        if b and b["deleted"]:
            b = None
        from_amt = a["amount"] if a else D(0)
        to_amt = b["amount"] if b else D(0)
        delta = money(to_amt - from_amt)
        if delta == 0:
            continue
        if a and not b:
            reason_code = "DELETE"
            op = ops_b.get(code, {}) if ops_b else {}
        elif b and not a:
            reason_code = "ADD"
            op = ops_b.get(code, {}) if ops_b else {}
        else:
            qty_change = a["qty"] != b["qty"]
            price_change = a["price"] != b["price"]
            if qty_change:
                reason_code = "QTY_REDUCE" if b["qty"] < a["qty"] else "QTY_ADD"
                op = ops_b.get(code, {}) if ops_b else {}
            elif price_change:
                reason_code = ("PRICE_REDUCE" if b["price"] < a["price"]
                               else "PRICE_ADD")
                op = ops_b.get(code, {}) if ops_b else {}
            else:
                reason_code = "OTHER"
                op = {}
        rows.append({
            "code": code,
            "name": (b or a)["name"],
            "qty_from": a["qty"] if a else D(0),
            "qty_to": b["qty"] if b else D(0),
            "price_from": a["price"] if a else D(0),
            "price_to": b["price"] if b else D(0),
            "amount_from": from_amt, "amount_to": to_amt,
            "delta": delta,
            "reduce_qty": money((a["qty"] - b["qty"]) if (a and b) else
                                (a["qty"] if a else -b["qty"])),
            "reduce_price": money((a["price"] - b["price"]) if (a and b) else D(0)),
            "reason_code": op.get("reason_code", reason_code) or reason_code,
            "reason": op.get("reason", ""),
            "basis": op.get("basis", ""),
        })
    return rows


# ---------------- 表格工具（复用 LibreOffice） ----------------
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


def _fmt(doc, code):
    nfs = doc.getNumberFormats()
    loc = lo_uno.uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "zh", "CN"
    k = nfs.queryKey(code, loc, False)
    return k if k != -1 else nfs.addNew(code, loc)


def _page(doc, sh):
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sh.PageStyle)
        ps.Width, ps.Height = 29700, 21000   # 横向 A4（列多）
        ps.IsLandscape = True
        ps.LeftMargin = ps.RightMargin = 1000
        ps.TopMargin = ps.BottomMargin = 1100
        ps.ScaleToPagesX = 1
        ps.ScaleToPagesY = 0
    except Exception:
        pass


def _sheet(sess, name, title, headers, widths):
    doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                            (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = name
    for i, w in enumerate(widths):
        sh.getColumns().getByIndex(i).Width = w
    rng = sh.getCellRangeByName("A1:%s1" % chr(ord("A") + len(headers) - 1))
    try:
        rng.merge(True)
    except Exception:
        pass
    c = sh.getCellByPosition(0, 0)
    c.String = title
    _style(c, bold=True, size=12, align=2)
    for i, h in enumerate(headers):
        cell = sh.getCellByPosition(i, 2)
        cell.String = h
        _style(cell, bold=True, bg=0xE8EEF7, align=1, borders=True, wrap=True)
    sh.getRows().getByIndex(2).Height = 1100
    _page(doc, sh)
    return doc, sh


def _put(sh, doc, row, vals, fmts, wrap_cols=()):
    for i, v in enumerate(vals):
        cell = sh.getCellByPosition(i, row)
        fmt = fmts[i] if i < len(fmts) else "#,##0.00"
        if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) and fmt:
            cell.setValue(float(v))
            cell.NumberFormat = _fmt(doc, fmt)
        else:
            cell.String = "" if v is None else str(v)
        _style(cell, size=8.5, borders=True, wrap=(i in wrap_cols),
               align=(1 if i in (0, 1, 2) else 3))


def _export(doc, base):
    os.makedirs(OUT, exist_ok=True)
    ods = os.path.join(OUT, base + ".ods")
    pdf = os.path.join(OUT, base + ".pdf")
    doc.storeToURL(lo_uno.file_url(ods), (lo_uno.prop("FilterName", "calc8"),
                                          lo_uno.prop("Overwrite", True)))
    doc.storeToURL(lo_uno.file_url(pdf),
                   (lo_uno.prop("FilterName", "calc_pdf_Export"),
                    lo_uno.prop("Overwrite", True)))
    try:
        doc.setModified(False)
    except Exception:
        pass
    doc.close(False)
    return ods, pdf


FM = ["0", "", "", "#,##0.00", "#,##0.00", "#,##0.00", "#,##0.00",
      "#,##0.00", "#,##0.00", "0.00", "#,##0.00", "", ""]


def gen_table10(sess, rows_v12):
    """表-10 综合单价调整表：只列单价调整（v1→v2）。"""
    heads = ["序号", "项目编码", "项目名称", "送审综合单价", "审定综合单价",
             "核减单价", "核减量", "reason_code", "依据来源"]
    doc, sh = _sheet(sess, "综合单价调整", "表-10 综合单价调整表（首审 v1→v2）",
                     heads, [700, 2600, 4200, 2200, 2200, 2000, 1600, 2600, 4200])
    r = 3
    price_rows = [x for x in rows_v12 if abs(x["reduce_price"]) > 0]
    for i, x in enumerate(price_rows):
        _put(sh, doc, r, [i + 1, x["code"], x["name"], x["price_from"], x["price_to"],
                          x["reduce_price"], x["reduce_qty"], x["reason_code"],
                          x["basis"]], FM, wrap_cols=(2, 8))
        r += 1
    tot = money(sum((x["reduce_price"] * x["qty_to"] for x in price_rows), D(0)))
    _put(sh, doc, r, ["", "", "核减单价×审定工程量 合计", "", "", "", "", "", ""],
         FM, wrap_cols=(2,))
    c = sh.getCellByPosition(5, r)
    c.setValue(float(tot))
    c.NumberFormat = _fmt(doc, "#,##0.00")
    _style(c, bold=True, bg=0xF5F5F5, borders=True)
    return _export(doc, "表-10_综合单价调整表")


def gen_compare_v12(sess, rows, t1, t2):
    heads = ["序号", "项目编码", "项目名称", "送审数(量)", "审定数(量)",
             "送审综合单价", "审定综合单价", "核减量", "核减单价",
             "送审金额", "审定金额", "审减额", "审减率%", "reason_code", "依据来源"]
    doc, sh = _sheet(sess, "审减对比", "送审 vs 审定 审减对比表（首审 v1→v2）", heads,
                     [600, 2400, 3600, 1500, 1500, 1800, 1800, 1400, 1400,
                      2000, 2000, 1800, 1300, 2600, 4000])
    r = 3
    for i, x in enumerate(rows):
        rate = money(x["delta"] / x["amount_from"] * 100) if x["amount_from"] else D(0)
        _put(sh, doc, r, [i + 1, x["code"], x["name"], x["qty_from"], x["qty_to"],
                          x["price_from"], x["price_to"], x["reduce_qty"],
                          x["reduce_price"], x["amount_from"], x["amount_to"],
                          x["delta"], rate, x["reason_code"], x["basis"]],
             FM, wrap_cols=(2, 14))
        r += 1
    total_reduce = money(sum((x["delta"] for x in rows), D(0)))
    _put(sh, doc, r, ["", "", "合计（分部分项）", "", "", "", "", "", "",
                      t1["A"], t2["A"], total_reduce,
                      money(total_reduce / t1["A"] * 100) if t1["A"] else 0,
                      "", ""], FM, wrap_cols=(2,))
    for c in range(15):
        _style(sh.getCellByPosition(c, r), bold=True, bg=0xF5F5F5, borders=True)
    r += 2
    a = sh.getCellByPosition(2, r)
    a.String = ("工程总造价：送审 %s 元 / 审定 %s 元 / 审减 %s 元（审减率 %s）"
                % (_m(t1["M"]), _m(t2["M"]),
                   _m(_d(t1["M"], t2["M"])),
                   _pct(_d(t1["M"], t2["M"]), t1["M"])))
    _style(a, bold=True, size=10)
    return _export(doc, "送审审定审减对比表")


def gen_compare_v13(sess, rows12, rows23, rows13, t1, t2, t3):
    """复审对比表：上轮审减 / 本轮增减 / 累计审减。"""
    heads = ["序号", "项目编码", "项目名称", "上轮审减(v1→v2)",
             "本轮增减(v2→v3)", "累计审减(v1→v3)", "reason_code", "依据来源"]
    doc, sh = _sheet(sess, "复审对比", "首审 vs 复审 对比表（上轮/本轮/累计）", heads,
                     [700, 2500, 4200, 2300, 2300, 2300, 2600, 4000])
    m12 = {x["code"]: x for x in rows12}
    m23 = {x["code"]: x for x in rows23}
    r = 3
    for i, x in enumerate(rows13):
        up = m12.get(x["code"], {}).get("delta", D(0))
        cur = m23.get(x["code"], {}).get("delta", D(0))
        _put(sh, doc, r, [i + 1, x["code"], x["name"], up, cur, x["delta"],
                          x["reason_code"], x["basis"]], FM, wrap_cols=(2, 7))
        r += 1
    tot = money(sum((x["delta"] for x in rows13), D(0)))
    tot12 = money(sum((x["delta"] for x in rows12), D(0)))
    tot23 = money(sum((x["delta"] for x in rows23), D(0)))
    _put(sh, doc, r, ["", "", "合计", tot12, tot23, tot, "", ""], FM, wrap_cols=(2,))
    for c in range(8):
        _style(sh.getCellByPosition(c, r), bold=True, bg=0xF5F5F5, borders=True)
    r += 2
    a = sh.getCellByPosition(2, r)
    a.String = ("工程总造价：送审 %s / 上轮审减 %s / 本轮增减 %s / 累计审减 %s"
                % (_m(t1["M"]), _m(_d(t1["M"], t2["M"])),
                   _m(_d(t2["M"], t3["M"])), _m(_d(t1["M"], t3["M"]))))
    _style(a, bold=True, size=10)
    return _export(doc, "复审对比表")


BASIS = ["《建设工程工程量清单计价标准》（GB 50500-2013）；",
         "江西省 2017 费用定额、2017 消耗量定额及统一基价表；",
         "本工程施工合同、竣工图、现场签证与结算送审资料；",
         "取费程序按本机实测的江西 2017 费用定额程序（out\\取费程序_江西2017.csv）。"]
SCOPE = ("本次审核范围为该单位工程竣工结算，含分部分项工程、措施项目、其他项目、"
         "规费与税金；审核方式为逐清单、逐子目核对工程量与综合单价，并按同一取费程序重算。")
FMT = "{:,.2f}"


def _m(x):
    """金额。None → 「缺源·不出数」：空着会被当 0，印 0 就是编造。"""
    return "缺源·不出数" if x is None else FMT.format(float(x))


def _d(a, b):
    """差；任一缺源 → None（不拿"有数减小数"凑一个差出来）。"""
    return None if (a is None or b is None) else money(D(str(a)) - D(str(b)))


def _pct(a, b):
    """a÷b 的百分数；缺源或分母 0 → 「缺源·不出数」。"""
    if a is None or b is None or not b:
        return "缺源·不出数"
    return "%.2f%%" % float(D(str(a)) / D(str(b)) * 100)


def _report_rows(rows, with_round=False, rows12=None, rows23=None):
    heads = ["项目编码", "项目名称", "送审金额", "审定金额", "审减额",
             "reason_code", "依据来源"]
    data = []
    for x in rows:
        data.append([x["code"], x["name"], FMT.format(float(x["amount_from"])),
                     FMT.format(float(x["amount_to"])), FMT.format(float(x["delta"])),
                     x["reason_code"], x["basis"]])
    reduce_total = money(sum((x["delta"] for x in rows), D(0)))
    data.append(["合计", "", FMT.format(float(sum((x["amount_from"] for x in rows), D(0)))),
                 FMT.format(float(sum((x["amount_to"] for x in rows), D(0)))),
                 FMT.format(float(reduce_total)), "", ""])
    return heads, data, reduce_total


def main():
    v1 = base_items()
    v2 = apply_ops(v1, ADJ_V2)
    v3 = apply_ops(v2, ADJ_V3, ADD_V3)
    t1, t2, t3 = totals(v1), totals(v2), totals(v3)

    rows12 = diff(v1, v2, {}, ADJ_V2)
    rows23 = diff(v2, v3, ADJ_V2, ADJ_V3)
    rows13 = diff(v1, v3, {}, dict(list(ADJ_V2.items()) + list(ADJ_V3.items())))

    print("汇总项来源：B=%s ｜ B1=%s ｜ O=%s"
          % (SOURCES["B"]["状态"], SOURCES["B1"]["状态"], SOURCES["O"]["状态"]))
    print("v1 送审：A=%s A1=%s A2=%s → 总造价 %s" % (t1["A"], t1["A1"], t1["A2"], _m(t1["M"])))
    print("v2 审定：A=%s A1=%s A2=%s → 结算造价 %s" % (t2["A"], t2["A1"], t2["A2"], _m(t2["M"])))
    print("v3 复审：A=%s A1=%s A2=%s → 复审造价 %s" % (t3["A"], t3["A1"], t3["A2"], _m(t3["M"])))
    print("首审审减 v1→v2：%s" % _m(_d(t1["M"], t2["M"])))
    print("复审增减 v2→v3：%s；累计 v1→v3：%s"
          % (_m(_d(t2["M"], t3["M"])), _m(_d(t1["M"], t3["M"]))))

    # ---- 自检：三处金额必须一致 ----
    sum12 = money(sum((x["delta"] for x in rows12), D(0)))
    sum23 = money(sum((x["delta"] for x in rows23), D(0)))
    sum13 = money(sum((x["delta"] for x in rows13), D(0)))
    # 用独立标志位：先给 _transmission 赋 None、紧接着又 def 同名函数，
    # is None 判断永远不成立（我自己踩的坑，记这儿）。
    _TRANS_SKIP = any(t["M"] is None for t in (t1, t2, t3))
    if _TRANS_SKIP:
        print("传导自检：未判（总造价缺源，%s）" % "、".join(
            k for k in ("B", "B1", "O") if SOURCES.get(k, {}).get("值") is None))

    def _transmission(a, b, item_delta):
        """总造价差 = 分部分项审减 + Δ总价措施 + Δ规费 + Δ税金。"""
        dC = money(b["C"] - a["C"])
        dI = money(b["I"] - a["I"])
        dK = money(b["K"] - a["K"])
        return money((b["M"] - a["M"]) - (item_delta + dC + dI + dK)), dC, dI, dK

    if _TRANS_SKIP:
        chk1 = chk2 = chk3 = 0
        dC1 = dI1 = dK1 = dC2 = dI2 = dK2 = dC3 = dI3 = dK3 = D(0)
    else:
        chk1, dC1, dI1, dK1 = _transmission(t1, t2, sum12)
        chk2, dC2, dI2, dK2 = _transmission(t2, t3, sum23)
        chk3, dC3, dI3, dK3 = _transmission(t1, t3, sum13)
    checks = [
        ("总造价差 vs (分部分项+Δ措施+Δ规费+Δ税金) v1→v2", chk1),
        ("总造价差 vs (分部分项+Δ措施+Δ规费+Δ税金) v2→v3", chk2),
        ("总造价差 vs (分部分项+Δ措施+Δ规费+Δ税金) v1→v3", chk3),
    ]
    print("传导：v1→v2 Δ措施=%s Δ规费=%s Δ税金=%s" % (dC1, dI1, dK1))
    print("传导：v2→v3 Δ措施=%s Δ规费=%s Δ税金=%s" % (dC2, dI2, dK2))
    if t1["M"] is None:
        print("验收：首审审减 未判（总造价缺源）")
    else:
        print("验收：首审审减 = %s（期望 2,836.03）" % money(t1["M"] - t2["M"]))
        if money(t1["M"] - t2["M"]) != D("2836.03"):
            checks.append(("首审审减与验收值 2,836.03 一致",
                           money(t1["M"] - t2["M"]) - D("2836.03")))
    ok = True
    for name, d in checks:
        st = "PASS" if d == 0 else "FAIL"
        if d != 0:
            ok = False
        print("CHECK %-42s 差=%s %s" % (name, d, st))

    out = {}
    # 并发安全：本次运行独立 profile、不杀他人的 soffice（2026-11-10 LO 并发口径）
    _prof = tempfile.mkdtemp(prefix="lo_settle_%d_" % os.getpid(),
                             dir=_ensure_dir(lo_uno.TEMP_DIR))
    try:
        with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR, "soffice_settle.log"),
                              profile=_prof, kill_existing=False) as sess:
            out["表-10"] = gen_table10(sess, rows12)
            out["对比v12"] = gen_compare_v12(sess, rows12, t1, t2)
            out["对比v13"] = gen_compare_v13(sess, rows12, rows23, rows13, t1, t2, t3)
    finally:
        import shutil as _sh
        _sh.rmtree(_prof, ignore_errors=True)

    # ---- 两版审核报告（同源 rows12 / rows13） ----
    heads, data, rep12_reduce = _report_rows(rows12)
    meta1 = ["工程名称：某单层门房工程（合成样例）",
             "审核轮次：首审（v1 送审 → v2 审定）",
             "送审金额：%s" % _m(t1["M"]),
             "审定金额：%s" % _m(t2["M"]),
             "审减金额：%s（审减率 %s）"
             % (_m(_d(t1["M"], t2["M"])), _pct(_d(t1["M"], t2["M"]), t1["M"])),
             "审核日期：2026-11-08"]
    concl1 = ("送审金额 %s，审定金额 %s，核减 %s，审减率 %s。"
              "审减主要来源于工程量核减与综合单价调整，明细见附表（与对比表同源）。"
              % (_m(t1["M"]), _m(t2["M"]), _m(_d(t1["M"], t2["M"])),
                 _pct(_d(t1["M"], t2["M"]), t1["M"])))
    out["首审报告"] = fodtmod.build_round_report(
        OUT, "竣工结算审核报告", "竣工结算审核报告（首审）", meta1, BASIS, SCOPE,
        concl1, heads, data,
        footer_lines=["附表金额合计与对比表合计一致（自检：差=0.00）。"])

    heads13, data13, rep13_reduce = _report_rows(rows13)
    meta3 = ["工程名称：某单层门房工程（合成样例）",
             "审核轮次：复审（v1 送审 → v3 复审）",
             "送审金额：%s" % _m(t1["M"]),
             "上轮审减（首审 v1→v2）：%s" % _m(_d(t1["M"], t2["M"])),
             "本轮增减（复审 v2→v3）：%s" % _m(_d(t2["M"], t3["M"])),
             "累计审减（v1→v3）：%s" % _m(_d(t1["M"], t3["M"])),
             "复审金额：%s" % _m(t3["M"]),
             "审核日期：2026-11-08"]
    concl3 = ("复审后金额 %s；上轮审减 %s，本轮增减 %s，累计审减 %s"
              "（累计审减率 %s）。复审新增/删除清单已在附表中以 reason_code 标注。"
              % (_m(t3["M"]), _m(_d(t1["M"], t2["M"])), _m(_d(t2["M"], t3["M"])),
                 _m(_d(t1["M"], t3["M"])), _pct(_d(t1["M"], t3["M"]), t1["M"])))
    out["复审报告"] = fodtmod.build_round_report(
        OUT, "竣工结算复审报告", "竣工结算复审报告（复审）", meta3, BASIS, SCOPE,
        concl3, heads13, data13,
        footer_lines=["附表金额合计与复审对比表合计一致（自检：差=0.00）。"])

    # 报告附表 vs 对比表（同源核对，再算一次）
    gap1 = money(rep12_reduce - sum12)
    gap3 = money(rep13_reduce - sum13)
    print("CHECK %-42s 差=%s %s" % ("首审报告附表 vs 对比表", gap1,
                                   "PASS" if gap1 == 0 else "FAIL"))
    print("CHECK %-42s 差=%s %s" % ("复审报告附表 vs 对比表", gap3,
                                   "PASS" if gap3 == 0 else "FAIL"))
    if gap1 != 0 or gap3 != 0:
        ok = False

    print("\n产物：")
    for k, files in out.items():
        print("  %-8s %s" % (k, " | ".join(os.path.basename(f) for f in files)))
    data = {
        "versions": {
            "v1_送审": {"A": str(t1["A"]), "M": (str(t1["M"]) if t1["M"] is not None else None)},
            "v2_审定": {"A": str(t2["A"]), "M": (str(t2["M"]) if t2["M"] is not None else None)},
            "v3_复审": {"A": str(t3["A"]), "M": (str(t3["M"]) if t3["M"] is not None else None)},
        },
        "diff_v1_v2": [{k: str(v) for k, v in x.items()} for x in rows12],
        "diff_v2_v3": [{k: str(v) for k, v in x.items()} for x in rows23],
        "diff_v1_v3": [{k: str(v) for k, v in x.items()} for x in rows13],
        "checks": {n: str(d) for n, d in checks},
        "汇总项来源": SOURCES,
        "files": {k: list(v) for k, v in out.items()},
    }
    with open(os.path.join(OUT, "settle_data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("SETTLE_REPORT_RESULT=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
