# -*- coding: utf-8 -*-
"""Phase 0 单本语料扫描：报表族、专业块、明细行、金额、错误（只读）。

消费 Task 2 的只读适配器 `read_sheets.read_sheets_with_reader` / `cell_num` / `cell_text`，
对一本 `.xls/.xlsx/.xlsm` 产出统一 dict；`scan_dir` 递归扫目录，单本失败只记 `errors`，
**绝不抛异常**（Task 2 双读器失败会抛 `ValueError`，这里必须兜住，否则整轮扫描中断）。

口径（Phase 0 基线，Phase 1 再细化）：
  · `classify`：同时含「表-08」「表-09」→ 清单族；含 `(3)` / `工程预（结）算` / `取费`
    等取费表编号 → 取费表族；否则其他。清单族优先，避免"(3)"之类编号误判。
  · 明细表（spec §5.2）：
      - 清单族取 `表-09 工程量清单综合单价分析表` 的**定额行**（表名含 `不含`/`招投标`/
        `表-09-1` 的排除），用专用列位解析（见 `_parse_t09`）；`rows`/`t09_rows`/`priced`
        全部来自校验过的定额行，**不再**用 `表-08` 的清单行（12 位清单编码不是定额号）。
      - 取费表族取 `(3)工程预（结）算表`（该表 A1 单元格常写「表-01」），按表头关键字
        定位「编号/单位/数量/单价/合价」列；**无表头**的合成件退回默认列位
        (定额=1, 单位=3, 数量=4, 单价=5, 合价=7)。`rows` 每条都是 `Decimal` 或 `None`。
  · `priced`：只数「有数量(qty 非空) 且有金额(amount 非空)」的定额行；空价/占位行不算。
  · 汇总/取费表：清单族取 `表-04`，取费表族取 `(1)工程造价取费表`；金额取该行
    **最后一个可转数值**。
    多专业块（有 `blocks`）时 `t04_a` = 各块 `a` 之和（缺任一块 a → `None` + warning）；
    无块时 `t04_a` = 首个「直接工程费/分部分项」行的值。
    `t04_total` 只认全局标记（总造价/投标报价合计/总计，或以「工程造价合计」开头的标签）；
    块内「造价合计」（标签不以「工程」开头）只进 `blocks[*].total` 并**关闭该块**，其余
    「造价合计」行忽略。无全局合计行且各块都有合计 → `t04_total` = 各块合计之和；
    仍缺 → `None` + warning。
  · `blocks`：`〖…工程部分〗` / `【…】` 开一块，块内 `a`=首个直接工程费/分部分项，
    `total`=块内最后一个「造价合计」；无块标记的书 `blocks=[]`（不虚构专业块）。
    `blocks[*].a` 保持块级原值，供 Phase 1 L2 使用。
  · `t01_rows` / `t09_rows`：本族主明细表解析出的定额行数（Phase 0 口径：
    取费表族记 t01、清单族记 t09，另一族为 0）。
  · Phase 2 Task 1：表-01 顺行跟踪章标题（文本只在「项目名称」列且匹配
    `第.*章` 或含措施关键字），每条明细行带 `chapter` / `section`（`分部分项` /
    `技术措施` / `其他`）/ `name`。`t01_fenbu` / `t01_cuoshi` 及对应
    `_amount` 为表-01 分段计数与金额和（None 金额只跳过求和，仍计入行数）。
    `t01_rows` 仍等于全部明细行数（章标题行不算明细，不减）。
  · `warnings` 只记「未取到」类事实（缺表/缺总造价行），`errors` 只放读表/解析异常；
    `select` 排除 `errors` 非空的书，`warnings` 不影响筛选。

`name/mtime/size/compile_date` 是给下游 `select`（Task 4 / plan「Type consistency」）
的版本元数据；`compile_date` Phase 0 无统一可信来源，按「不猜」置 `None`（版本规则回落到
mtime/size），缺文件时 `mtime/size` 回落到 0.0/0，不伪造。
"""
from __future__ import annotations

