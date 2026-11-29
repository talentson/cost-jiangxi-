# -*- coding: utf-8 -*-
"""从 .GBQ4 / .xls / .xlsx 静默加载工程并挂表-09 定额。

不启动 GBQ4、Excel、LibreOffice，不解密 GBQ.GSP，不编造清单或定额。

  - 有表-08：读清单（分节/编码判定复用 tools.import_.gccp_xlsx.read_bill_rows）
  - 有合格表-09：挂定额（xlsx 走 attach_from_workbook；xls 先 export_table09
    到临时 xlsx，再 pairs_from_book + attach_pairs）
  - 有表-08 无表-09：导入清单、定额 0，不把表-08 当表-09
  - 无表-08：明确失败，不能只凭表-09 虚构清单
  - 原生加密 .GBQ4：明确失败，不解密、不编造
"""
from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path

from tools.engine.attach_quotas import attach_from_workbook, attach_pairs
from tools.engine.extract_nas_pairs import pairs_from_book
from tools.import_.gccp_xlsx import load_workbook_project, read_bill_rows
from tools.import_.gbq4_table09 import Table09Error, export_table09
from tools.model.project import Project, Unit

_GSP_ENCRYPTED_MAGIC = b"\x00\x00\x00\x01"
_CALIBER_2024_MARKERS = (
    "2024计价",
    "2024版清单",
    "2024清单计价",
    "2024口径",
    "GB/T 50500-2024",
    "GB 50500-2024",
)
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class GbqSourceError(Exception):
    """源文件不可读或缺少表-08，不能编造工程。"""


def _gsp_name(names) -> str | None:
    for n in names:
        base = n.replace("\\", "/").split("/")[-1].upper()
        if base == "GBQ.GSP":
            return n
    return None


def is_gbq4_container(path: str) -> bool:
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


