# -*- coding: utf-8 -*-
"""v1 编制台：导入已导出的表-08/表-09，绑定体系，展示清单与已有套法。

复用 load_source_project / attach_quotas_from_source，不重写导入器。
工程写入 JX_V1_PROJECT_ROOT（默认 out/projects/v1），不写 gld.sqlite。
"""
from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import time
import uuid
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, HTTPException

from tools.engine.system_registry import UnknownSystemError, get_system, system_id_from_caliber
from tools.import_.gbq_source import (
    GbqSourceError,
    attach_quotas_from_source,
    detect_caliber,
    load_source_project,
)
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

router = APIRouter()
_IMPORT_EXT = {".xls", ".xlsx"}
_IMPORT_MAX_BYTES = 20 * 1024 * 1024


def _ws() -> Path:
    here = os.path.dirname(os.path.abspath(__file__))
    return Path(os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(here)))


def project_root() -> Path:
    env = (os.environ.get("JX_V1_PROJECT_ROOT") or "").strip()
    if env:
        return Path(env)
    return _ws() / "out" / "projects" / "v1"


def _jsonable(obj):
    if isinstance(obj, Decimal):
        return format(obj, "f")
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    return obj


def _iter_bills(project: Project):
    for unit in project.units:
        for section in unit.sections:
            for bill in section.bills:
                yield unit, section, bill


def _counts(project: Project) -> tuple[int, int, int]:
    bills = list(_iter_bills(project))
    attached = sum(1 for _, _, bill in bills if bill.quotas)
    missing = sum(1 for _, _, bill in bills if not bill.quotas)
    return len(bills), attached, missing


def _project_dir(project_id: str) -> Path:
    if not project_id or project_id in {".", ".."} or "/" in project_id or "\\" in project_id:
        raise HTTPException(400, "工程 id 不合法")
    root = project_root().resolve()
    dest = (root / project_id).resolve()
    if dest != root and root not in dest.parents:
        raise HTTPException(400, "工程 id 不合法")
    if not (dest / "project.json").is_file():
        raise HTTPException(404, "找不到该工程")
    return dest


def _save(project: Project, source: str | None = None) -> str:
    root = project_root()
    root.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r"[^\w\-]+", "_", project.name or "imported")[:40] or "imported"
    pid = "%s-%s-%s" % (safe, ts, uuid.uuid4().hex[:8])
    dest = root / pid
    dest.mkdir(parents=True, exist_ok=False)
    payload = {
        "project_id": pid,
        "source": source,
        "project": _jsonable(asdict(project)),
    }
    (dest / "project.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return pid


def _project_from_payload(data: dict) -> Project:
    proj = data.get("project") or {}
    units: list[Unit] = []
    for unit in proj.get("units") or []:
        sections: list[Section] = []
        for section in unit.get("sections") or []:
            bills: list[BillItem] = []
            for bill in section.get("bills") or []:
                quotas = [
                    QuotaItem(
                        no=str(q.get("no") or ""),
                        name=str(q.get("name") or ""),
                        unit=str(q.get("unit") or ""),
                        qty=Decimal(str(q.get("qty") or "0")),
                        price=Decimal(str(q.get("price") or "0")),
                        amount=Decimal(str(q.get("amount") or "0")),
                    )
                    for q in (bill.get("quotas") or [])
                ]
                bills.append(
                    BillItem(
                        code=str(bill.get("code") or ""),
                        name=str(bill.get("name") or ""),
                        feature=str(bill.get("feature") or ""),
                        unit=str(bill.get("unit") or ""),
                        qty=Decimal(str(bill.get("qty") or "0")),
                        price=Decimal(str(bill.get("price") or "0")),
                        amount=Decimal(str(bill.get("amount") or "0")),
                        quotas=quotas,
                    )
                )
            sections.append(Section(name=str(section.get("name") or ""), bills=bills))
        units.append(Unit(name=str(unit.get("name") or ""), sections=sections))
    return Project(
        name=str(proj.get("name") or ""),
        units=units,
        system_id=proj.get("system_id"),
        contract_type=proj.get("contract_type"),
        status=proj.get("status"),
    )


def _load(project_id: str) -> Project:
    dest = _project_dir(project_id)
    data = json.loads((dest / "project.json").read_text(encoding="utf-8"))
    return _project_from_payload(data)


def _resolve_src(path: str) -> Path:
    raw = (path or "").strip()
    if not raw:
        raise HTTPException(400, "缺少文件路径")
    src = Path(raw)
    if not src.is_absolute():
        src = _ws() / src
    try:
        src = src.resolve()
    except OSError as exc:
        raise HTTPException(400, "找不到文件：%s" % path) from exc
    if not src.is_file():
        raise HTTPException(400, "找不到文件：%s" % path)
    return src


def _bind_system(project: Project, system_id: str, src: Path) -> None:
    chosen = (system_id or "").strip()
    if not chosen:
        raise HTTPException(400, "请选择一套合法计价体系")
    try:
        get_system(chosen)
    except UnknownSystemError as exc:
        raise HTTPException(400, str(exc)) from exc
    detected = system_id_from_caliber(detect_caliber(str(src)))
    if detected and detected != chosen:
        raise HTTPException(
            400,
            "文件可识别体系为 %s，与选择的 %s 冲突，未覆盖、未混算" % (detected, chosen),
        )
    if project.system_id and project.system_id != chosen:
        raise HTTPException(
            400,
            "工程已绑定 %s，与选择的 %s 冲突，未覆盖、未混算" % (project.system_id, chosen),
        )
    project.system_id = chosen
    project.status = "未组价"


def _write_upload(body: dict) -> Path:
    name = os.path.basename((body.get("name") or "").strip())
    if not name:
        raise HTTPException(400, "文件名不能为空")
    ext = Path(name).suffix.lower()
    if ext not in _IMPORT_EXT:
        raise HTTPException(400, "编制台导入请使用已导出的表-08/表-09（.xls 或 .xlsx）")
    raw_b64 = body.get("data_b64") or ""
    if not raw_b64:
        raise HTTPException(400, "文件内容为空")
    try:
        data = base64.b64decode(raw_b64, validate=True)
    except Exception as exc:
        raise HTTPException(400, "文件内容不是合法的 base64") from exc
    if len(data) > _IMPORT_MAX_BYTES:
        raise HTTPException(400, "文件超过 20 MB，请拆小后再导")
    if len(data) < 8:
        raise HTTPException(400, "文件太小（%d 字节），看起来不是清单文件" % len(data))
    tmp = Path(tempfile.mkdtemp(prefix="v1_import_"))
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name)[:60] or ("import" + ext)
    dest = tmp / safe
    dest.write_bytes(data)
    return dest


