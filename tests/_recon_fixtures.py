# -*- coding: utf-8 -*-
"""Phase 0 对账测试辅助：用 openpyxl 造合成 `.xlsx`（不含任何业务逻辑）。

`make_xlsx(tmp_path, name, rows_by_sheet)` 供 Task 3 / Task 7 复用，避免复制夹具
（plan v1 里两份重复的 helper，已统一到本文件；见 phase0 progress R4）。

约定：
  · `rows_by_sheet` 是 `{表名: [行, ...]}`，按插入顺序建表、逐行 `append`；
  · 返回合成文件的路径字符串（`str(path)`），与 `scan_book(path)` 入参一致；
  · 只做「造表」，不做分类、金额、断言等任何业务判断。
"""
from __future__ import annotations


def make_xlsx(tmp_path, name, rows_by_sheet):
    """用 openpyxl 建工作簿，逐表 append 行，返回 `str(path)`。"""
    import openpyxl

    path = tmp_path / name
    book = openpyxl.Workbook()
    default = book.active
    for idx, (sheet_name, rows) in enumerate(rows_by_sheet.items()):
        # 复用默认表做第一张，避免出现 0 张表的空工作簿（openpyxl 不允许）
        sheet = default if idx == 0 else book.create_sheet(title=sheet_name)
        if idx == 0:
            sheet.title = sheet_name
        for row in rows:
            sheet.append(list(row))
    book.save(path)
    book.close()
    return str(path)
