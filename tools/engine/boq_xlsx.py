# -*- coding: utf-8 -*-
"""广联达导出 Excel（清单/汇总/人材机）解析器：供 CLI `import-boq-xlsx` 与 Web 复用。

不假设固定表头：按关键词命中列，每个 sheet 判定为 清单表 / 汇总表 / 人材机表 / 未知。
清单表三条硬校验（与 `36_import_gccp_export.py` 同口径）：
  ① 合价 = 工程量 × 综合单价（容差 0.01）
  ② 合计行 = Σ 合价（有合计行时）
  ③ 项目编码合法（12 位数字 或 01B001 型）
"""
import re

import openpyxl

try:                                     # 正常按包导入
    import sheet_registry as sr
except ImportError:                      # 被 importlib 按文件路径单独加载时（cli/自测）
    import os as _os
    import sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    import sheet_registry as sr

COLS = {
    "seq": ["序号"],
    "code": ["项目编码", "清单编码", "编码", "定额编号"],
    "name": ["项目名称", "清单名称", "名称", "汇总内容"],
    "feature": ["项目特征", "特征描述", "项目特征描述"],
    "unit": ["计量单位", "单位"],
    "qty": ["工程量", "数量"],
    "price": ["综合单价", "单价"],
    "amount": ["合价", "金额"],
    "base": ["计算基础", "计费基数", "计算基数"],
    "rate": ["费率"],
}
CODE_OK = re.compile(r"^(\d{12}|\d{2}B\d{3})$")
TOL = 0.01
# 小计/合计行（含「本页小计」「病害处理小计」「分部分项合计」等）
SUBTOTAL_KW = ("小计", "合计", "总计", "本页小计")
# 分页重复表头（这些值出现在编码/名称列时按表头跳过，不当脏数据）
HEADER_CODE = ("项目编码", "清单编码", "编码", "定额编号")
HEADER_NAME = ("项目名称", "清单名称", "名称")

_FULL2HALF = str.maketrans("０１２３４５６７８９，．", "0123456789,.")


