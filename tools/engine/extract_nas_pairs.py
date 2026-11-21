# -*- coding: utf-8 -*-
"""从 NAS 计价书（LibreOffice 已转 xlsx）的表-09 抽取清单→定额配对。

pairs_from_book(path) -> list[tuple[str, str, str, Decimal]]
    含义：(清单编码, 定额编号, 定额名称, 含量)

清单编码与 Task 2（tools.import_.gccp_xlsx.CODE_RE）一致：
    - 9 位或 12 位数字
    - 补充清单如 04B001（\\d{2}[A-Z]\\d{3}）
定额编号：``[A-Z]{0,2}\\d{1,2}-\\d{1,3}``（恰好一条；
「1-25、1-26」这类多编号块不按单条收录）。

按表-09 行序继承最近一次「项目编码」。默认只读主表
「表-09 工程量清单综合单价分析表」，排除「不含风险」「招投标专用」
「表-09-1」等副本，避免同一对重复抽取。

含量使用 Decimal，禁止 float 累加。不读写 gld.sqlite / info_price.sqlite，
不重建 sjms_quota.sqlite。本抽取不产出审定件；2024 口径不得视为审定。
"""
from __future__ import annotations

import csv
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Iterable

import openpyxl

# 与 Task 2 导入器保持一致
BILL_CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
QUOTA_NO_RE = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")

_HEADER_LABELS = ("项目编码", "项目名称")
_SKIP_NAME_KEYS = (
    "风险费用",
    "小计",
    "未计价材料费",
    "清单项目综合单价",
    "人工单价",
    "材料费小计",
    "主要材料",
    "其他材料费",
    "造价员",
    "预算员",
    "编制日期",
)

PRIMARY_SHEET = "表-09 工程量清单综合单价分析表"
CSV_HEADER = ("清单编码", "定额编号", "定额名称", "含量")


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        # 避免二进制浮点直接喂给 Decimal；str() 对常见含量（0.001 等）已是十进制字面量
        return str(value).strip()
    if isinstance(value, Decimal):
        return format(value, "f")
    text = str(value).replace("\n", "").replace("\r", "").strip()
    return text


def _norm_label(text: str) -> str:
    return re.sub(r"\s+", "", _cell_text(text))


def _dec(value) -> Decimal:
    """容错转 Decimal：空 / — → 0；不经 float 累加。"""
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    text = _cell_text(value).replace(",", "").replace("，", "").replace("－", "-")
    if text in ("", "—", "-", "--", "/", "无"):
        return Decimal("0")
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal("0")


def _is_skip_name(name: str) -> bool:
    compact = _norm_label(name)
    if not compact:
        return True
    if compact in ("编码", "名称", "数量", "定额单位", "单位"):
        return True
    for key in _SKIP_NAME_KEYS:
        if key in compact or key in name:
            return True
    return False


def _is_primary_table09(title: str) -> bool:
    text = (title or "").strip()
    if text == PRIMARY_SHEET:
        return True
    compact = text.replace(" ", "")
    if compact.startswith("（招投标专用）") or compact.startswith("(招投标专用)"):
        return False
    if "不含风险" in compact:
        return False
    if "表-09-1" in compact or compact.startswith("表-09-1"):
        return False
    # 回退：各版本表名不统一（"表-09 工程量清单综合单价分析表"/"表-09 分部分项…综合单价分析表"），
    # 只要含「综合单价分析」且不是副本（不含风险/招投标专用/表-09-1 已在上面排除）就接受
    if "综合单价分析" in compact:
        return True
    return compact.startswith("表-09")


def _iter_table09_sheets(wb) -> Iterable:
    exact = [ws for ws in wb.worksheets if (ws.title or "").strip() == PRIMARY_SHEET]
    if exact:
        return exact
    return [ws for ws in wb.worksheets if _is_primary_table09(ws.title or "")]


def _update_header_cols(row: tuple, cols: dict[str, int]) -> None:
    labels: dict[str, int] = {}
    for idx, value in enumerate(row):
        lab = _norm_label(value)
        if lab in ("编码", "名称", "数量") and lab not in labels:
            labels[lab] = idx
        elif lab in ("定额单位", "单位") and "单位" not in labels:
            labels["单位"] = idx
    if "编码" in labels and "名称" in labels and "数量" in labels:
        cols["code"] = labels["编码"]
        cols["name"] = labels["名称"]
        cols["qty"] = labels["数量"]


