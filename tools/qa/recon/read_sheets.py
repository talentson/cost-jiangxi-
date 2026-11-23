# -*- coding: utf-8 -*-
"""统一表格读取适配器：`.xls` 走 xlrd，`.xlsx/.xlsm` 走 openpyxl（只读，不改写工作簿）。

产出统一结构：
    read_sheets(path) -> list[{"name": str, "rows": list[list[object]]}]
    cell_text(v) -> str
    cell_num(v) -> Decimal | None

口径：
  · 单元格值保留原类型（文本 str / 数字 int,float / 布尔），**缺格补 ""**，保证 rows 是矩形；
  · 日期单元格转 ISO 字符串 `YYYY-MM-DD`（xlrd 的 Excel 序列号、openpyxl 的 datetime 都一样），
    绝不能把日期当数字读出去；
  · 金额字符串（`'355564.14'`）由 `cell_num` 转 Decimal——GBQ 导出件里表-04 末尾
    「投标报价合计=一+二+三+四+五」那一行、金额(元)列就是**字符串**单元格，下游必须能转。

GBQ 老格式回落（R7）：GBQ4 导出的 `.xls` 不合规（尾部未按 512 对齐、缺 DIMENSIONS），
xlrd 能打开但每张表读出 0 行。此时回落 `tools.import_.gbq_xls.read_workbook`（纯标准库
自解析 BIFF8），把它的 `{"sheets":[{"name","cells"}]}` 适配成同样的 list[dict]。
产品路径 `tools.import_.gbq_xls` 本模块**只读不改**。
"""
from __future__ import annotations

import datetime
import math
import os
from decimal import Decimal, InvalidOperation

__all__ = ["read_sheets", "read_sheets_with_reader", "cell_text", "cell_num"]

# 不是金额的占位符（其余非数字串在 Decimal 解析时自然落到 None）
_NULL_TEXTS = frozenset({"", "—", "-", "--", "/", "无"})

# 千分位分隔符：半角逗号与全角逗号
_COMMAS = (",", "，")


# ---------------------------------------------------------------- 读取入口
def read_sheets(path: str) -> list[dict]:
    """读一个工作簿，返回 `[{"name", "rows"}]`（rows 是矩形）。"""
    sheets, _reader = read_sheets_with_reader(path)
    return sheets


