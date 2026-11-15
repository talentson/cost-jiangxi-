# -*- coding: utf-8 -*-
"""广联达 xlsx 报表 → 工程模型。

当前支持：
  - 表-08 分部分项工程和单价措施项目清单与计价表
    * 表头可能两行（"金额（元）" 下分 综合单价 / 综合合价），按列名扫描定位
    * 分部行（无项目编码、有名称/小计）→ 新建 Section，不计入清单
    * 空金额 / "—" → Decimal 0

口径：金额一律 Decimal；清单数量与单价按原表读取，不做单位换算。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

import openpyxl

from tools.model.project import BillItem, Project, Section, Unit

# 清单编码：9 位/12 位数字，或补充清单（如 04B001）
CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
HEADER_KEYS = ("项目编码", "项目名称", "计量单位", "工程量", "综合单价", "综合合价")


def _dec(value) -> Decimal:
    """容错转 Decimal：空 / — / 全角符号 → 0；带千分位去掉。"""
    if value is None:
        return Decimal("0")
    text = str(value).strip().replace(",", "").replace("，", "").replace("－", "-")
    if text in ("", "—", "-", "/", "无"):
        return Decimal("0")
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal("0")


def _cell(row: tuple, idx: int | None) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).strip()


def _find_bill_sheet(wb):
    for ws in wb.worksheets:
        if ws.title.replace(" ", "").startswith("表-08"):
            return ws
    return None


def _header_map(ws) -> tuple[int, dict[str, int]]:
    """扫描前 8 行找表头，返回（数据起始行, 列名→列号）。"""
    rows = list(ws.iter_rows(min_row=1, max_row=min(8, ws.max_row), values_only=True))
    header_row = None
    for i, row in enumerate(rows):
        texts = ["" if v is None else str(v) for v in row]
        if "项目编码" in texts and "项目名称" in texts:
            header_row = i
            break
    if header_row is None:
        raise ValueError("表-08 未找到表头（项目编码/项目名称）")
    colmap: dict[str, int] = {}
    # 表头可能跨两行：金额（元）下挂 综合单价 / 综合合价
    for r in rows[header_row: header_row + 2]:
        for idx, value in enumerate(r):
            if value is None:
                continue
            name = str(value).replace("\n", "").replace(" ", "").strip()
            for key in HEADER_KEYS:
                if name == key and key not in colmap:
                    colmap[key] = idx
    return header_row + 1, colmap


def read_bill_table(ws) -> list[Section]:
    """读表-08 → Section 列表（分部行开新节，清单行挂 BillItem）。"""
    start, colmap = _header_map(ws)
    sections: list[Section] = []
    current = Section(name="（未分部）")
    sections.append(current)
    for row in ws.iter_rows(min_row=start + 1, values_only=True):
        code = _cell(row, colmap.get("项目编码"))
        name = _cell(row, colmap.get("项目名称"))
        if CODE_RE.match(code):
            bill = BillItem(
                code=code,
                name=name,
                feature=_cell(row, colmap.get("项目特征描述")),
                unit=_cell(row, colmap.get("计量单位")),
                qty=_dec(_cell(row, colmap.get("工程量"))),
                price=_dec(_cell(row, colmap.get("综合单价"))),
                amount=_dec(_cell(row, colmap.get("综合合价"))),
            )
            current.bills.append(bill)
        elif name and not code:
            current = Section(name=name)
            sections.append(current)
    return [s for s in sections if s.bills]


def load_workbook_project(path: str) -> Project:
    """打开一个广联达报表工作簿 → Project（单单位工程）。"""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        ws = _find_bill_sheet(wb)
        if ws is None:
            raise ValueError(f"工作簿里没有表-08：{path}")
        sections = read_bill_table(ws)
        project_name = ""
        for row in ws.iter_rows(min_row=1, max_row=min(6, ws.max_row), values_only=True):
            for value in row:
                text = "" if value is None else str(value)
                if "工程名称" in text:
                    project_name = text.split("：")[-1].split(":")[-1].strip()
                    break
            if project_name:
                break
        unit = Unit(name=ws.title, sections=sections)
        return Project(name=project_name or ws.title, units=[unit])
    finally:
        wb.close()
