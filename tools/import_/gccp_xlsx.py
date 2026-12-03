# -*- coding: utf-8 -*-
"""广联达 xlsx 报表 → 工程模型。

当前支持：
  - 表-08 分部分项工程和单价措施项目清单与计价表
  - 表-03 综合单价构成明细（全费，清单行，不含子目）；构成不送入 fee_engine
  - 表-04 含子目构成明细（全费，源表子目）；挂到 source_quotas，不写入 quotas，不送入 fee_engine
    * 表头可能两行（"金额（元）" 下分 综合单价 / 综合合价），按列名扫描定位
    * 分部行（无项目编码、有名称/小计）→ 新建 Section，不计入清单
    * 空金额 / "—" → Decimal 0
  - 表-05 综合单价分析表（全费，源表分析）；挂到 source_analysis，不写入 quotas / source_quotas，不送入 fee_engine
    * 按卡片解析，数量是含量；构成保持「管理费和利润」「税金」合并口径
    * 综合工日 91 / 102 只作源表标注，不升为官方或审定单价
    * 页眉不得清空当前清单；材料明细可跨页

口径：金额一律 Decimal；清单数量与单价按原表读取，不做单位换算。
表-04「工程量」已是定额工程量，不要再乘清单量。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

import openpyxl

from tools.model.project import (
    BillItem,
    PriceComposition,
    Project,
    Section,
    SourceAnalysis,
    SourceAnalysisComposition,
    SourceAnalysisMaterial,
    SourceAnalysisQuota,
    SourceQuotaItem,
    Unit,
)

# 清单编码：9 位/12 位数字，或补充清单（如 04B001）
CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
# 源表子目：数字段-数字段（可带「换」）、补子目+数字、或 BM+数字。分部序号与合计行不是子目。
SOURCE_QUOTA_NO_RE = re.compile(r"^(?:\d+(?:-\d+)+(?:\s*换)?|补子目\d+|BM\d+)$")
HEADER_KEYS = ("项目编码", "项目名称", "项目特征描述", "计量单位", "工程量", "综合单价", "综合合价")
# 同义列名（GBQ4 导出的 BIFF8 件写「编码 / 名称 / 单位 / 合价」，广联达报表写全称）。
# 只放宽“找列”这一步，分节与编码判定仍是同一份实现。
HEADER_ALIASES = {
    "项目编码": ("项目编码", "编码", "清单编码"),
    "项目名称": ("项目名称", "名称", "清单名称"),
    "项目特征描述": ("项目特征描述", "项目特征", "特征描述"),
    "计量单位": ("计量单位", "单位"),
    "工程量": ("工程量", "数量"),
    "综合单价": ("综合单价", "单价", "全费用综合单价", "全费综合单价"),
    "综合合价": ("综合合价", "合价", "金额", "全费用综合合价", "全费综合合价"),
}

# 表-03 综合单价构成（单位构成，不是合价）。页眉会重复，需整表扫描而不是只看前 8 行。
COMPOSITION_KEYS = ("人工费", "材料费", "机械费", "管理费", "利润", "总价措施", "规费", "增值税")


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


def rows_of_sheet(ws) -> list[tuple]:
    """worksheet → 行列表（纯数据，供 gbq-xls 等非 openpyxl 来源复用同一表头/分节逻辑）。"""
    return [tuple(r) for r in ws.iter_rows(values_only=True)]


def _header_map(ws) -> tuple[int, dict[str, int]]:
    """扫描前 8 行找表头，返回（数据起始行, 列名→列号）。"""
    return _header_map_rows(rows_of_sheet(ws))


def _header_map_rows(rows: list[tuple]) -> tuple[int, dict[str, int]]:
    """行列表版表头定位（两路共用：openpyxl worksheet / GBQ4 BIFF8 行）。"""
    rows = rows[:8]
    header_row = None
    for i, row in enumerate(rows):
        texts = ["" if v is None else str(v) for v in row]
        codes = [t for t in texts if t in HEADER_ALIASES["项目编码"]]
        names = [t for t in texts if t in HEADER_ALIASES["项目名称"]]
        if codes and names:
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
                if key in colmap:
                    continue
                if name == key or name in HEADER_ALIASES.get(key, ()):
                    colmap[key] = idx
    return header_row + 1, colmap


def read_bill_table(ws) -> list[Section]:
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
    for row in rows[start:]:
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
        comp_ws = _find_composition_sheet(wb)
        if comp_ws is not None:
            by_code = read_composition_rows(rows_of_sheet(comp_ws))
            _apply_compositions(sections, by_code)
        quota_ws = _find_source_quota_sheet(wb)
        if quota_ws is not None:
            by_quota = read_source_quota_rows(rows_of_sheet(quota_ws))
            _apply_source_quotas(sections, by_quota)
        analysis_ws = _find_source_analysis_sheet(wb)
        if analysis_ws is not None:
            by_analysis = read_source_analysis_rows(rows_of_sheet(analysis_ws))
            _apply_source_analysis(sections, by_analysis)
        unit = Unit(name=ws.title, sections=sections)
        return Project(name=project_name or ws.title, units=[unit])
    finally:
        wb.close()


def _find_composition_sheet(wb):
    """取表-03 构成明细（全费清单行）。不取表-04 含子目。"""
    for ws in wb.worksheets:
        title = ws.title.replace(" ", "")
        if title.startswith("表-03") and "含子目" not in title:
            return ws
    return None


def _find_source_quota_sheet(wb):
    """取表-04 含子目或构成明细。排除汇总表。"""
    for ws in wb.worksheets:
        title = ws.title.replace(" ", "")
        if not title.startswith("表-04"):
            continue
        if "汇总" in title:
            continue
        if "含子目" in title or "构成明细" in title:
            return ws
    return None


def _composition_header_map(rows: list[tuple], start: int) -> dict[str, int]:
    colmap: dict[str, int] = {}
    for r in rows[start: start + 2]:
        for idx, value in enumerate(r):
            if value is None:
                continue
            name = str(value).replace("\n", "").replace(" ", "").strip()
            if name == "项目编码" or name in COMPOSITION_KEYS:
                colmap.setdefault(name, idx)
    return colmap


def read_composition_rows(rows: list[tuple]) -> dict[str, PriceComposition]:
    """读表-03 行列表 → 项目编码到综合单价构成。页眉重复时刷新列映射；不含子目行。"""
    by_code: dict[str, PriceComposition] = {}
    colmap: dict[str, int] | None = None
    for i, row in enumerate(rows):
        texts = ["" if v is None else str(v).replace("\n", "").replace(" ", "").strip() for v in row]
        if "项目编码" in texts and "项目名称" in texts:
            colmap = _composition_header_map(rows, i)
            continue
        if not colmap:
            continue
        code = _cell(row, colmap.get("项目编码"))
        if not CODE_RE.match(code):
            continue
        by_code[code] = PriceComposition(
            labor=_dec(_cell(row, colmap.get("人工费"))),
            material=_dec(_cell(row, colmap.get("材料费"))),
            machine=_dec(_cell(row, colmap.get("机械费"))),
            overhead=_dec(_cell(row, colmap.get("管理费"))),
            profit=_dec(_cell(row, colmap.get("利润"))),
            measure=_dec(_cell(row, colmap.get("总价措施"))),
            statutory=_dec(_cell(row, colmap.get("规费"))),
            vat=_dec(_cell(row, colmap.get("增值税"))),
        )
    return by_code


def _apply_compositions(sections: list[Section], by_code: dict[str, PriceComposition]) -> None:
    for section in sections:
        for bill in section.bills:
            comp = by_code.get(bill.code)
            if comp is not None:
                bill.composition = comp


def _source_quota_header_map(rows: list[tuple], start: int) -> dict[str, int]:
    colmap: dict[str, int] = {}
    for r in rows[start: start + 2]:
        for idx, value in enumerate(r):
            if value is None:
                continue
            name = str(value).replace("\n", "").replace(" ", "").strip()
            bare = name.replace("（元）", "").replace("(元)", "")
            if bare == "项目编码":
                colmap.setdefault("项目编码", idx)
            elif bare == "项目名称":
                colmap.setdefault("项目名称", idx)
            elif bare in ("单位", "计量单位"):
                colmap.setdefault("单位", idx)
            elif bare == "工程量":
                colmap.setdefault("工程量", idx)
            elif bare == "综合单价":
                colmap.setdefault("综合单价", idx)
            elif bare == "综合合价":
                colmap.setdefault("综合合价", idx)
            elif bare in COMPOSITION_KEYS:
                colmap.setdefault(bare, idx)
    return colmap


def read_source_quota_rows(rows: list[tuple]) -> dict[str, list[SourceQuotaItem]]:
    """读表-04 行列表 → 清单编码到源表子目。页眉刷新列映射，但不清空当前清单；不去重。"""
    by_code: dict[str, list[SourceQuotaItem]] = {}
    current: str | None = None
    colmap: dict[str, int] | None = None
    for i, row in enumerate(rows):
        texts = ["" if v is None else str(v).replace("\n", "").replace(" ", "").strip() for v in row]
        if "项目编码" in texts and "项目名称" in texts:
            colmap = _source_quota_header_map(rows, i)
            continue
        if not colmap:
            continue
        code = _cell(row, colmap.get("项目编码"))
        name = _cell(row, colmap.get("项目名称"))
        if CODE_RE.match(code):
            current = code
            by_code.setdefault(code, [])
            continue
        if current is None or not SOURCE_QUOTA_NO_RE.match(code):
            continue
        by_code[current].append(
            SourceQuotaItem(
                no=code,
                name=name,
                unit=_cell(row, colmap.get("单位")),
                qty=_dec(_cell(row, colmap.get("工程量"))),
                price=_dec(_cell(row, colmap.get("综合单价"))),
                amount=_dec(_cell(row, colmap.get("综合合价"))),
                composition=PriceComposition(
                    labor=_dec(_cell(row, colmap.get("人工费"))),
                    material=_dec(_cell(row, colmap.get("材料费"))),
                    machine=_dec(_cell(row, colmap.get("机械费"))),
                    overhead=_dec(_cell(row, colmap.get("管理费"))),
                    profit=_dec(_cell(row, colmap.get("利润"))),
                    measure=_dec(_cell(row, colmap.get("总价措施"))),
                    statutory=_dec(_cell(row, colmap.get("规费"))),
                    vat=_dec(_cell(row, colmap.get("增值税"))),
                ),
            )
        )
    return by_code


def _apply_source_quotas(sections: list[Section], by_code: dict[str, list[SourceQuotaItem]]) -> None:
    for section in sections:
        for bill in section.bills:
            items = by_code.get(bill.code)
            if items:
                bill.source_quotas = list(items)


def _find_source_analysis_sheet(wb):
    """取表-05 综合单价分析表。不是分析表的表-05 不得命中。"""
    for ws in wb.worksheets:
        title = ws.title.replace(" ", "")
        if title.startswith("表-05") and "综合单价分析" in title:
            return ws
    return None


def _split_day_rate_labels(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(";") if part.strip()]


def _analysis_composition(row: tuple, idxs: tuple[int, ...]) -> SourceAnalysisComposition:
    values = [_dec(_cell(row, idx)) for idx in idxs]
    return SourceAnalysisComposition(
        labor=values[0],
        material=values[1],
        machine=values[2],
        overhead_and_profit=values[3],
        measure=values[4],
        statutory=values[5],
        tax=values[6],
    )


def read_source_analysis_rows(rows: list[tuple]) -> dict[str, SourceAnalysis]:
    """读表-05 卡片 → 清单编码到源表分析。页眉不清空当前清单；不去重。"""
    by_code: dict[str, SourceAnalysis] = {}
    current: SourceAnalysis | None = None
    in_materials = False
    for row in rows:
        c0 = _cell(row, 0)
        c1 = _cell(row, 1)
        if c0 == "项目编码" and CODE_RE.match(_cell(row, 2)):
            code = _cell(row, 2)
            current = by_code.setdefault(code, SourceAnalysis())
            in_materials = False
            continue
        if current is None:
            continue
        joined = "".join("" if v is None else str(v).replace("\n", "") for v in row)
        if "主要材料名称" in joined:
            in_materials = True
            continue
        if in_materials:
            name = c1
            if not name or name.startswith("主要材料名称"):
                continue
            current.materials.append(
                SourceAnalysisMaterial(
                    name=name,
                    input_tax_rate=_cell(row, 6),
                    unit=_cell(row, 8),
                    qty=_dec(_cell(row, 9)),
                    price=_dec(_cell(row, 12)),
                    amount=_dec(_cell(row, 14)),
                    provisional_price=_dec(_cell(row, 16)),
                    provisional_amount=_dec(_cell(row, 18)),
                )
            )
            continue
        if SOURCE_QUOTA_NO_RE.match(c0):
            current.quotas.append(
                SourceAnalysisQuota(
                    no=c0,
                    name=c1,
                    unit=_cell(row, 2),
                    qty=_dec(_cell(row, 3)),
                    unit_rates=_analysis_composition(row, (4, 5, 6, 8, 9, 10, 11)),
                    amounts=_analysis_composition(row, (12, 14, 15, 16, 17, 18, 19)),
                )
            )
            continue
        if "综合工日" in c0 and "综合人工工日" not in c0:
            current.day_rate_labels.extend(_split_day_rate_labels(c0))
            continue
        if c0.startswith("清单项目综合单价"):
            current.unit_price = _dec(_cell(row, 12))
    return by_code


def _apply_source_analysis(sections: list[Section], by_code: dict[str, SourceAnalysis]) -> None:
    for section in sections:
        for bill in section.bills:
            analysis = by_code.get(bill.code)
            if analysis is not None:
                bill.source_analysis = analysis