import os
import re
from decimal import Decimal

from tools.qa.recon.read_sheets import cell_num, cell_text, read_sheets_with_reader

__all__ = ["classify", "scan_book", "scan_dir"]

# 取费表族表名特征（清单族判定优先，见 classify）
_FEE_MARKERS = ("(3)", "（3）", "(2)", "（2）", "(1)", "（1）", "工程预", "取费")

# 汇总/取费表：表-04 优先，其次取费表
# 明细表：取费表族优先 "(3)"，再泛匹配；清单族走专用 表-09 解析（见 _parse_t09）
_FEE_DETAIL_STRONG = ("(3)", "（3）")
_FEE_DETAIL_WEAK = ("工程预（结）算", "工程预(结)算", "预（结）算表", "预(结)算表",
                    "工程预算表", "工程结算表")

# 表-09 定额明细（列位固定，spec §5.2 / 锚书实测）：
#   排除 不含 / 招投标 / 表-09-1 的表；定额号正则；跳过风险/小计/页脚文字
_T09_EXCLUDE = ("不含", "招投标", "表-09-1")
_QUOTA_CODE_RE = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")
_T09_SKIP_PHRASES = ("风险费用", "人工单价", "未计价材料费", "材料费小计", "清单项目综合单价")

# 表头关键字 → 列类别
_KW_CODE = ("定额", "编号", "编码")
_KW_NAME = ("项目名称",)          # 只认「项目名称」：避开页眉「工程名称：…」
_KW_UNIT = ("计量单位", "单位")
_KW_QTY = ("工程量", "数量")
_KW_PRICE = ("综合单价", "单价")
_KW_AMOUNT_STRONG = ("合价", "总价")
_KW_AMOUNT_WEAK = ("金额",)
# 无表头合成件的默认列位（与 tests/_recon_fixtures.py 造的 (3) 表一致）
# name 默认列位用真实表-01 的 col3；有表头时按「项目名称」定位，不动默认值。
_DEFAULT_COLS = {"code": 1, "name": 3, "unit": 3, "qty": 4, "price": 5, "amount": 7}
_HEADER_SCAN_ROWS = 10

# Phase 2 Task 1：表-01 章标题分段。
# 章标题行 = 除「项目名称」列外没有其它文本列的行（金额数字不算文本），且章名匹配
# 「第…章」或含措施关键字。措施关键字同时用于 section 判定。
_CHAPTER_RE = re.compile(r"第.*章")
_CUOSHI_HINTS = ("垂直运输", "脚手架", "模板", "超高", "大型机械",
                 "施工排水", "降水", "措施")
_SECTION_FENBU = "分部分项"
_SECTION_CUOSHI = "技术措施"
_SECTION_OTHER = "其他"

# 「明细行」的 code 列若是这些词，说明是表头/小计/合计行，不是定额行
_SKIP_WORDS = ("定额", "编号", "编码", "序号", "号", "序", "名称", "单位", "数量",
               "单价", "合价", "总价", "金额", "工资", "小计", "合计", "总计", "费用")

_A_LABELS = ("直接工程费", "分部分项")
# 块内「造价合计」（标签不以「工程」开头）= 块合计；命中后关闭该块
_BLOCK_TOTAL_LABELS = ("造价合计",)
# 全局合计标记：这些行写整本 t04_total；另「以工程造价合计开头」按标签前缀单独判
_GLOBAL_TOTAL_LABELS = ("总造价", "投标报价合计", "总计")
_GLOBAL_PREFIX = "工程造价合计"
_BLOCK_RE = re.compile(r"[〖【](.+?)[〗】]")

_SCAN_EXTS = (".xls", ".xlsx", ".xlsm")


# ---------------------------------------------------------------- 报表族
def classify(sheet_names: list[str]) -> str:
    """按表名前缀分族：清单族 / 取费表族 / 其他。清单族优先。"""
    names = [str(n) for n in sheet_names]
    if any("表-08" in n for n in names) and any("表-09" in n for n in names):
        return "清单族"
    for n in names:
        if any(m in n for m in _FEE_MARKERS):
            return "取费表族"
    return "其他"


