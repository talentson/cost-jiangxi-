# -*- coding: utf-8 -*-
"""从 GBQ4.0 工程文件或已导出件中定位并静默导出「表-09 工程量清单综合单价分析表」。

识别规则（只看表名，不编造单元格）：
  1. 优先精确表名「表-09 工程量清单综合单价分析表」；
  2. 否则取含「综合单价分析」的表，排除「表-09-1」「人材机价差」
     「不含风险」「招投标专用」副本；
  3. 仅当副本是唯一的综合单价分析表时，才退回使用它；
  4. 「表-09 人材机价差汇总表」等不含「综合单价分析」的表一律不是目标。

.GBQ4 容器（ZIP + 加密 GBQ.GSP）里没有这张表时，给出明确错误，
不解密、不编造清单或定额、不改导出其它表。

读写只走 zipfile / openpyxl / 已有 tools.import_.gbq_xls，不启动
GBQ4、Excel、LibreOffice。
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import openpyxl

PRIMARY_SHEET = "表-09 工程量清单综合单价分析表"
BILL_CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
QUOTA_NO_RE = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")
_GSP_ENCRYPTED_MAGIC = b"\x00\x00\x00\x01"


class Table09Error(Exception):
    """找不到可导出的表-09 综合单价分析表，或 GBQ4 工程体不可读。"""


@dataclass(frozen=True)
class ExportResult:
    output_path: str
    sheet_title: str
    n_bill_codes: int
    n_quota_nos: int          # 定额编号**种类**数（去重后），不是挂接行数
    n_rows: int
    n_quota_links: int = 0    # 定额编号**出现次数**（挂接行数，含「刷两遍」这类重复）
                              # 两个字段必须分开报：种类 53 / 出现 67 是同一份数据的两个概念


def _compact(title: str) -> str:
    return (title or "").replace(" ", "").strip()


def _is_analysis_sheet(title: str) -> bool:
    compact = _compact(title)
    if "综合单价分析" not in compact:
        return False
    if "表-09-1" in compact:
        return False
    if "人材机" in compact and "价差" in compact:
        return False
    return True


def _is_excluded_variant(title: str) -> bool:
    compact = _compact(title)
    if compact.startswith("（招投标专用）") or compact.startswith("(招投标专用)"):
        return True
    if "招投标专用" in compact:
        return True
    if "不含风险" in compact:
        return True
    if "表-09-1" in compact:
        return True
    if "人材机" in compact and "价差" in compact:
        return True
    return False


def find_table09_title(titles) -> str:
    """从工作表名列表中选出应导出的表-09 综合单价分析表。找不到则抛 Table09Error。"""
    names = [(t or "").strip() for t in titles if (t or "").strip()]
    for t in names:
        if t == PRIMARY_SHEET:
            return t
    analysis = [t for t in names if _is_analysis_sheet(t)]
    primary = [t for t in analysis if not _is_excluded_variant(t)]
    if primary:
        for t in primary:
            if _compact(t).startswith("表-09"):
                return t
        return primary[0]
    if len(analysis) == 1:
        return analysis[0]
    if analysis:
        return analysis[0]
    raise Table09Error(
        "工作簿里没有表-09 工程量清单综合单价分析表（已跳过人材机价差、表-09-1 等非目标表）。"
        "不能把其它表当作表-09 导出。"
    )


def _count_codes(rows) -> tuple[int, int, int]:
    """返回（清单码数, 定额编号种类数, 定额编号出现次数）。

    两个数不能合成一个：同一编号出现两次是两条真实挂接（「刷防锈漆两遍」就是两条 B5-259），
    只在「统计种类」时才允许去重。所以这里 set 只用于种类计数，另用计数器记出现次数。
    """
    bills, quotas = set(), set()
    links = 0
    for row in rows:
        for value in row:
            text = "" if value is None else str(value).strip()
            if BILL_CODE_RE.match(text):
                bills.add(text)
            if QUOTA_NO_RE.match(text):
                quotas.add(text)
                links += 1
    return len(bills), len(quotas), links


def _write_xlsx(out_path: str, title: str, rows) -> None:
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    # Excel 表名最长 31；真实表-09 名称均短于此
    ws.title = (title or "表-09")[:31]
    for r_i, row in enumerate(rows, 1):
        for c_i, value in enumerate(row, 1):
            if value is None or value == "":
                continue
            ws.cell(r_i, c_i, value)
    wb.save(str(dest))
    wb.close()


def _gsp_name(names) -> str | None:
    for n in names:
        base = n.replace("\\", "/").split("/")[-1].upper()
        if base == "GBQ.GSP":
            return n
    return None


def _export_from_gbq4_container(src: str, out_path: str) -> ExportResult:
    path = Path(src)
    if not zipfile.is_zipfile(src):
        raise Table09Error(
            "无法作为 GBQ4 容器打开：%s（不是 ZIP）。不能编造表-09。" % path.name
        )
    with zipfile.ZipFile(src) as zf:
        names = zf.namelist()
        # 容器里若已有报表工作簿，仍可静默读取；实测样本没有
        embedded = [
            n for n in names
            if n.lower().endswith((".xlsx", ".xls")) and not n.startswith("__")
        ]
        gsp = _gsp_name(names)
        header = b""
        if gsp:
            header = zf.read(gsp)[:4]
    if embedded:
        raise Table09Error(
            "GBQ4 容器内发现嵌入报表但本模块尚未从该路径导出：%s。拒绝猜测。" % embedded
        )
    encrypted = bool(gsp) and header.startswith(_GSP_ENCRYPTED_MAGIC)
    if encrypted:
        raise Table09Error(
            "GBQ4 容器可以打开，但工程体 GBQ.GSP 是加密的（文件头 00 00 00 01），"
            "容器内没有可导出的「表-09 工程量清单综合单价分析表」。"
            "不能从加密体编造清单或定额。"
        )
    raise Table09Error(
        "GBQ4 容器内没有可导出的「表-09 工程量清单综合单价分析表」（成员：%s）。"
        "不能编造清单或定额。" % ", ".join(names[:12])
    )


def _is_gbq_container(path: str) -> bool:
    suffix = Path(path).suffix.lower()
    if suffix in {".gbq4", ".gbq"}:
        return True
    if not zipfile.is_zipfile(path):
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            return _gsp_name(zf.namelist()) is not None
    except zipfile.BadZipFile:
        return False


def _export_from_xls(src: str, out_path: str) -> ExportResult:
    from tools.import_ import gbq_xls

    book = gbq_xls.read_workbook(src)
    titles = [s["name"] for s in book["sheets"]]
    title = find_table09_title(titles)
    sheet = next(s for s in book["sheets"] if s["name"] == title)
    rows, nr, _nc = gbq_xls.to_rows(sheet["cells"])
    _write_xlsx(out_path, title, rows)
    n_bills, n_quotas, n_links = _count_codes(rows)
    return ExportResult(
        output_path=str(Path(out_path)),
        sheet_title=title,
        n_bill_codes=n_bills,
        n_quota_nos=n_quotas,
        n_rows=nr,
        n_quota_links=n_links,
    )


def _export_from_xlsx(src: str, out_path: str) -> ExportResult:
    wb = openpyxl.load_workbook(src, data_only=True, read_only=True)
    try:
        title = find_table09_title(wb.sheetnames)
        ws = wb[title]
        rows = [tuple(cell.value for cell in row) for row in ws.iter_rows()]
    finally:
        wb.close()
    _write_xlsx(out_path, title, rows)
    n_bills, n_quotas, n_links = _count_codes(rows)
    return ExportResult(
        output_path=str(Path(out_path)),
        sheet_title=title,
        n_bill_codes=n_bills,
        n_quota_nos=n_quotas,
        n_rows=len(rows),
        n_quota_links=n_links,
    )


def export_table09(src: str, out_path: str) -> ExportResult:
    """打开 src（.GBQ4 / .xls / .xlsx），静默只导出表-09 综合单价分析表到 out_path。"""
    path = Path(src)
    if not path.is_file():
        raise Table09Error("文件不存在：%s" % src)
    suffix = path.suffix.lower()
    if _is_gbq_container(src):
        return _export_from_gbq4_container(src, out_path)
    if suffix in {".xls"}:
        return _export_from_xls(src, out_path)
    if suffix in {".xlsx", ".xlsm"}:
        return _export_from_xlsx(src, out_path)
    # OLE2 无扩展名的导出件
    with open(src, "rb") as fh:
        magic = fh.read(8)
    if magic[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return _export_from_xls(src, out_path)
    raise Table09Error(
        "无法识别的输入（需要 .GBQ4 / .xls / .xlsx）：%s。不能编造表-09。" % path.name
    )