def _import_project(src: Path, system_id: str, cleanup: Path | None = None,
                    project_name: str | None = None) -> dict:
    try:
        ext = src.suffix.lower()
        if ext not in _IMPORT_EXT:
            raise HTTPException(400, "编制台导入请使用已导出的表-08/表-09（.xls 或 .xlsx）")
        try:
            project = load_source_project(str(src))
        except GbqSourceError as exc:
            raise HTTPException(400, str(exc)) from exc
        attach_quotas_from_source(project, str(src))
        if (project_name or "").strip():
            project.name = project_name.strip()
        _bind_system(project, system_id, src)
        bill_count, attached, missing = _counts(project)
        pid = _save(project, source=str(src))
    finally:
        if cleanup is not None:
            import shutil
            shutil.rmtree(cleanup, ignore_errors=True)
    preflight = (
        "清单 %d 条，已挂套法 %d 条，未挂 %d 条。尚未组价，源表金额不是本软件组价结果。"
        % (bill_count, attached, missing)
    )
    return {
        "project_id": pid,
        "name": project.name,
        "system_id": project.system_id,
        "bill_count": bill_count,
        "quota_attached": attached,
        "quota_missing": missing,
        "status": project.status,
        "preflight": preflight,
    }


@router.post("/api/v1/import")
def import_v1(body: dict):
    """导入已导出的表-08/表-09，绑定用户选择的体系，写入编制台项目目录。"""
    system_id = (body.get("system_id") or "").strip()
    cleanup = None
    if (body.get("path") or "").strip():
        src = _resolve_src(body.get("path") or "")
    else:
        src = _write_upload(body)
        cleanup = src.parent
    return _import_project(src, system_id, cleanup=cleanup,
                           project_name=body.get("project_name"))


@router.get("/api/v1/projects/{project_id}/bills")
def list_bills(project_id: str):
    """只读列出清单和已有套法。源表金额单独标注，不是本软件组价结果。"""
    project = _load(project_id)
    bills = []
    for unit, section, bill in _iter_bills(project):
        bills.append(
            {
                "code": bill.code,
                "name": bill.name,
                "unit": bill.unit,
                "qty": format(bill.qty, "f"),
                "quotas": [
                    {
                        "no": q.no,
                        "name": q.name,
                        "unit": q.unit,
                        "qty": format(q.qty, "f"),
                    }
                    for q in bill.quotas
                ],
                "quota_status": "已挂" if bill.quotas else "缺套法",
                "unit_name": unit.name,
                "section_name": section.name,
                "source_price": format(bill.price, "f"),
                "source_amount": format(bill.amount, "f"),
            }
        )
    return {
        "project_id": project_id,
        "name": project.name,
        "system_id": project.system_id,
        "status": project.status,
        "bills": bills,
    }
