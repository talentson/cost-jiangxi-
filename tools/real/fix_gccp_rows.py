# -*- coding: utf-8 -*-
"""gccp_xlsx：抽出吃「行列表」的纯函数（最小改动，不重写解析逻辑）。"""
p = r'tools\import_\gccp_xlsx.py'
s = open(p, encoding='utf-8-sig').read()

old_hm = '''def _header_map(ws) -> tuple[int, dict[str, int]]:
    """扫描前 8 行找表头，返回（数据起始行, 列名→列号）。"""
    rows = list(ws.iter_rows(min_row=1, max_row=min(8, ws.max_row), values_only=True))'''
new_hm = '''def rows_of_sheet(ws) -> list[tuple]:
    """worksheet → 行列表（纯数据，供 gbq-xls 等非 openpyxl 来源复用同一表头/分节逻辑）。"""
    return [tuple(r) for r in ws.iter_rows(values_only=True)]


def _header_map(ws) -> tuple[int, dict[str, int]]:
    """扫描前 8 行找表头，返回（数据起始行, 列名→列号）。"""
    return _header_map_rows(rows_of_sheet(ws))


def _header_map_rows(rows: list[tuple]) -> tuple[int, dict[str, int]]:
    """行列表版表头定位（两路共用：openpyxl worksheet / GBQ4 BIFF8 行）。"""
    rows = rows[:8]'''
assert old_hm in s
s = s.replace(old_hm, new_hm, 1)

old_rbt = '''def read_bill_table(ws) -> list[Section]:
    """读表-08 → Section 列表（分部行开新节，清单行挂 BillItem）。"""
    start, colmap = _header_map(ws)
    sections: list[Section] = []
    current = Section(name="（未分部）")
    sections.append(current)
    for row in ws.iter_rows(min_row=start + 1, values_only=True):'''
new_rbt = '''def read_bill_table(ws) -> list[Section]:
    """读表-08 → Section 列表（worksheet 入口，保持向后兼容）。"""
    return read_bill_rows(rows_of_sheet(ws))


def read_bill_rows(rows: list[tuple]) -> list[Section]:
    """读表-08 行列表 → Section 列表（分部行开新节，清单行挂 BillItem）。

    **唯一实现**：openpyxl worksheet 与 GBQ4 .xls（gbq_xls.to_rows）都走这里，
    两条链不许各写一份分节/编码判定。
    """
    start, colmap = _header_map_rows(rows)
    sections: list[Section] = []
    current = Section(name="（未分部）")
    sections.append(current)
    for row in rows[start:]:'''
assert old_rbt in s
s = s.replace(old_rbt, new_rbt, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('gccp_xlsx OK：rows_of_sheet / _header_map_rows / read_bill_rows 已加')