def _is_ole2(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(8) == _OLE2_MAGIC
    except OSError:
        return False


def _unreadable_gbq4_message(path: str) -> str:
    name = Path(path).name
    if not zipfile.is_zipfile(path):
        return (
            "无法作为 GBQ4 容器打开：%s（不是 ZIP）。"
            "容器内没有可读的表-08 / 表-09，不能编造清单或定额。" % name
        )
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        embedded = [
            n
            for n in names
            if n.lower().endswith((".xlsx", ".xls")) and not n.startswith("__")
        ]
        gsp = _gsp_name(names)
        header = b""
        if gsp:
            header = zf.read(gsp)[:4]
    if embedded:
        return (
            "GBQ4 容器内发现嵌入报表但本模块尚未从该路径导入：%s。"
            "拒绝猜测，不能编造清单或定额。" % embedded
        )
    encrypted = bool(gsp) and header.startswith(_GSP_ENCRYPTED_MAGIC)
    if encrypted:
        return (
            "GBQ4 容器可以打开，但工程体 GBQ.GSP 是加密的（文件头 00 00 00 01），"
            "容器内没有可读的表-08 / 表-09。不能解密，也不能从加密体编造清单或定额。"
        )
    return (
        "GBQ4 容器内没有可读的表-08 / 表-09（成员：%s）。"
        "不能编造清单或定额。" % ", ".join(names[:12])
    )


def _project_name_from_rows(rows) -> str:
    for row in rows[:6]:
        for value in row:
            text = "" if value is None else str(value)
            if "工程名称" in text:
                return text.split("：")[-1].split(":")[-1].strip()
    return ""


def _find_table08_sheet(sheets):
    for sheet in sheets:
        title = (sheet.get("name") or "").replace(" ", "")
        if title.startswith("表-08"):
            return sheet
    return None


def _load_from_xls(path: str) -> Project:
    from tools.import_ import gbq_xls

    book = gbq_xls.read_workbook(path)
    sheet = _find_table08_sheet(book["sheets"])
    if sheet is None:
        raise GbqSourceError("工作簿里没有表-08：%s" % path)
    rows, _, _ = gbq_xls.to_rows(sheet["cells"])
    row_tuples = [tuple(r) for r in rows]
    sections = read_bill_rows(row_tuples)
    title = sheet["name"] or "表-08"
    name = _project_name_from_rows(row_tuples) or title
    return Project(name=name, units=[Unit(name=title, sections=sections)])


def load_source_project(path: str) -> Project:
    """打开 .GBQ4 / .xls / .xlsx → Project。没有表-08 时明确失败。"""
    src = Path(path)
    if not src.is_file():
        raise GbqSourceError("找不到工作簿：%s" % src)
    if is_gbq4_container(path):
        raise GbqSourceError(_unreadable_gbq4_message(path))
    suffix = src.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return load_workbook_project(path)
    if suffix == ".xls" or _is_ole2(path):
        return _load_from_xls(path)
    raise GbqSourceError(
        "无法识别的输入（需要 .GBQ4 / .xls / .xlsx）：%s。不能编造清单或定额。"
        % src.name
    )


def attach_quotas_from_source(project: Project, path: str) -> int:
    """若有合格表-09 则挂定额；没有则返回 0，不把表-08 当表-09，不编造。"""
    if is_gbq4_container(path):
        return 0
    suffix = Path(path).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return attach_from_workbook(project, path)
    if suffix == ".xls" or _is_ole2(path):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "table09.xlsx"
                export_table09(path, str(out))
                pairs = pairs_from_book(str(out))
        except Table09Error:
            return 0
        except (FileNotFoundError, ValueError):
            return 0
        if not pairs:
            return 0
        return attach_pairs(project, pairs)
    return 0


def _preview_texts(path: str) -> list[str]:
    bits = [Path(path).name]
    if is_gbq4_container(path):
        return bits
    suffix = Path(path).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        wb = load_workbook(path, data_only=True, read_only=True)
        try:
            for ws in wb.worksheets:
                bits.append(ws.title or "")
                max_row = min(12, ws.max_row or 1)
                for row in ws.iter_rows(min_row=1, max_row=max_row, values_only=True):
                    for value in row:
                        if value is not None:
                            bits.append(str(value))
        finally:
            wb.close()
        return bits
    if suffix == ".xls" or _is_ole2(path):
        from tools.import_ import gbq_xls

        book = gbq_xls.read_workbook(path)
        for sheet in book["sheets"]:
            bits.append(sheet.get("name") or "")
            rows, _, _ = gbq_xls.to_rows(sheet["cells"])
            for row in rows[:12]:
                for value in row:
                    if value is not None and value != "":
                        bits.append(str(value))
        return bits
    return bits


def read_gbq4_comment(path: str) -> str:
    """读 .GBQ4 容器的**外层 ZIP 注释**（GBK，实测 279 字节），读不到返回 ""。

    2026-11-20 实测（19#楼室外钢梯）注释里四样齐全，不必再靠表式推断体系：
        [PrivateData] Encrypt=0
        [General] Version=… Region=江西
          BQAccordingAs=工程量清单项目计量规范(2013-江西)
          AccordingAs=江西省建筑装饰装修工程消耗量定额及统一基价表(2004)
          Trade=金属结构制作安装工程
          TaxMethod=增值税 ｜ ProjectAmount=72972.81
    """
    try:
        if not zipfile.is_zipfile(path):
            return ""
        with zipfile.ZipFile(path) as archive:
            raw = archive.comment or b""
    except (OSError, zipfile.BadZipFile):
        return ""
    for encoding in ("gbk", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def read_gbq6_axes(path: str) -> dict[str, str]:
    """GBQ6/GBQ7：轴**不在 zip comment 里**，在容器内 `GSPFiles/Config.ini`（GBK）。

    实测（samples\\GBQ样本 5 本 .GBQ6，2026-11-20）：
        GSPFiles/Config.ini
          [BidTemplate] ClassificationID=江西13清单规范XML3.3标准      ← 清单轴
          [2]/[8]/[15]/[20]… ClassificationID=JiangXi2017            ← 定额轴（各段相同）
        Overview.ini
          Version=6.4100.16.103  Region=JiangXi  TaxMethod=1  ProjectAmount=16845346.19
    与 GBQ4 分工相反（那本在外层 comment），所以必须按扩展名分两条入口。

    返回值约定：
        AccordingAs          —— 件内只有一个定额库代号时才给；
        AccordingAsConflict  —— 件内出现**多个不同**库代号时给（`、` 连接，去重保序），
                                此时**不设** `AccordingAs`：混了两套定额的件不许判成一套，
                                上层按「定额轴冲突·待核实」处理（2026-11-22 T-20261122-004）。
    """
    axes: dict[str, str] = {}
    try:
        if not zipfile.is_zipfile(path):
            return axes
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "GSPFiles/Config.ini" in names:
                text = archive.read("GSPFiles/Config.ini").decode("gbk", "replace")
                block = re.search(r"\[BidTemplate\]([^\[]*)", text)
                if block:
                    match = re.search(r"ClassificationID\s*=\s*([^\r\n]+)", block.group(1))
                    if match:
                        axes["BQAccordingAs"] = match.group(1).strip()
                # 定额轴：先**收集全部**与清单轴不同的库代号，再决定给不给单值。
                # 原实现在这里取第一个就 break —— 一份件若混了两个库代号（等于一份工程混了
                # 两套定额），会静默取第一个，上层看不出冲突（2026-11-22 T-20261122-004）。
                codes: list[str] = []
                for match in re.finditer(r"^\[[^\]]+\]\r?\n([^\[]*)", text, re.M):
                    hit = re.search(r"ClassificationID\s*=\s*([^\r\n]+)", match.group(1))
                    if not hit:
                        continue
                    code = hit.group(1).strip()
                    if code and code != axes.get("BQAccordingAs") and code not in codes:
                        codes.append(code)
                if len(codes) == 1:
                    axes["AccordingAs"] = codes[0]
                elif len(codes) > 1:
                    # 不给 AccordingAs：给出单值就等于替这份工程选了一套定额。
                    axes["AccordingAsConflict"] = "、".join(codes)
            if "Overview.ini" in names:
                overview = archive.read("Overview.ini").decode("gbk", "replace")
                for key in ("TaxMethod", "ProjectAmount", "Region"):
                    hit = re.search(r"(?<![A-Za-z])%s\s*=\s*([^\r\n]+)" % key, overview)
                    if hit:
                        axes[key] = hit.group(1).strip()
    except (OSError, zipfile.BadZipFile):
        return axes
    return axes


_AXIS_KEYS = ("BQAccordingAs", "AccordingAs", "Trade", "TaxMethod")


def read_gbq4_axes(path: str) -> dict[str, str]:
    """从注释里取两轴 + 专业 + 计税；键不存在就不给（不猜）。"""
    text = read_gbq4_comment(path)
    axes: dict[str, str] = {}
    for key in _AXIS_KEYS:
        # 必须带左边界：`BQAccordingAs` 里含子串 `AccordingAs`，不加会把清单轴当定额轴
        match = re.search(r"(?<![A-Za-z])%s\s*=\s*([^\r\n]+)" % key, text)
        if match:
            axes[key] = match.group(1).strip()
    return axes


def find_sidecar_gbq4(path: str) -> str | None:
    """`.xls/.xlsx` 导出件本身没有注释：找同目录同名的 `.GBQ4` 旁路读（找不到就 None）。"""
    src = Path(path)
    for suffix in (".GBQ4", ".gbq4", ".Gbq4"):
        candidate = src.with_suffix(suffix)
        if candidate.is_file():
            return str(candidate)
    stem = src.stem
    for other in src.parent.glob("*.GBQ4"):
        if other.stem == stem:
            return str(other)
    return None


def caliber_from_axes(axes: dict[str, str]) -> str | None:
    """两轴 → 口径字符串。只有两轴都识别到才返回，缺一条返回 None（不逐轴拼）。

    取值：
        "2013清单+2004定额"  ← 混合口径，登记为 jx-2013-2004
        "2008"               ← 2008 清单 + 2004 定额
        "2013"               ← 2013 清单 + 2017 定额（2017 轴未在注释里时按表式另判）
        None                 ← 缺轴，交给上层报「体系靠推断·待核实」
    """
    bill = axes.get("BQAccordingAs", "")
    quota = axes.get("AccordingAs", "")
    bill_2013 = "2013" in bill or "13清单" in bill
    bill_2008 = "2008" in bill
    quota_2004 = "2004" in quota
    quota_2017 = "2017" in quota
    if bill_2013 and quota_2004:
        return "2013清单+2004定额"
    if bill_2008 and quota_2004:
        return "2008"
    if bill_2013 and quota_2017:
        return "2013"
    return None


def detect_caliber_ex(path: str) -> tuple[str | None, str]:
    """同 detect_caliber，但**带原因**：None 时告诉上层为什么判不出体系。

    2026-11-20（D1 判据）：无可读注释的件必须落「体系靠人选·待核实」，
    不能因为判不出就默认成某一套（那正是 19#楼被报成 jx-2013-2017 的路径）。
    返回的第二个值直接当披露文案用。
    """
    src = Path(path)
    if src.suffix.lower() in (".gbq6", ".gbq7"):
        axes = read_gbq6_axes(str(src))
        conflict = axes.get("AccordingAsConflict", "")
        if conflict:
            # 冲突不是「缺轴」：一份件里两个定额库代号 = 混了两套定额，必须停下来待人判。
            return (None, "%s 内出现多个定额库代号（%s）→ 定额轴冲突·待核实，不取第一个"
                    % (src.name, conflict))
        caliber = caliber_from_axes(axes)
        if caliber:
            return (caliber, "取自 %s 内 GSPFiles/Config.ini：清单轴「%s」／定额轴「%s」"
                    % (src.name, axes.get("BQAccordingAs", ""), axes.get("AccordingAs", "")))
        return (None, "GBQ6/7 内注释两轴不全（%s）→ 体系靠人选·待核实" % src.name)
    container = str(src) if src.suffix.lower() == ".gbq4" else find_sidecar_gbq4(str(src))
    if not container:
        return (None, "无工程注释（%s 本机无同名 .GBQ4 可旁路）→ 体系靠人选·待核实"
                % src.suffix.lower())
    axes = read_gbq4_axes(container)
    if not axes:
        return (None, "工程注释读不到或为空（%s）→ 体系靠人选·待核实" % Path(container).name)
    caliber = caliber_from_axes(axes)
    if caliber:
        return (caliber, "取自 %s 外层注释：清单轴「%s」／定额轴「%s」"
                % (Path(container).name, axes.get("BQAccordingAs", ""), axes.get("AccordingAs", "")))
    missing = [k for k in ("BQAccordingAs", "AccordingAs") if not axes.get(k)]
    return (None, "注释缺轴（%s）→ 体系靠人选·待核实" % "、".join(missing))


def detect_caliber(path: str) -> str | None:
    """体系口径：先读 `.GBQ4` 外层注释（两轴齐全才算），读不到再退回扫表头（旧路径）。"""
    src = Path(path)
    if src.suffix.lower() in (".gbq6", ".gbq7"):
        caliber = caliber_from_axes(read_gbq6_axes(str(src)))
        if caliber:
            return caliber
        return None
    container = str(src) if src.suffix.lower() == ".gbq4" else find_sidecar_gbq4(str(src))
    if container:
        axes = read_gbq4_axes(container)
        caliber = caliber_from_axes(axes)
        if caliber:
            return caliber
    blob = "\n".join(_preview_texts(path))
    if any(marker in blob for marker in _CALIBER_2024_MARKERS):
        return "2024"
    if "2024" in blob and ("计价规范" in blob or "清单计价" in blob):
        return "2024"
    return None