def _bill_code_in_row(row: tuple) -> str | None:
    """若本行是「项目编码」标题行，返回该行上的清单编码。"""
    texts = [_cell_text(v) for v in row]
    norms = [_norm_label(v) for v in texts]
    if "项目编码" not in norms:
        # 也允许单元格写作「项目编码：xxxx」
        for raw in texts:
            lab = _norm_label(raw)
            if lab.startswith("项目编码"):
                rest = lab[len("项目编码"):].lstrip("：:")
                if BILL_CODE_RE.fullmatch(rest):
                    return rest
        return None
    for raw, lab in zip(texts, norms):
        if lab == "项目编码":
            continue
        if BILL_CODE_RE.fullmatch(lab) or BILL_CODE_RE.fullmatch(raw):
            return lab if BILL_CODE_RE.fullmatch(lab) else raw
    return None


def _pairs_from_sheet(ws) -> list[tuple[str, str, str, Decimal]]:
    pairs: list[tuple[str, str, str, Decimal]] = []
    current_bill = ""
    cols = {"code": 0, "name": 1, "qty": 3}
    for row in ws.iter_rows(values_only=True):
        if not row or not any(v is not None and _cell_text(v) for v in row):
            continue
        _update_header_cols(row, cols)
        bill = _bill_code_in_row(row)
        if bill:
            current_bill = bill
            continue
        if not current_bill:
            continue
        code_idx = cols["code"]
        if code_idx >= len(row):
            continue
        quota = _norm_label(row[code_idx]) if row[code_idx] is not None else _cell_text(row[code_idx])
        # 定额编号保持原文大小写（规范为大写字母前缀）
        quota_raw = _cell_text(row[code_idx])
        quota_key = _norm_label(quota_raw).upper()
        if not QUOTA_NO_RE.fullmatch(quota_key):
            continue
        name_idx = cols["name"]
        qty_idx = cols["qty"]
        name = _cell_text(row[name_idx]) if name_idx < len(row) else ""
        if _is_skip_name(name):
            continue
        qty = _dec(row[qty_idx] if qty_idx < len(row) else None)
        pairs.append((current_bill, quota_key, name, qty))
    return pairs


def pairs_from_fb11(ws) -> list[tuple[str, str, str, Decimal]]:
    """「附表-11 分部分项工程量清单与计价表（含子目）」布局：清单行 + 紧随其后的子目行。

    列位（实测 2013 投标书）：0 序号 / 1 编码 / 2 名称 / 3 项目特征 / 4 单位 / 5 工程量 / 6 综合单价 / 7 合价
    清单行：编码为 9/12 位数字或 04B001；子目行：编码为定额编号，0 列为空。
    """
    pairs: list[tuple[str, str, str, Decimal]] = []
    current_bill = ""
    for row in ws.iter_rows(values_only=True):
        if not row:
            continue
        code = _cell_text(row[1]) if len(row) > 1 else ""
        if not code:
            continue
        if BILL_CODE_RE.fullmatch(code):
            current_bill = code
            continue
        if not current_bill:
            continue
        quota = _norm_label(code).upper()
        if not QUOTA_NO_RE.fullmatch(quota):
            continue
        name = _cell_text(row[2]) if len(row) > 2 else ""
        if _is_skip_name(name):
            continue
        qty = _dec(row[5] if len(row) > 5 else None)
        pairs.append((current_bill, quota, name, qty))
    return pairs


def _iter_fb11_sheets(wb) -> Iterable:
    return [
        ws for ws in wb.worksheets
        if "分部分项工程量清单与计价表" in (ws.title or "").replace(" ", "") and "含子目" in (ws.title or "")
    ]


def pairs_with_feature_from_book(path: str) -> list[tuple[str, str, str, Decimal, str]]:
    """同 pairs_from_book，但保留清单的**项目特征原文**（供快速套定额/AI 辅助使用）。

    返回：(清单编码, 定额编号, 定额名称, 含量, 项目特征)
    特征优先取附表-11 的「项目特征」列；表-09 布局没有该列时为空串（不臆造）。
    """
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("计价书不存在：%s" % path)
    out: list[tuple[str, str, str, Decimal, str]] = []
    # 2026-11-19：不再按 (清单, 定额) 去重。源件里同一条定额挂两次是**正当做法**
    # （「刷防锈漆两遍」= 一遍的定额挂两次；「找平+保护层」= 找平层挂两次），
    # 去重会把两遍合成一遍，少算钱且不报错。已核：命中表页只有 1 张，
    # 不存在「含风险/不含风险」变体页被双读的风险（tools\real\probe_pair_duplicates.py）。
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in _iter_fb11_sheets(wb):
            current_bill, feature = "", ""
            for row in ws.iter_rows(values_only=True):
                if not row or len(row) < 6:
                    continue
                code = _cell_text(row[1])
                if not code:
                    continue
                if BILL_CODE_RE.fullmatch(code):
                    current_bill = code
                    feature = _cell_text(row[3]) if len(row) > 3 else ""
                    continue
                if not current_bill:
                    continue
                quota = _norm_label(code).upper()
                if not QUOTA_NO_RE.fullmatch(quota):
                    continue
                name = _cell_text(row[2]) if len(row) > 2 else ""
                if _is_skip_name(name):
                    continue
                out.append((current_bill, quota, name, _dec(row[5] if len(row) > 5 else None), feature))
    finally:
        wb.close()
    return out