# ---------------------------------------------------------------- 单元格工具
def _at(row, idx):
    """越界/缺列返回 ""，保证任意宽度的行都不会 IndexError。"""
    if idx is None or idx < 0 or idx >= len(row):
        return ""
    return row[idx]


def _last_num(row):
    """每行最后一个可转数值（Decimal）；没有则 None。"""
    for v in reversed(row):
        n = cell_num(v)
        if n is not None:
            return n
    return None


def _row_label(row) -> str:
    """整行文本拼成一个标签，供关键字/块标记匹配。"""
    return " ".join(cell_text(v) for v in row)


# ---------------------------------------------------------------- 找表
def _find_summary(sheets):
    """清单族 → 表-04；取费表族 → (1)工程造价取费表 / 任意含「取费」的表。"""
    for s in sheets:
        if str(s["name"]).startswith("表-04"):
            return s
    for s in sheets:
        n = str(s["name"])
        if "取费" in n or n.startswith("(1)") or n.startswith("（1）") or "工程造价取费表" in n:
            return s
    return None


def _find_detail(sheets, family):
    """取费表族主明细表 `(3)工程预（结）算表`。

    清单族**不走这里**（spec §5.2）：它的定额行由 `_is_t09_sheet` / `_parse_t09` 单独处理，
    绝不能用 `表-08` 的清单行（12 位清单编码）冒充定额号。
    """
    if family != "取费表族":
        return None
    for markers in (_FEE_DETAIL_STRONG, _FEE_DETAIL_WEAK):
        for s in sheets:
            if any(m in str(s["name"]) for m in markers):
                return s
    return None


def _is_t09_sheet(name) -> bool:
    """表-09 定额明细表：排除「不含风险」「招投标专用」「表-09-1 技术措施」副本。"""
    n = str(name)
    return "表-09" in n and not any(x in n for x in _T09_EXCLUDE)


# ---------------------------------------------------------------- 明细表
def _header_map(rows):
    """扫前若干行找表头，返回 {code,unit,qty,price,amount} 列号。

    「合价/总价」优先于「金额」作为合价列（表-08 的「金额（元）」是跨列的组表头，
    真正的合价在「合价」列）。完全没有表头关键字时退回 `_DEFAULT_COLS`。
    """
    hits = {k: [] for k in ("code", "name", "unit", "qty", "price",
                            "amount_strong", "amount_weak")}
    for row in rows[:_HEADER_SCAN_ROWS]:
        for c, v in enumerate(row):
            t = cell_text(v)
            # 列名都是短标签；跳过空串与长文本（表名/工程名称/标段/页脚），
            # 否则「分部分项工程量清单与计价表」里的「工程量」会把数量列误判到第 0 列。
            if not t or len(t) > 8:
                continue
            if any(k in t for k in _KW_CODE):
                hits["code"].append(c)
            if any(k in t for k in _KW_NAME):
                hits["name"].append(c)
            if any(k in t for k in _KW_UNIT):
                hits["unit"].append(c)
            if any(k in t for k in _KW_QTY):
                hits["qty"].append(c)
            if any(k in t for k in _KW_PRICE):
                hits["price"].append(c)
            if any(k in t for k in _KW_AMOUNT_STRONG):
                hits["amount_strong"].append(c)
            if any(k in t for k in _KW_AMOUNT_WEAK):
                hits["amount_weak"].append(c)

    def first(key):
        return hits[key][0] if hits[key] else None

    amount = first("amount_strong")
    if amount is None:
        amount = first("amount_weak")
    colmap = {
        "code": first("code"),
        "name": first("name"),
        "unit": first("unit"),
        "qty": first("qty"),
        "price": first("price"),
        "amount": amount,
    }
    if all(v is None for v in colmap.values()):
        return dict(_DEFAULT_COLS)
    for key, default in _DEFAULT_COLS.items():
        if colmap[key] is None:
            colmap[key] = default
    return colmap


