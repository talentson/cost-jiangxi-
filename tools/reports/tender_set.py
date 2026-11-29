# -*- coding: utf-8 -*-
"""成套投标报价报表（表-01…表-15，符合清单计价规范分类与常见招标文本排版）。

数据源：工程库 project.db（boq_item / measure_item / other_item / fee_result）。
排版：统一走 tools.reports.layout（A4、宋体、表头重复、页脚页码、金额两位小数）。
"""
from __future__ import annotations

import datetime
import json
import os
import sqlite3

from openpyxl import Workbook

from tools.reports.layout import apply_sheet_layout

TITLES = {
    "cover": "表-01 封面",
    "t02": "表-02 总说明",
    "t05": "表-05 单位工程投标报价汇总表",
    "t06": "表-06 分部分项工程和单价措施项目清单与计价表",
    "t08": "表-08 总价措施项目清单与计价表",
    "t09": "表-09 其他项目清单与计价汇总表",
    "t15": "表-15 规费、税金项目计价表",
    "t03": "表-03 建设项目投标报价汇总表",
    "t04": "表-04 单项工程投标报价汇总表",
    "t07": "表-07 综合单价分析表",
}


def _con(project_dir: str) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{os.path.join(project_dir, 'project.db')}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _quota_name(code: str) -> str:
    """按定额编号回查名称（只读，查不到返回空）。"""
    if not code:
        return ""
    db = os.environ.get("PRICING_ROOT", os.path.join(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))), "out"))
    path = os.path.join(db, "sjms_quota.sqlite")
    if not os.path.isfile(path):
        return ""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT 名称 FROM quota WHERE 编号=? LIMIT 1", (code,)).fetchone()
            if not row:
                row = con.execute("SELECT 名称 FROM quota_book WHERE 编号=? LIMIT 1",
                                  (code,)).fetchone()
        finally:
            con.close()
        return (row[0] or "") if row else ""
    except Exception:
        return ""


def _money(v) -> float:
    try:
        return round(float(str(v).replace(",", "") or 0), 2)
    except ValueError:
        return 0.0


def collect(project_dir: str) -> dict:
    con = _con(project_dir)
    try:
        name = (con.execute("SELECT name FROM project LIMIT 1").fetchone() or ["未命名工程"])[0]
        bills = con.execute(
            "SELECT code,name,unit,qty,ref_price,ref_amount FROM boq_item ORDER BY id").fetchall()
        try:
            measures = con.execute(
                "SELECT name,base,rate,amount,src FROM measure_item ORDER BY id").fetchall()
        except sqlite3.OperationalError:
            measures = []
        try:
            others = con.execute(
                "SELECT seq,name,amount,src FROM other_item ORDER BY id").fetchall()
        except sqlite3.OperationalError:
            others = []
        fee = {}
        fee_items = []
        scalars = {}
        adjust = {"count": 0, "amount": 0.0}
        try:
            row = con.execute(
                "SELECT COUNT(*), IFNULL(SUM(diff_amount),0) FROM price_adjust_log").fetchone()
            if row:
                adjust = {"count": int(row[0] or 0), "amount": round(float(row[1] or 0), 2)}
        except sqlite3.OperationalError:
            pass
        try:
            payload = {}
            for row in con.execute("SELECT payload FROM fee_result ORDER BY id DESC"):
                cand = json.loads(row[0])
                if any(i.get("unit_price") for i in (cand.get("items") or [])):
                    payload = cand
                    break
            if payload:
                fee = payload.get("fee") or {}
                fee_items = payload.get("items") or []
                scalars = {k: payload.get(k) for k in ("A", "I", "K", "total", "regime")}
        except Exception:
            fee = {}
            fee_items = []
            scalars = {}
    finally:
        con.close()
    # 清单金额缺失时，用最近一次取费结果的逐条单价/合价补齐（同源，可追溯）
    by_code = {str(i.get("code")): i for i in fee_items if i.get("code")}
    merged = []
    for b in bills:
        row = dict(b)
        hit = by_code.get(str(row.get("code")))
        if hit and not _money(row.get("ref_price")):
            row["ref_price"] = hit.get("unit_price")
            row["ref_amount"] = hit.get("amount")
        merged.append(row)
    import collections as _co
    codes: list[str] = []
    try:
        _c2 = sqlite3.connect(f"file:{os.path.join(project_dir, 'project.db')}?mode=ro", uri=True)
        try:
            codes = [r[0] for r in _c2.execute("SELECT quota_code FROM boq_subitem")]
        except sqlite3.OperationalError:
            codes = []
        finally:
            _c2.close()
    except Exception:
        codes = []

    def _edition(c: str) -> str:
        c = str(c or "")
        if c.startswith("17") or "-2017-" in c:
            return "2017"
        if c.startswith("23") or "-2023-" in c:
            return "2023"
        if any(k in c for k in ("2001", "2002", "2004", "2006")) or c[:2] in (
                "tj", "zs", "az", "sz", "yl") or c.startswith("C") or c[:1].isdigit():
            return "2000-2006"
        return "未识别"

    cnt = _co.Counter(_edition(c) for c in codes if c)
    editions = {"counts": dict(cnt), "total": sum(cnt.values()),
                "note": ("含 2017/2023 定额 %d 条：仅供总价参考，不作审定依据"
                         % (cnt.get("2017", 0) + cnt.get("2023", 0)))
                        if (cnt.get("2017", 0) + cnt.get("2023", 0))
                        else ("含未识别版次 %d 条，需人工确认" % cnt.get("未识别", 0)
                              if cnt.get("未识别", 0) else
                              "全部为 2000–2006 序列定额，可按基价法出数")}
    return {"name": name, "bills": merged, "editions": editions,
            "measures": [dict(m) for m in measures], "others": [dict(o) for o in others],
            "fee": fee, "scalars": scalars, "fee_items": fee_items, "adjust": adjust}