def _sheet_variant(title: str) -> str:
    """把一个表页标题归成「变体签名」：去掉页码/序号后缀，保留变体关键词。

    表-09 是**按清单分页**的（nas 那本 48 页），所以不能只挑一张页；
    要区分的是「含风险 / 不含风险 / 招投标专用」这几种**整组变体**。
    """
    t = (title or "").strip()
    t = re.sub(r"[\s\-_]*[（(]?\s*\d{1,3}\s*[)）]?$", "", t)   # 去掉尾部页码
    t = re.sub(r"\s+", " ", t)
    return t


def _pick_variant_sheets(sheets: list) -> list:
    """按变体分组，选一组，返回该组**全部页**（不是一页）。

    优先级：含风险（且不含「不含风险」）> 不含风险 > 第一组。
    本件若只有一种变体，直接原样返回。
    """
    groups: dict[str, list] = {}
    for ws in sheets:
        groups.setdefault(_sheet_variant(ws.title or ""), []).append(ws)
    if len(groups) == 1:
        return sheets

    def prefer(sig: str) -> bool:
        return ("含风险" in sig) and ("不含风险" not in sig)

    for sig, group in groups.items():
        if prefer(sig):
            return group
    for sig, group in groups.items():
        if "不含风险" in sig:
            return group
    return next(iter(groups.values()))