def _is_headerish(code_text: str) -> bool:
    t = code_text.strip()
    if not t:
        return True
    return any(w in t for w in _SKIP_WORDS)


# ---------------------------------------------------------------- 表-01 章 / 分段（Phase 2 Task 1）
def _section_for_chapter(chapter: str) -> str:
    """章名含措施关键字 → 技术措施；其余（含空章）→ 分部分项。"""
    if any(k in (chapter or "") for k in _CUOSHI_HINTS):
        return _SECTION_CUOSHI
    return _SECTION_FENBU


def _is_chapter_row(row, name_col: int) -> bool:
    """章标题行：文本只出现在「项目名称」列（金额数字不算文本），且章名匹配规则。"""
    chapter = cell_text(_at(row, name_col)).strip()
    if not chapter:
        return False
    if not (_CHAPTER_RE.search(chapter)
            or any(k in chapter for k in _CUOSHI_HINTS)):
        return False
    for c, value in enumerate(row):
        if c == name_col:
            continue
        text = cell_text(value)
        if not text:
            continue
        if cell_num(value) is not None:     # 金额/数量数字：不算文本
            continue
        return False
    return True


def _parse_rows(rows):
    """明细表 → `rows` 列表（Decimal 金额 / None）。

    Phase 2 Task 1：顺行跟踪章标题，给每条明细加 `chapter` / `section` / `name`。
    章标题行本身不是明细行（与表头/小计一样跳过），但会更新「当前章」供后续行继承。
    """
    colmap = _header_map(rows)
    name_col = colmap.get("name")
    items = []
    chapter = ""
    for row in rows:
        if name_col is not None and _is_chapter_row(row, name_col):
            chapter = cell_text(_at(row, name_col)).strip()
            continue
        code = cell_text(_at(row, colmap["code"]))
        if _is_headerish(code):
            continue
        items.append({
            "code": code,
            "name": "" if name_col is None else cell_text(_at(row, name_col)),
            "unit": cell_text(_at(row, colmap["unit"])),
            "qty": cell_num(_at(row, colmap["qty"])),
            "price": cell_num(_at(row, colmap["price"])),
            "amount": cell_num(_at(row, colmap["amount"])),
            "chapter": chapter,
            "section": _section_for_chapter(chapter),
        })
    return items


def _parse_t09(rows):
    """表-09 定额明细**专用**解析（列位固定，不用通用表头推断）。

    锚书实测列位（0-based）：
      col0 定额号 | col1 名称 | col2 定额单位 | col3 数量
      col5 人工单价 | col6 材料单价 | col7 机械单价 | col8 管理费和利润单价
      col9 人工合价 | col11 材料合价 | col12 机械合价 | col13 管理利润合价
    L1 amount = 人工+材料+机械（**不含**管理费和利润）：
      三个单价齐全 → `qty × (col5+col6+col7)`；否则 `col9+col11+col12`。
    price = `amount / qty`（qty>0）；否则 `col5+col6+col7+col8`。
    只认 col0 匹配 `_QUOTA_CODE_RE` 的定额行；风险/小计/清单综合单价/页脚文字一律跳过。
    """
    items = []
    for row in rows:
        code = cell_text(_at(row, 0)).strip()
        if not _QUOTA_CODE_RE.match(code):
            continue
        label = _row_label(row)
        if any(p in label for p in _T09_SKIP_PHRASES):
            continue

        unit = cell_text(_at(row, 2))
        qty = cell_num(_at(row, 3))
        p5, p6, p7, p8 = (cell_num(_at(row, c)) for c in (5, 6, 7, 8))
        h9, h11, h12 = (cell_num(_at(row, c)) for c in (9, 11, 12))

        # L1 金额：人工+材料+机械，绝不含 col8/col13 的管理费和利润
        if qty is not None and p5 is not None and p6 is not None and p7 is not None:
            amount = qty * (p5 + p6 + p7)
        else:
            parts = [x for x in (h9, h11, h12) if x is not None]
            amount = sum(parts, Decimal(0)) if parts else None

        if amount is not None and qty is not None and qty > 0:
            price = amount / qty
        else:
            ups = [x for x in (p5, p6, p7, p8) if x is not None]
            price = sum(ups, Decimal(0)) if ups else None

        items.append({
            "code": code,
            "name": cell_text(_at(row, 1)),
            "unit": unit,
            "qty": qty,
            "price": price,
            "amount": amount,
            "chapter": "",                 # 清单族表-09 无章标题概念
            "section": _SECTION_FENBU,     # 默认分部分项，不参与 t01_* 计数
        })
    return items