def _norm(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _num(v):
    """类型归一化：int/float/str/Decimal 统一成 float；去千分位、空格、全角、货币符号。"""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:                                  # Decimal / numpy 数值
        return float(v)
    except (TypeError, ValueError):
        pass
    s = str(v).translate(_FULL2HALF)
    s = s.replace(",", "").replace("，", "").replace("\u00a0", "")
    s = s.replace(" ", "").replace("￥", "").replace("¥", "").replace("元", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _is_subtotal(name):
    return bool(name) and any(k in name for k in SUBTOTAL_KW)


def _is_repeated_header(code, name):
    return (code in HEADER_CODE) or (name in HEADER_NAME)


def _row_cols_list(cells):
    """同 _row_cols，但入参是一行的值列表（避免 read_only 模式下逐格 ws.cell 的 O(n) 访问）。"""
    got = {}
    for i, v in enumerate(cells, 1):
        h = _norm(v)
        if not h:
            continue
        for key, kws in COLS.items():
            if key in got:
                continue
            if any(k in h for k in kws):
                got[key] = i
                # 审核书版【分部1】的表头是「项目名称与特征」：名称与特征同格、换行分隔。
                # 不识别这一列会把特征全判成空，特征完整率被系统性压低（实测约 2.7pp）。
                if key == "name" and "与特征" in h:
                    got["_name_with_feature"] = True
    return got


def _row_cols(ws, r):
    return _row_cols_list([ws.cell(row=r, column=c).value
                           for c in range(1, min(ws.max_column, 40) + 1)])


def _looks_like_subheader_list(cells):
    hits = 0
    for v in cells:
        s = _norm(v)
        if not s:
            continue
        if CODE_OK.match(s) or re.fullmatch(r"\d{2,}", s):
            return False           # 数据行（编码/序号），不是表头
        if any(k in s for k in ("综合单价", "综合合价", "金额", "费率", "计算基数")):
            hits += 1
    return hits > 0


def _looks_like_subheader(ws, r):
    """下一行是否像「明细标题行」（如 金额（元）下面再拆 综合单价/综合合价/暂估价）。"""
    if r > ws.max_row:
        return False
    return _looks_like_subheader_list(
        [ws.cell(row=r, column=c).value for c in range(1, min(ws.max_column, 40) + 1)])


def _looks_like_third_header_list(cells):
    """第三层表头（如「其中 / 暂估价」）：只含限定词，且**不贡献任何列**。

    表-08 的表头是三层（GBQ4 导出件实测 r3/r4/r5）：
    ① `序号|编码|名称|项目特征描述|计量单位|工程量|金额（元）`
    ② `综合单价`、`合价`（把「金额（元）」拆开）
    ③ `其中` / `暂估价`
    旧逻辑只吃到第二层，`header_rows` 记 2 而实际 3，数据起始行差一行。GBQ4 导出件因为
    这一行无编码无名称被跳过了，所以只是「侥幸对」；一旦金额列有值，它会被当成数据行。
    """
    words = ("其中", "暂估价", "费用", "费率", "（%）", "(%)", "金额")
    hit = 0
    for v in cells:
        s = _norm(v)
        if not s:
            continue
        if CODE_OK.match(s) or re.fullmatch(r"\d{2,}", s):
            return False
        if not any(w in s for w in words):
            return False
        hit += 1
    return hit > 0


def detect_header(ws, max_scan=14):
    """支持上下两行表头（表-08/11 常见：组标题行 + 明细标题行），返回 (行号, 列map, 表头行数)。

    一次性把前 max_scan 行读成列表再判定。read_only 模式下 ws.cell() 每次都要从头扫，
    逐格访问会把整本解析拖慢数倍（实测 30 本 124 秒 → 约 30 秒）。
    """
    limit = min(ws.max_row or 0, max_scan)
    if limit <= 0:
        return (None, {}, 1)
    head = [list(r) for r in ws.iter_rows(min_row=1, max_row=limit, values_only=True)]

    best = (None, {}, 1)
    for i in range(len(head)):
        got = _row_cols_list(head[i])
        nrows = 1
        if len(got) < 10 and _looks_like_subheader_list(head[i + 1] if i + 1 < len(head) else []):
            merged = dict(got)
            for k, v in _row_cols_list(head[i + 1]).items():
                # 明细标题行的 单价/合价/费率/基数 更具体，覆盖组标题行的泛匹配
                if k in ("price", "amount", "rate", "base") or k not in merged:
                    merged[k] = v
            if len(merged) > len(got):
                got, nrows = merged, 2
        # 第三层表头（其中/暂估价）：只有它**不贡献新列**时才计数，
        # 这样对没有第三层的表（绝大多数 xlsx 报表）行为完全不变。
        if nrows >= 1:
            nxt = head[i + nrows] if i + nrows < len(head) else []
            if nxt and _looks_like_third_header_list(nxt) and len(_row_cols_list(nxt)) == 0:
                nrows += 1
        if len(got) >= 3 and len(got) > len(best[1]):
            best = (i + 1, dict(got), nrows)
    return best


def classify(cols):
    if "code" in cols and "qty" in cols and "amount" in cols:
        return "清单表"
    if "name" in cols and "amount" in cols and "qty" not in cols:
        return "汇总表"
    if "name" in cols and "qty" in cols and "price" in cols and "amount" in cols:
        return "人材机表"
    return "未知"


def _aux_cols(rows):
    """辅助表列图：name/code/base/rate/amount/seq（表头行取命中最多者）。"""
    want = {"seq": ["序号"], "code": ["项目编码", "编码"], "name": ["项目名称", "汇总内容"],
            "base_text": ["计算基础"], "base_num": ["计算基数"], "rate": ["费率"],
            "amount": ["金额"]}
    best = (0, {})
    for r, row in enumerate(rows[:10]):
        got = {}
        for i, cell in enumerate(row):
            s = str(cell).replace("\n", "").strip() if cell is not None else ""
            for k, kws in want.items():
                if k in got:
                    continue
                if any(w in s for w in kws):
                    got[k] = i
        if len(got) > len(best[1]):
            best = (r, got)
    return best


def _num_at(row, cols, key):
    i = cols.get(key)
    if i is None or i >= len(row):
        return None
    v = row[i]
    if v is None:
        return None
    try:
        return float(Decimal(str(v)))
    except Exception:
        return _num(v)


def _parse_aux(out, ws, rows):
    """结构化辅助表：表-11 一级措施 / 表-12 其他 / 表-13 规费税金 / 表-04 汇总。"""
    hr, cols = _aux_cols(rows)
    if not cols:
        return
    title = ws.title
    data = rows[hr + 1:]
    if "措施" in title:
        for row in data:
            code = str(row[cols["code"]]).strip() if cols.get("code") is not None \
                and cols["code"] < len(row) and row[cols["code"]] is not None else ""
            nm = row[cols["name"]] if cols.get("name") is not None and cols["name"] < len(row) else None
            amt = _num_at(row, cols, "amount")
            if code and "." not in code and nm and amt is not None:
                out["aux"]["measures"].append({"code": code, "name": str(nm), "amount": amt,
                                               "base": row[cols["base_text"]] if cols.get("base_text") is not None
                                               and cols["base_text"] < len(row) else None,
                                               "rate": _num_at(row, cols, "rate")})
    elif "其他项目" in title:
        for row in data:
            seq = str(row[cols["seq"]]).strip() if cols.get("seq") is not None \
                and cols["seq"] < len(row) and row[cols["seq"]] is not None else ""
            nm = row[cols["name"]] if cols.get("name") is not None and cols["name"] < len(row) else None
            amt = _num_at(row, cols, "amount")
            if seq and "." not in seq and nm and amt is not None:
                out["aux"]["others"].append({"seq": seq, "name": str(nm), "amount": amt})
    elif "规费" in title or "税金" in title:
        for row in data:
            nm = row[cols["name"]] if cols.get("name") is not None and cols["name"] < len(row) else None
            if not nm:
                continue
            out["aux"]["fees"].append({
                "name": str(nm).strip(),
                "base": _num_at(row, cols, "base_num"),
                "rate": _num_at(row, cols, "rate"),
                "amount": _num_at(row, cols, "amount")})
    if title.startswith("表-04") or "汇总表" in title:
        for row in data:
            nm = row[cols["name"]] if cols.get("name") is not None and cols["name"] < len(row) else None
            if nm is None:
                continue
            nm = str(nm).strip()
            if not nm or nm in ("序号", "汇总内容", "金额", "金额（元）", "金额:(元)"):
                continue
            if nm.startswith(("注", "表—", "表-", "工程名称", "标段")) or "汇总表" in nm:
                continue
            amt = _num_at(row, cols, "amount")
            if amt is None:
                # 2026-11-10 Chief 契约：源行金额为空/「－」也必须显式落一行（→0），
                # 下游不得用「表不存在」当 0（如「四 其他项目清单计价合计 －」）。
                out["aux"]["summary04"].append(
                    {"name": nm + "（源行金额为空 → 0）", "amount": 0})
            else:
                out["aux"]["summary04"].append({"name": nm, "amount": amt})


def parse(path, workbook=None, index_only=False):
    """返回 {file, sheets, boq, summary, aux, checks, scale, sheet_index}。

    aux = 表-11措施/表-12其他/表-13规费税金/表-04汇总。
    workbook 传入已打开的 openpyxl 工作簿时复用之（不关闭），避免同一文件被解析两遍。
    index_only=True 时只出 sheet 索引与分类统计、不解析明细（大型文件先看规模再决定范围）。
    """
    wb = workbook if workbook is not None else openpyxl.load_workbook(path, data_only=True, read_only=True)
    owns = workbook is None
    out = {"file": path, "sheets": {}, "boq": [], "summary": [], "checks": {},
           "resources": [],
           "aux": {"measures": [], "others": [], "fees": [], "summary04": []}}
    for ws in wb.worksheets:
        hr, cols, nhr = detect_header(ws)
        typ = classify(cols) if hr else "未知"
        # G1：表名特征 + 列指纹双重判定，得到细分类型（含单价/总价措施之分）
        kind_ex, kind_reason = sr.classify_sheet(ws.title, cols)
        rec = {"type": typ, "type_ex": kind_ex, "type_reason": kind_reason,
               "measure_kind": sr.measure_kind_of(ws.title),
               "header_row": hr, "header_rows": nhr, "cols": cols, "n_rows": 0}
        out["sheets"][ws.title] = rec
        if index_only:
            if typ == "清单表":
                rec["n_rows_est"] = max(0, (ws.max_row or 1) - (hr or 0) - nhr)
            continue
        if typ != "清单表":
            if typ == "汇总表":
                for r in range(hr + nhr, ws.max_row + 1):
                    nm = _norm(ws.cell(row=r, column=cols["name"]).value)
                    amt = _num(ws.cell(row=r, column=cols["amount"]).value)
                    if nm and amt is not None and not _is_subtotal(nm):
                        out["summary"].append({"sheet": ws.title, "name": nm,
                                               "amount": amt, "row": r})
                grid = [[ws.cell(row=r, column=c).value for c in range(1, ws.max_column + 1)]
                        for r in range(1, ws.max_row + 1)]
                _parse_aux(out, ws, grid)
            continue
        if kind_ex == sr.KIND_RESOURCE:
            # 表-09 人材机价差汇总表：列结构和清单表一样（编码+量+价+合价），
            # 但它是材料价差，不是清单项。混进 boq 会把 2,642 万材料价差算进清单合计。
            for r in range(hr + nhr, ws.max_row + 1):
                code = _norm(ws.cell(row=r, column=cols["code"]).value)
                name = _norm(ws.cell(row=r, column=cols["name"]).value)
                if not code and not name:
                    continue
                if _is_repeated_header(code, name) or _is_subtotal(name) or not code:
                    continue
                out["resources"].append({
                    "sheet": ws.title, "code": code, "name": name,
                    "unit": _norm(ws.cell(row=r, column=cols["unit"]).value) if "unit" in cols else "",
                    "qty": _num(ws.cell(row=r, column=cols["qty"]).value) if "qty" in cols else None,
                    "price": _num(ws.cell(row=r, column=cols["price"]).value) if "price" in cols else None,
                    "amount": _num(ws.cell(row=r, column=cols["amount"]).value) if "amount" in cols else None,
                    "row": r})
            rec["n_rows"] = len(out["resources"])
            continue
        cur_section, cur_section_kind, cur_div = "", None, ""   # G1：按段（分部／单价措施／总价措施）跟踪
        name_col = cols.get("name")
        split_feature = bool(cols.get("_name_with_feature")) and name_col
        for r in range(hr + nhr, ws.max_row + 1):
            code = _norm(ws.cell(row=r, column=cols["code"]).value)
            if split_feature:
                # 名称与特征同格：按换行拆开，首行是名称，其余是特征（必须在 _norm 压平之前取）
                raw = ws.cell(row=r, column=name_col).value
                raw_s = "" if raw is None else str(raw).replace("\r\n", "\n").replace("\r", "\n")
                lines = [x.strip() for x in raw_s.split("\n") if x.strip()]
                name = _norm(lines[0]) if lines else ""
                name_feature = " / ".join(lines[1:])
            else:
                name = _norm(ws.cell(row=r, column=cols["name"]).value)
                name_feature = ""
            if not code and not name:
                continue
            if _is_repeated_header(code, name):          # 分页重复表头
                out["checks"]["repeated_headers"] = out["checks"].get("repeated_headers", 0) + 1
                continue
            qty = _num(ws.cell(row=r, column=cols["qty"]).value) if "qty" in cols else None
            price = _num(ws.cell(row=r, column=cols["price"]).value) if "price" in cols else None
            amt = _num(ws.cell(row=r, column=cols["amount"]).value) if "amount" in cols else None
            # 小计/合计行（含「本页小计」「病害处理小计」「分部分项合计」等）：一律跳过，不参与求和
            if _is_subtotal(name):
                out["checks"].setdefault("subtotal_rows", []).append(
                    {"row": r, "name": name, "amount": amt})
                if ("分部分项" in name or name in ("合计", "总计")) and "total_row" not in out["checks"]:
                    out["checks"]["total_row"] = {
                        "row": r, "name": name, "amount": amt,
                        # 「分部分项合计」只对分部分项段，不含单价措施——口径必须带上，
                        # 否则会把单价措施并进分部分项求和（滨江西路 39,298.02）
                        "kind": sr.KIND_BOQ if "分部分项" in name else None}
                continue
            if not code:
                # 段标题行（如「三 单价措施项目」「二 分部分项工程」）：改段别，不产条目
                sec = sr.classify_section(name, kind_ex)
                if sec:
                    cur_section, cur_section_kind = name, sec
                elif name:
                    # 普通分部标题（如「病害处理」「路面工程」「车行道」）：只记定位，不改段别
                    cur_div = name
                continue
            # 表-08 型混合表：未进入措施段前一律按分部分项
            item_kind = cur_section_kind or (
                sr.KIND_BOQ if kind_ex == sr.KIND_BOQ_MIXED else kind_ex)
            item = {"code": code, "name": name,
                    "sheet": ws.title, "row": r,
                    "section": cur_section, "division": cur_div, "kind": item_kind,
                    "measure_kind": (sr.measure_kind_of(cur_section, ws.title)
                                     if item_kind in sr.MEASURE_KINDS else None),
                    "feature": (name_feature if split_feature else
                                (_norm(ws.cell(row=r, column=cols["feature"]).value)
                                 if "feature" in cols else "")),
                    "unit": _norm(ws.cell(row=r, column=cols["unit"]).value) if "unit" in cols else "",
                    "qty": qty, "price": price, "amount": amt}
            item["amount_calc"] = round(qty * price, 2) if (qty is not None and price is not None) else None
            item["amount_diff"] = (round(amt - item["amount_calc"], 2)
                                   if (amt is not None and item["amount_calc"] is not None) else None)
            item["code_ok"] = bool(CODE_OK.match(code))
            out["boq"].append(item)
        rec["n_rows"] = len([x for x in out["boq"]])
    if owns:
        wb.close()

    # ---- 三条硬校验 ----
    boq = out["boq"]
    bad_price = [x for x in boq if x["amount_diff"] is not None and abs(x["amount_diff"]) > TOL]
    bad_code = [x for x in boq if not x["code_ok"]]
    sum_amount = round(sum((x["amount"] or 0) for x in boq), 2)
    sum_by_kind = {}
    for x in boq:
        sum_by_kind[x["kind"]] = round(sum_by_kind.get(x["kind"], 0) + (x["amount"] or 0), 2)
    tr = out["checks"].get("total_row")
    total_ok = None
    if tr and tr.get("amount") is not None:
        # 合计行只与「同名段」求和对齐：分部分项合计 ≠ Σ(分部分项+单价措施)
        cmp_sum = sum_by_kind.get(tr["kind"], 0) if tr.get("kind") else sum_amount
        total_ok = abs(round(tr["amount"] - cmp_sum, 2)) <= TOL
        tr["compare_sum"] = cmp_sum
    out["checks"].update({
        "boq_rows": len(boq),
        "sum_amount": sum_amount,
        "sum_by_kind": sum_by_kind,
        "bad_price_rows": len(bad_price),
        "bad_price_sample": bad_price[:5],
        "bad_code_rows": len(bad_code),
        "bad_code_sample": bad_code[:5],
        "total_ok": total_ok,
        "collect_sheets": [k for k, v in out["sheets"].items() if v["type"] == "清单表"],
    })
    out["ok"] = (len(bad_price) == 0 and len(bad_code) == 0 and total_ok is not False)

    # ---- G2 大型文件三级策略 ----
    # 上游口径按「计价表张数」分档：≤3 全量逐行、4–15 先读汇总再对 Top-5 复核、>15 先出索引让用户确认范围。
    boq_sheets = [k for k, v in out["sheets"].items() if v.get("type_ex") in sr.BOQ_KINDS]
    n = len(boq_sheets)
    if n <= 3:
        scale = "small"
    elif n <= 15:
        scale = "medium"
    else:
        scale = "large"
    by_sheet = {}
    for x in out["boq"]:
        k = x.get("sheet")
        by_sheet[k] = by_sheet.get(k, 0.0) + float(x.get("amount") or 0)
    total_amt = sum(by_sheet.values()) or 1.0
    out["scale"] = scale
    out["scale_rule"] = "计价表 %d 张：≤3 小 / 4–15 中 / >15 大" % n
    out["scope_required"] = (scale == "large")
    out["sheet_index"] = [
        {"sheet": sn, "type_ex": out["sheets"][sn].get("type_ex"),
         "rows": out["sheets"][sn].get("n_rows"),
         "amount": round(by_sheet.get(sn, 0.0), 2),
         "ratio": round(by_sheet.get(sn, 0.0) / total_amt, 4) if sn in by_sheet else None}
        for sn in boq_sheets]
    return out