def _sheet(wb, key: str, header: list[str], rows: list[list], *, landscape=None,
           footer: str = "") -> None:
    ws = wb.create_sheet(TITLES[key][:31])
    ws.append([TITLES[key]])
    ncol = max(len(header), 1)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncol)
    ws.append(header)
    for r in rows:
        ws.append(r)
    apply_sheet_layout(ws, title=TITLES[key], header_row=2, footer=footer)
    if landscape is not None:
        ws.page_setup.orientation = "landscape" if landscape else "portrait"


def build(project_dir: str, out_path: str, *, file_no: str = "") -> str:
    d = collect(project_dir)
    name = d["name"]
    fee = d["fee"]
    total_bill = sum(_money(b["ref_amount"]) for b in d["bills"])
    total_measure = sum(_money(m["amount"]) for m in d["measures"])
    total_other = sum(_money(o["amount"]) for o in d["others"])
    total_fee = _money(fee.get("总造价")) or _money((d.get("scalars") or {}).get("total"))
    unit_measure = sum(_money(b["ref_amount"]) for b in d["bills"]
                       if str(b["code"])[:4] in ("0411", "0413"))
    bill_only = sum(_money(b["ref_amount"]) for b in d["bills"]
                    if str(b["code"])[:4] not in ("0411", "0413"))
    total_measure_all = unit_measure + total_measure
    sc = d.get("scalars") or {}
    fee_base = _money(fee.get("分部分项")) or _money(sc.get("A"))
    base_ok = bool(fee_base) and abs(fee_base - bill_only) <= max(1.0, bill_only * 0.01)
    _g = fee.get("规费") if fee.get("规费") is not None else sc.get("I")
    _s = fee.get("税金") if fee.get("税金") is not None else sc.get("K")
    guifei = _money(_g)
    shuijin = _money(_s)
    fee_missing = (_g is None) or (_s is None)          # 取费未算规费/税金时如实标缺源
    total_calc = (round(bill_only + total_measure_all + total_other + adjust_amt
                        + guifei + shuijin, 2)
                  if (base_ok and not fee_missing) else None)
    footer = "%s  %s" % (name, file_no or "")

    wb = Workbook()
    wb.remove(wb.active)

    # 表-01 封面
    ws = wb.create_sheet("表-01 封面")
    ws["A1"] = ""
    ws["A2"] = "工程量清单投标报价书"
    ws.merge_cells("A2:D2")
    ws.row_dimensions[2].height = 40
    cover_price = ("%.2f 元" % total_calc) if total_calc is not None else "缺源·不出数（取费基数不符）"
    meta = [("工程名称", name), ("招标文件编号", file_no or "—"),
            ("投标报价（小写）", cover_price),
            ("投标报价（大写）", "—"),
            ("编制单位", "（投标人盖章）"), ("法定代表人或其授权人", "（签字盖章）"),
            ("编制人", "（造价人员签字盖专用章）"), ("编制日期", datetime.date.today().strftime("%Y年%m月%d日"))]
    for i, (k, v) in enumerate(meta, start=5):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value=v)
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
    apply_sheet_layout(ws, title="", header_row=1, footer=footer, freeze=False)
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 40

    # 表-02 总说明
    ws = wb.create_sheet("表-02 总说明")
    ws["A1"] = "总说明"
    editions = d.get("editions") or {}
    ed_note = editions.get("note") or ""
    notes = ["1. 本报价书依据招标文件、施工图纸、工程量清单及现行计价依据编制。",
             "2. 定额依据：江西省序列定额库（版次见综合单价分析表来源列），2017 定额仅作参考。",
             "3. 无定额基价的清单未计入报价，缺口清单见附件《缺口说明》。",
             "4. 金额单位：元，保留两位小数。"]
    if ed_note:
        notes.append("5. 定额版次：%s。" % ed_note)
    if (editions.get("counts") or {}).get("2017") or (editions.get("counts") or {}).get("2023"):
        notes.append("6. 本件含 2017/2023 定额条目，仅供总价参考，不得作为审定依据。")
    for i, t in enumerate(notes, start=3):
        ws.cell(row=i, column=1, value=t)
    apply_sheet_layout(ws, title="总说明", header_row=2, footer=footer, freeze=False)
    ws.column_dimensions["A"].width = 96

    # 表-03 / 表-04（本项目按单位工程上卷；多单位工程时按单位分组）
    unit_rows = []
    for u in (d.get("units") or []):
        amt = sum(_money(b["ref_amount"]) for b in u.get("bills", []))
        unit_rows.append([u.get("name") or "单位工程", "%.2f" % amt])
    if not unit_rows:
        unit_rows = [[name, "%.2f" % (bill_only + total_measure_all + total_other)]]
    _sheet(wb, "t03", ["序号", "单项/单位工程名称", "金额（元）"],
           [[str(i), r[0], r[1]] for i, r in enumerate(unit_rows, start=1)], footer=footer)
    _sheet(wb, "t04", ["序号", "单位工程名称", "金额（元）"],
           [[str(i), r[0], r[1]] for i, r in enumerate(unit_rows, start=1)], footer=footer)

    # 表-05 汇总：单价/总价措施分列；合计与封面同一口径
    adjust_amt = float((d.get("adjust") or {}).get("amount") or 0)
    rows = [["1", "分部分项工程费", "%.2f" % bill_only],
            ["2", "措施项目费", "%.2f" % total_measure_all],
            ["2.1", "其中：单价措施项目费", "%.2f" % unit_measure],
            ["2.2", "其中：总价措施项目费", "%.2f" % total_measure],
            ["3", "其他项目费", "%.2f" % total_other],
            ["4", "材料价差调整（信息价−定额价，可撤销）", "%.2f" % adjust_amt],
            ["5", "规费", ("%.2f" % guifei) if (base_ok and not fee_missing) else "缺源·不出数"],
            ["6", "税金", ("%.2f" % shuijin) if (base_ok and not fee_missing) else "缺源·不出数"],
            ["7", "投标报价合计",
             ("%.2f" % total_calc) if total_calc is not None else "缺源·不出数"]]
    if total_calc is None:
        subtotal = round(bill_only + total_measure_all + total_other + adjust_amt, 2)
        rows.append(["7.1", "小计（分部分项+措施+其他+价差，未含规费税金）", "%.2f" % subtotal])
    if total_fee and (total_calc is None or abs(total_fee - total_calc) > 0.01):
        rows.append(["8", "取费结果总造价（对照，口径可能不同）", "%.2f" % total_fee])
    _sheet(wb, "t05", ["序号", "汇总内容", "金额（元）"], rows, footer=footer)

    # 表-06 分部分项与单价措施
    rows = []
    for i, b in enumerate(d["bills"], start=1):
        rows.append([str(i), b["code"], b["name"], b["unit"] or "",
                     _money(b["qty"]), _money(b["ref_price"]), _money(b["ref_amount"])])
    _sheet(wb, "t06", ["序号", "项目编码", "项目名称", "计量单位", "工程量", "综合单价（元）", "合价（元）"],
           rows, landscape=True, footer=footer)

    # 表-07 综合单价分析表（清单 → 定额子目 → 基价×含量）
    rows07 = []
    idx = 0
    for it in (d.get("fee_items") or []):
        subs = it.get("subs") or []
        if not subs:
            continue
        idx += 1
        rows07.append([str(idx), it.get("code", ""), it.get("name", ""), it.get("unit", ""),
                       _money(it.get("qty")), _money(it.get("unit_price")), _money(it.get("amount"))])
        for sb in subs:
            tname = ""
            for tr in (sb.get("traces") or []):
                if tr.get("定额名称"):
                    tname = tr["定额名称"]
                    break
            if not tname:
                tname = _quota_name(str(sb.get("quota", "")))
            rows07.append(["", "　定额 " + str(sb.get("quota", "")), tname or "（定额）",
                           str(sb.get("content") or "1"), "", _money(sb.get("unit_price")),
                           _money(sb.get("amount"))])
    if rows07:
        _sheet(wb, "t07", ["序号", "项目编码/定额", "名称", "单位/含量", "工程量/—",
                           "综合单价/基价（元）", "合价（元）"], rows07,
               landscape=True, footer=footer)

    # 表-08 总价措施
    rows = [[str(i), m["name"], m["base"] or "—", m["rate"] if m["rate"] not in (None, "") else "—",
             _money(m["amount"])] for i, m in enumerate(d["measures"], start=1)]
    _sheet(wb, "t08", ["序号", "项目名称", "计算基础", "费率（%）", "金额（元）"], rows, footer=footer)

    # 表-09 其他项目
    rows = [[o["seq"] or str(i), o["name"], _money(o["amount"]), o["src"] or ""]
            for i, o in enumerate(d["others"], start=1)]
    _sheet(wb, "t09", ["序号", "项目名称", "金额（元）", "备注"], rows, footer=footer)

    # 表-15 规费税金（基数不符时如实写缺源）
    if base_ok:
        rows = [["1", "规费", guifei], ["2", "税金", shuijin], ["", "合计", round(guifei + shuijin, 2)]]
    else:
        rows = [["1", "规费", "缺源（取费基数与本表不符）"],
                ["2", "税金", "缺源（取费基数与本表不符）"],
                ["", "合计", "缺源·不出数"]]
    _sheet(wb, "t15", ["序号", "项目名称", "金额（元）"], rows, footer=footer)

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    wb.save(out_path)
    return out_path