# ---------------------------------------------------------------- 汇总/取费表
def _parse_summary(rows):
    """汇总表 → `(blocks, t04_a, t04_total, warnings)`。金额取每行最后一个可转数值。

    Critical 2：多块书 `t04_a` = 各块 `a` 之和（缺任一块 a → `None` + warning）；
                `blocks[*].a` 保持块级原值供 Phase 1 L2。
    Fix round 2（Important 2 精确规则）：
      ① 块**开着**且标签含「造价合计」且不以「工程」开头 → 该块合计，随即 `cur = None`
         关闭块，后面的行不能再覆盖它；
      ② 全局标记（总造价/投标报价合计/总计）或以「工程造价合计」开头的标签
         → `total_last = num`，与块是否已关闭无关；
      ③ 其余「造价合计」行 → 忽略。
      ④ 无全局行且各块都有合计 → 整本 = 各块合计之和；否则 `None` + warning。
    """
    blocks = []
    cur = None
    a_first = None
    total_last = None
    warns = []

    for row in rows:
        label = _row_label(row)
        num = _last_num(row)
        s = label.strip()
        m = _BLOCK_RE.search(label)
        if m:
            cur = {"name": m.group(1).strip(), "a": None, "total": None}
            blocks.append(cur)
            continue

        # A：块内/全局都记 a_first（无块书用），并写当前块的 a
        if any(k in label for k in _A_LABELS):
            if a_first is None:
                a_first = num
            if cur is not None and cur["a"] is None:
                cur["a"] = num

        # 合计：块合计（关闭块）/ 全局合计 / 忽略，三选一
        is_block_total = (
            cur is not None
            and any(k in label for k in _BLOCK_TOTAL_LABELS)
            and not s.startswith("工程")
        )
        is_global = (
            any(k in label for k in _GLOBAL_TOTAL_LABELS)
            or s.startswith(_GLOBAL_PREFIX)
        )
        if is_block_total:
            cur["total"] = num
            cur = None            # 关闭块：末块之后的全局行不会再覆盖它
        elif is_global:
            total_last = num
        # 其余「造价合计」行按规则 ③ 忽略

    # Critical 2：多块书用「各块 a 之和」作为整本 A
    if blocks:
        a_values = [b["a"] for b in blocks]
        a = sum(a_values, Decimal(0)) if all(v is not None for v in a_values) else None
    else:
        a = a_first
    if a is None:
        warns.append("汇总表未取到直接工程费/分部分项行（多块需各块齐全）")

    # Important 2：无全局合计行时，各块合计齐全才求和，否则 None + warning
    if total_last is None and blocks:
        totals = [b["total"] for b in blocks]
        if all(v is not None for v in totals):
            total_last = sum(totals, Decimal(0))
    if total_last is None:
        warns.append("汇总表未取到全局总造价行且块合计不全")

    return blocks, a, total_last, warns