def pairs_from_book(path: str) -> list[tuple[str, str, str, Decimal]]:
    """打开一本已转换的 NAS 计价书 xlsx，按表-09 顺序抽取配对。

    两种布局都支持：表-09 综合单价分析表；附表-11 分部分项…（含子目）。

    **重复的两种含义必须分开**（2026-11-19，外援定位 + Chief 立规）：
      页内重复  同一张表页里同编号出现两次＝「刷两遍」**必须保留**（本件 67 行）；
      跨页重复  含风险版与不含风险版各有一份＝**变体重复**，按变体整组选一组，不翻倍。
    判据两条并列：① 行数 67 ② 唯一 (清单,定额) 对 64；只验一条会被另一种错蒙过去。
    """
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("计价书不存在：%s" % path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        t09 = list(_iter_table09_sheets(wb))
        if t09:
            chosen = _pick_variant_sheets(t09)
            out: list[tuple[str, str, str, Decimal]] = []
            for ws in chosen:
                out.extend(_pairs_from_sheet(ws))       # 页内不去重
            return out
        fb11 = list(_iter_fb11_sheets(wb))
        if fb11:
            out = []
            for ws in _pick_variant_sheets(fb11):
                out.extend(pairs_from_fb11(ws))         # 页内不去重
            return out
        raise ValueError("工作簿里既没有表-09 综合单价分析表，也没有附表-11（含子目）：%s" % path)
    finally:
        wb.close()


BILL_NAME_LABELS = ("项目名称", "清单名称", "名称")


def _bill_header_in_row(row: tuple):
    """本行若是「项目编码」标题行，返回 (清单编码, 清单名称)；否则 None。

    清单名称取同行右侧的「项目名称」单元格——**原表原文**。
    评测不得用 std13 前 9 位名称替代：清单编码前 9 位不唯一对应标准项目名称
    （实测 010401006001 在原书里是「垫层」，std13 给的是「空斗墙」），
    取错源会把同一批配对的 Top1 从 45% 压到 2.5%（2026-11-17 实测）。
    """
    texts = [_cell_text(v) for v in row]
    norms = [_norm_label(v) for v in texts]
    if "项目编码" not in norms:
        return None
    code = ""
    for raw, lab in zip(texts, norms):
        if lab == "项目编码":
            continue
        if BILL_CODE_RE.fullmatch(lab) or BILL_CODE_RE.fullmatch(raw):
            code = lab if BILL_CODE_RE.fullmatch(lab) else raw
            break
    if not code:
        return None
    name = ""
    for idx, lab in enumerate(norms):
        if lab in BILL_NAME_LABELS and idx + 1 < len(texts):
            name = _cell_text(row[idx + 1])
            break
    return code, name


def pairs_with_billname_from_book(path: str) -> list[tuple[str, str, str, str, Decimal]]:
    """(清单编码, 清单名称, 定额编号, 定额名称, 含量)，名称取原表原文。

    与 pairs_from_book 同布局支持（表-09 / 附表-11），去重键仍为「清单编码+定额编号」。
    """
    if not path or not os.path.isfile(path):
        raise FileNotFoundError("计价书不存在：%s" % path)
    out: list[tuple[str, str, str, str, Decimal]] = []
    seen: set[tuple[str, str]] = set()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in _iter_table09_sheets(wb):
            cur_code, cur_name = "", ""
            cols = {"code": 0, "name": 1, "qty": 3}
            for row in ws.iter_rows(values_only=True):
                if not row or not any(v is not None and _cell_text(v) for v in row):
                    continue
                got = _bill_header_in_row(row)
                if got:
                    cur_code, cur_name = got
                    cols = {"code": 0, "name": 1, "qty": 3}
                    continue
                if not cur_code:
                    continue
                _update_header_cols(row, cols)
                ci = cols["code"]
                if ci >= len(row):
                    continue
                quota = _norm_label(_cell_text(row[ci])).upper()
                if not QUOTA_NO_RE.fullmatch(quota):
                    continue
                ni = cols["name"]
                qname = _cell_text(row[ni]) if ni < len(row) else ""
                if _is_skip_name(qname):
                    continue
                key = (cur_code, quota)
                if key in seen:
                    continue
                seen.add(key)
                qi = cols["qty"]
                out.append((cur_code, cur_name, quota, qname,
                            _dec(row[qi] if qi < len(row) else None)))
        if not out:
            for ws in _iter_fb11_sheets(wb):
                cur_code, cur_name = "", ""
                for row in ws.iter_rows(values_only=True):
                    if not row or len(row) < 3:
                        continue
                    code = _cell_text(row[1])
                    if not code:
                        continue
                    if BILL_CODE_RE.fullmatch(code):
                        cur_code, cur_name = code, _cell_text(row[2])
                        continue
                    if not cur_code:
                        continue
                    quota = _norm_label(code).upper()
                    if not QUOTA_NO_RE.fullmatch(quota):
                        continue
                    qname = _cell_text(row[2])
                    if _is_skip_name(qname):
                        continue
                    key = (cur_code, quota)
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append((cur_code, cur_name, quota, qname,
                                _dec(row[5] if len(row) > 5 else None)))
    finally:
        wb.close()
    return out


def write_bill_quota_map_nas_named(
    pairs: list[tuple[str, str, str, str, Decimal]],
    out_path: str,
) -> int:
    """写 6 列 CSV（含「清单名称」）：清单编码/清单名称/定额编号/定额名称/含量。"""
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(("清单编码", "清单名称", "定额编号", "定额名称", "含量"))
        for bill, bname, quota, qname, qty in pairs:
            writer.writerow((bill, bname, quota, qname, format(qty, "f")))
    return len(pairs)


def write_bill_quota_map_nas(
    pairs: list[tuple[str, str, str, Decimal]],
    out_path: str,
) -> int:
    """写入 out/bill_quota_map_nas.csv（UTF-8-SIG）。返回数据行数。"""
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_HEADER)
        for bill, quota, name, qty in pairs:
            writer.writerow((bill, quota, name, format(qty, "f")))
    return len(pairs)


def _default_sample(repo_root: str) -> str:
    lo = os.path.join(repo_root, "_tmp", "lo_out")
    preferred = os.path.join(lo, "建筑工程.xlsx")
    if os.path.isfile(preferred):
        return preferred
    if os.path.isdir(lo):
        for fn in sorted(os.listdir(lo)):
            if fn.lower().endswith(".xlsx") and not fn.startswith("~$"):
                return os.path.join(lo, fn)
    raise FileNotFoundError("未找到本地已转换样本：%s" % preferred)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(os.path.dirname(here))
    sample = _default_sample(repo)
    out = os.path.join(repo, "out", "bill_quota_map_nas.csv")
    pairs = pairs_from_book(sample)
    n = write_bill_quota_map_nas(pairs, out)
    print("sample=%s" % sample)
    print("pairs=%d" % n)
    print("out=%s" % out)