def read_sheets_with_reader(path: str) -> tuple[list[dict], str]:
    """同 `read_sheets`，但一并给出实际使用的读取器：`xlrd` / `openpyxl` / `gbq_xls`。

    扫描结果要记 `reader`（R7），所以这里把「用了哪条路」显式返回，避免调用方
    再去猜一遍回落逻辑。
    """
    path = os.fspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError("表格文件不存在：%s" % path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xls":
        return _read_xls(path)
    if ext in (".xlsx", ".xlsm"):
        return _read_xlsx(path), "openpyxl"
    raise ValueError("不认识的表格扩展名：%s（只支持 .xls/.xlsx/.xlsm）" % ext)


# ---------------------------------------------------------------- .xls
def _read_xls(path: str) -> tuple[list[dict], str]:
    """`.xls`：先 xlrd；读不出内容（GBQ 老格式）回落 gbq_xls。

    两条路都读不出来时**必须报错**：静默返回「表名齐全、行全空」会被下游（Task 3 的
    `scan_book`）记成「一本没有数据的书」，而不是「一本读不出来的书」——那是两种不同的
    结论，不能混。故回落失败一律抛错，并把两侧原因都写进消息。
    """
    try:
        sheets, n_cells = _read_xls_xlrd(path)
    except Exception as xlrd_exc:
        # xlrd 直接抛异常（打不开 / 格式不认识）→ 回落纯标准库解析器
        try:
            return _read_xls_gbq(path), "gbq_xls"
        except Exception as gbq_exc:
            raise ValueError(
                "xlrd 读 .xls 失败（%s: %s），回落 gbq_xls 也失败（%s: %s）"
                % (type(xlrd_exc).__name__, xlrd_exc, type(gbq_exc).__name__, gbq_exc)
            ) from gbq_exc
    if n_cells:
        return sheets, "xlrd"
    # xlrd 打开了却读不出任何单元格：GBQ 导出件不合规，改走纯标准库解析器
    try:
        return _read_xls_gbq(path), "gbq_xls"
    except Exception as gbq_exc:
        raise ValueError(
            "xlrd 读出 0 个非空单元格（文件可能不合规），回落 gbq_xls 失败（%s: %s）"
            % (type(gbq_exc).__name__, gbq_exc)
        ) from gbq_exc


def _read_xls_xlrd(path: str) -> tuple[list[dict], int]:
    """xlrd 读 `.xls`。返回 (sheets, 非空单元格数)。"""
    import xlrd

    book = xlrd.open_workbook(path, on_demand=True)
    out: list[dict] = []
    n_cells = 0
    try:
        for idx in range(book.nsheets()):
            sheet = book.sheet_by_index(idx)
            rows: list[list[object]] = []
            for r in range(sheet.nrows):
                row: list[object] = []
                for c in range(sheet.ncols):
                    value = _xlrd_cell(book, sheet, r, c)
                    if value not in ("", None):
                        n_cells += 1
                    row.append(value)
                rows.append(row)
            out.append({"name": str(sheet.name), "rows": rows})
    finally:
        try:
            book.release_resources()
        except Exception:
            pass
    return out, n_cells


def _xlrd_cell(book, sheet, r: int, c: int):
    """按 `ctype` 取单元格值；日期转 ISO 字符串。"""
    import xlrd

    ctype = sheet.cell_type(r, c)
    if ctype == xlrd.XL_CELL_EMPTY:
        return ""
    value = sheet.cell_value(r, c)
    if ctype == xlrd.XL_CELL_DATE:
        return _excel_date(book, value)
    if ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(value, "")
    if ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(value)
    return value


def _excel_date(book, serial) -> str:
    """Excel 序列号 -> `YYYY-MM-DD`（拿不准就退回原值，不猜）。"""
    import xlrd

    try:
        stamp = xlrd.xldate_as_datetime(serial, book.datemode)
    except Exception:
        return str(serial)
    return stamp.date().isoformat()


def _read_xls_gbq(path: str) -> list[dict]:
    """回落：产品侧纯标准库 BIFF8 解析器（`tools.import_.gbq_xls`），适配成同一结构。"""
    from tools.import_ import gbq_xls

    book = gbq_xls.read_workbook(path)
    out: list[dict] = []
    for sheet in book.get("sheets", []):
        rows, _n_rows, _n_cols = gbq_xls.to_rows(sheet.get("cells", {}))
        out.append({"name": str(sheet.get("name", "")), "rows": rows})
    return out


# ---------------------------------------------------------------- .xlsx/.xlsm
def _read_xlsx(path: str) -> list[dict]:
    """openpyxl 读 `.xlsx/.xlsm`（data_only=True 取公式缓存值，read_only=True 省内存）。"""
    import openpyxl

    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out: list[dict] = []
    try:
        for sheet in book.worksheets:
            rows: list[list[object]] = []
            for raw in sheet.iter_rows(values_only=True):
                rows.append([_normalize(v) for v in raw])
            out.append({"name": str(sheet.title), "rows": _rect(rows)})
    finally:
        try:
            book.close()
        except Exception:
            pass
    return out


def _normalize(value):
    """openpyxl 单元格值归一：空 -> ""，日期 -> ISO 字符串，其余原样。"""
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _rect(rows: list[list[object]]) -> list[list[object]]:
    """把所有行补齐到同一宽度（缺格补 ""）。"""
    width = max((len(r) for r in rows), default=0)
    return [list(r) + [""] * (width - len(r)) for r in rows]


# ---------------------------------------------------------------- 单元格取值
def cell_text(v) -> str:
    """单元格 -> 文本。空 -> ""；文本去首尾空白；数字整数值不带 `.0`；日期 -> ISO。"""
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def cell_num(v) -> Decimal | None:
    """单元格 -> Decimal；不是金额就 None。

    字符串金额（`'355564.14'`、`'1,234.50'`）能转；`""`/`—`/`-`/`--`/`/`/`无` 给 None；
    解析不了给 None（**不猜数**）。
    """
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, Decimal):
        # 非有限值（NaN/Infinity）不是金额
        return v if v.is_finite() else None
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return Decimal(str(v))
    text = str(v).strip()
    if text in _NULL_TEXTS:
        return None
    for comma in _COMMAS:
        text = text.replace(comma, "")
    if text in _NULL_TEXTS:
        return None
    try:
        num = Decimal(text)
    except (InvalidOperation, ValueError, ArithmeticError):
        return None
    if not num.is_finite():
        return None
    return num
