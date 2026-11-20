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


def _load_payload(project_id: str) -> tuple[Path, dict]:
    dest = _project_dir(project_id)
    data = json.loads((dest / "project.json").read_text(encoding="utf-8"))
    return dest, data


def _rewrite(project_id: str, project: Project) -> None:
    dest, data = _load_payload(project_id)
    original = _project_from_payload(data)
    if project.system_id != original.system_id:
        raise HTTPException(400, "不允许在编辑中改计价体系")
    project.status = "未组价"
    data["project"] = _jsonable(asdict(project))
    (dest / "project.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _find_bill(project: Project, bill_code: str):
    for unit, section, bill in _iter_bills(project):
        if bill.code == bill_code:
            return unit, section, bill
    raise HTTPException(404, "找不到该清单")


def _bill_view(unit, section, bill) -> dict:
    return {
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


def _parse_quotas(raw) -> list[QuotaItem]:
    if raw is None:
        raise HTTPException(400, "缺少套法列表")
    if not isinstance(raw, list):
        raise HTTPException(400, "套法必须是列表")
    out: list[QuotaItem] = []
    for item in raw:
        if not isinstance(item, dict):
            raise HTTPException(400, "套法条目格式不对")
        no = str(item.get("no") or "").strip()
        if not no:
            raise HTTPException(400, "定额号不能为空")
        qty_raw = item.get("qty")
        if qty_raw is None or str(qty_raw).strip() == "":
            raise HTTPException(400, "数量必须按提交值保存，不能缺省")
        try:
            qty = Decimal(str(qty_raw))
        except Exception as exc:
            raise HTTPException(400, "数量不是合法数字：%s" % qty_raw) from exc
        out.append(
            QuotaItem(
                no=no,
                name=str(item.get("name") or ""),
                unit=str(item.get("unit") or ""),
                qty=qty,
                price=Decimal("0"),
                amount=Decimal("0"),
            )
        )
    return out


def _guard_system(project: Project, system_id) -> None:
    chosen = (system_id or "").strip()
    if chosen and chosen != (project.system_id or ""):
        raise HTTPException(
            400,
            "工程已绑定 %s，编辑时不能改成 %s" % (project.system_id, chosen),
        )


def _suggested_qty(content, bill_qty) -> str | None:
    try:
        qty = Decimal(str(content)) * Decimal(str(bill_qty))
    except Exception:
        return None
    return format(qty, "f")


def suggest_candidates(bill: BillItem) -> list[dict]:
    """调用层适配：历史套法优先，其次相似清单已有套法，弱补缺才用 quota_match。"""
    out: list[dict] = []
    seen: set[str] = set()

    def _add(no: str, name: str, qty: str | None, source: str, score, origin: str) -> None:
        if not no or no in seen:
            return
        seen.add(no)
        item = {
            "no": no,
            "name": name or "",
            "source": source,
            "score": score,
            "origin": origin,
        }
        if qty is not None:
            item["qty"] = qty
        out.append(item)

    try:
        from tools.engine.plan_price import plans_for
        plans = plans_for(bill.code)
    except Exception:
        plans = []
    for plan in plans:
        for row in plan.rows:
            _add(
                row.quota,
                row.name,
                _suggested_qty(row.content, bill.qty),
                "历史套法：%s" % (plan.source or ""),
                plan.confidence,
                "plans_for",
            )

    if not any(c["origin"] == "plans_for" for c in out):
        try:
            from tools.engine.bill_similar import similar_bills
            sims = similar_bills(bill.code, bill.name or "", bill.feature or "", k=5)
        except Exception:
            sims = []
        for sim in sims:
            try:
                from tools.engine.plan_price import plans_for
                splans = plans_for(sim.code)
            except Exception:
                splans = []
            for plan in splans:
                for row in plan.rows:
                    _add(
                        row.quota,
                        row.name,
                        _suggested_qty(row.content, bill.qty),
                        "相似清单 %s %s（%s）" % (sim.code, sim.name, sim.source),
                        sim.score,
                        "similar_bills",
                    )

    if not out:
        try:
            from tools.engine.quota_match import suggest as qm_suggest
            for no, score in qm_suggest(bill, k=5) or []:
                _add(
                    no,
                    "",
                    None,
                    "非历史套法（名称相似，仅供参考）",
                    score,
                    "quota_match",
                )
        except Exception:
            pass
    return out


@router.get("/api/v1/projects/{project_id}/bills/{bill_code}")
def get_bill(project_id: str, bill_code: str):
    project = _load(project_id)
    unit, section, bill = _find_bill(project, bill_code)
    body = _bill_view(unit, section, bill)
    body["project_id"] = project_id
    body["system_id"] = project.system_id
    body["status"] = project.status
    return body


@router.put("/api/v1/projects/{project_id}/bills/{bill_code}/quotas")
def put_bill_quotas(project_id: str, bill_code: str, body: dict):
    """保存该清单套法。只更新工程数据，不自动组价，不改体系。"""
    project = _load(project_id)
    _guard_system(project, (body or {}).get("system_id"))
    _unit, _section, bill = _find_bill(project, bill_code)
    bill.quotas = _parse_quotas((body or {}).get("quotas"))
    _rewrite(project_id, project)
    project = _load(project_id)
    unit, section, bill = _find_bill(project, bill_code)
    view = _bill_view(unit, section, bill)
    view["project_id"] = project_id
    view["system_id"] = project.system_id
    view["status"] = project.status
    return view


@router.get("/api/v1/projects/{project_id}/bills/{bill_code}/suggest")
def suggest_bill(project_id: str, bill_code: str):
    """返回候选套法。推荐本身不写入工程，确认前不能用于组价。"""
    project = _load(project_id)
    unit, section, bill = _find_bill(project, bill_code)
    candidates = suggest_candidates(bill)
    note = (
        "参考不足"
        if not candidates
        else "以下为候选套法，须点确认后才写入；未确认不会用于组价。"
    )
    return {
        "project_id": project_id,
        "bill_code": bill.code,
        "name": bill.name,
        "system_id": project.system_id,
        "quota_status": "已挂" if bill.quotas else "缺套法",
        "candidates": candidates,
        "note": note,
    }


@router.post("/api/v1/projects/{project_id}/bills/{bill_code}/confirm")
def confirm_bill_quotas(project_id: str, bill_code: str, body: dict):
    """把用户勾选的套法写入该清单。未勾选的候选不会写入。"""
    return put_bill_quotas(project_id, bill_code, body or {})


@router.post("/api/v1/projects/{project_id}/price")
def price_preflight(project_id: str, body: dict):
    """阶段 3 只检查已确认套法，不调用正式组价，不把未确认候选送去算价。"""
    project = _load(project_id)
    _guard_system(project, (body or {}).get("system_id"))
    missing = [bill.code for _u, _s, bill in _iter_bills(project) if not bill.quotas]
    return {
        "project_id": project_id,
        "system_id": project.system_id,
        "status": project.status,
        "missing": missing,
        "note": "尚未正式组价。未挂或未确认的清单不会把候选定额送去算价。",
    }