# ---------------------------------------------------------------- 分析（纯函数）
def _analyze(sheets):
    """把 sheets 归约成 scan_book 的业务字段（不含 path/reader/元数据）。"""
    family = classify([str(s["name"]) for s in sheets])
    out = {
        "family": family,
        "blocks": [],
        "t01_rows": 0,
        "t01_fenbu": 0,
        "t01_fenbu_amount": Decimal(0),
        "t01_cuoshi": 0,
        "t01_cuoshi_amount": Decimal(0),
        "t09_rows": 0,
        "rows": [],
        "t04_a": None,
        "t04_total": None,
        "priced": 0,
        "warnings": [],
    }

    summary = _find_summary(sheets)
    if summary is None:
        out["warnings"].append("未找到汇总/取费表（表-04/取费表）")
    else:
        blocks, a, total, warns = _parse_summary(summary.get("rows", []))
        out["blocks"] = blocks
        out["t04_a"] = a
        out["t04_total"] = total
        out["warnings"].extend(warns)

    # 明细行：清单族只认 表-09 定额行（spec §5.2），取费表族认 (3) 表，其他族无明细
    items = []
    if family == "清单族":
        t09 = [s for s in sheets if _is_t09_sheet(s["name"])]
        if not t09:
            out["warnings"].append("未找到有效的表-09（定额明细）")
        for s in t09:
            items.extend(_parse_t09(s.get("rows", [])))
        out["t09_rows"] = len(items)
    elif family == "取费表族":
        detail = _find_detail(sheets, family)
        if detail is None:
            out["warnings"].append("未找到明细表")
        else:
            items = _parse_rows(detail.get("rows", []))
        out["t01_rows"] = len(items)
        # Phase 2 Task 1：表-01 分段计数/金额（None 金额只跳过求和，仍计入行数）
        fenbu = [it for it in items if it.get("section") == _SECTION_FENBU]
        cuoshi = [it for it in items if it.get("section") == _SECTION_CUOSHI]
        out["t01_fenbu"] = len(fenbu)
        out["t01_cuoshi"] = len(cuoshi)
        out["t01_fenbu_amount"] = sum(
            (it["amount"] for it in fenbu if it.get("amount") is not None), Decimal(0))
        out["t01_cuoshi_amount"] = sum(
            (it["amount"] for it in cuoshi if it.get("amount") is not None), Decimal(0))
    else:
        out["warnings"].append("未找到明细表")

    out["rows"] = items
    out["priced"] = sum(
        1 for it in items if it["qty"] is not None and it["amount"] is not None
    )
    return out


# ---------------------------------------------------------------- 对外入口
def scan_book(path: str) -> dict:
    """扫一本；读表/解析异常一律收进 `errors`，返回值恒定、不抛。"""
    path = os.fspath(path)
    result = {
        "path": path,
        "name": os.path.splitext(os.path.basename(path))[0],
        "family": "其他",
        "blocks": [],
        "t01_rows": 0,
        "t01_fenbu": 0,
        "t01_fenbu_amount": Decimal(0),
        "t01_cuoshi": 0,
        "t01_cuoshi_amount": Decimal(0),
        "t09_rows": 0,
        "rows": [],
        "t04_a": None,
        "t04_total": None,
        "priced": 0,
        "errors": [],
        "warnings": [],
        "reader": None,
        "mtime": 0.0,
        "size": 0,
        "compile_date": None,
    }
    # 版本元数据（缺文件时回落 0.0/0，不伪造，不让 os.stat 异常冒出去）
    try:
        st = os.stat(path)
        result["mtime"] = st.st_mtime
        result["size"] = st.st_size
    except Exception:
        pass

    # Task 2 的双读器失败会抛 ValueError；这里必须兜住，否则 scan_dir 整轮崩
    try:
        sheets, reader = read_sheets_with_reader(path)
    except Exception as exc:
        result["errors"].append(str(exc))
        return result
    result["reader"] = reader

    try:
        result.update(_analyze(sheets))
    except Exception as exc:
        result["errors"].append("解析失败：%s: %s" % (type(exc).__name__, exc))
    return result


def scan_dir(root: str) -> list[dict]:
    """递归扫 root 下的 .xls/.xlsx/.xlsm；路径排序保证两跑结果可复现。

    跳过 Excel 锁文件 `~$*`。单本失败由 `scan_book` 收进 `errors`，不中断整轮。
    """
    root = os.fspath(root)
    books = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            if fn.startswith("~$"):
                continue
            if os.path.splitext(fn)[1].lower() not in _SCAN_EXTS:
                continue
            books.append(scan_book(os.path.join(dirpath, fn)))
    return books
