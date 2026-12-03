# -*- coding: utf-8 -*-
"""v1 编制台：导入已导出的表-08/表-09，绑定体系，展示清单与已有套法。

复用 load_source_project / attach_quotas_from_source，不重写导入器。
工程写入 JX_V1_PROJECT_ROOT（默认 out/projects/v1），不写 gld.sqlite。
"""
from __future__ import annotations

import base64
import copy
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
from fastapi.responses import JSONResponse

from tools.engine import pricing as _pricing
from tools.engine.errors import PricingError
from tools.engine.quota_db import QuotaDbError
from tools.engine.system_registry import (
    MixedSystemError,
    UnknownSystemError,
    get_system,
    system_id_from_caliber,
)
from tools.import_.gbq_source import (
    GbqSourceError,
    attach_quotas_from_source,
    detect_caliber,
    load_source_project,
)
from tools.model.project import (
    BillItem,
    PriceComposition,
    Project,
    QuotaItem,
    Section,
    SourceAnalysis,
    SourceAnalysisComposition,
    SourceAnalysisMaterial,
    SourceAnalysisQuota,
    SourceQuotaItem,
    Unit,
)
from tools.reports.export_pack import QTY_BASIS_LIST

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


def _save(project: Project, source: str | None = None, meta: dict | None = None) -> str:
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
        "source_meta": meta or {},
        "project": _jsonable(asdict(project)),
    }
    (dest / "project.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return pid



def _parse_composition(raw) -> PriceComposition | None:
    """从工程 JSON 恢复源表构成；缺字段或旧工程没有则视为无构成。"""
    if not isinstance(raw, dict):
        return None
    keys = ("labor", "material", "machine", "overhead", "profit", "measure", "statutory", "vat")
    if not any(k in raw for k in keys):
        return None
    try:
        return PriceComposition(**{k: Decimal(str(raw.get(k) or "0")) for k in keys})
    except Exception:
        return None


def _source_composition_view(bill: BillItem) -> dict | None:
    """只读接口里的源表构成（八项加合计）。不是本软件取费结果。"""
    comp = bill.composition
    if comp is None:
        return None
    return {
        "labor": format(comp.labor, "f"),
        "material": format(comp.material, "f"),
        "machine": format(comp.machine, "f"),
        "overhead": format(comp.overhead, "f"),
        "profit": format(comp.profit, "f"),
        "measure": format(comp.measure, "f"),
        "statutory": format(comp.statutory, "f"),
        "vat": format(comp.vat, "f"),
        "total": format(comp.total(), "f"),
    }


def _parse_source_quotas(raw) -> list[SourceQuotaItem]:
    """从工程 JSON 恢复源表子目；缺字段或非法则视为空列表，不中断打开旧工程。"""
    if not isinstance(raw, list):
        return []
    out: list[SourceQuotaItem] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(
                SourceQuotaItem(
                    no=str(item.get("no") or ""),
                    name=str(item.get("name") or ""),
                    unit=str(item.get("unit") or ""),
                    qty=Decimal(str(item.get("qty") or "0")),
                    price=Decimal(str(item.get("price") or "0")),
                    amount=Decimal(str(item.get("amount") or "0")),
                    composition=_parse_composition(item.get("composition")),
                )
            )
        except Exception:
            continue
    return out


def _source_quota_view(item: SourceQuotaItem) -> dict:
    """只读接口里的一条源表子目。不是本软件套法或组价结果。"""
    comp = item.composition
    composition = None
    if comp is not None:
        composition = {
            "labor": format(comp.labor, "f"),
            "material": format(comp.material, "f"),
            "machine": format(comp.machine, "f"),
            "overhead": format(comp.overhead, "f"),
            "profit": format(comp.profit, "f"),
            "measure": format(comp.measure, "f"),
            "statutory": format(comp.statutory, "f"),
            "vat": format(comp.vat, "f"),
            "total": format(comp.total(), "f"),
        }
    return {
        "no": item.no,
        "name": item.name,
        "unit": item.unit,
        "qty": format(item.qty, "f"),
        "price": format(item.price, "f"),
        "amount": format(item.amount, "f"),
        "composition": composition,
    }


def _parse_source_analysis_composition(raw) -> SourceAnalysisComposition | None:
    """恢复表-05 合并口径构成；缺字段或非法则视为无构成。"""
    if not isinstance(raw, dict):
        return None
    keys = ("labor", "material", "machine", "overhead_and_profit", "measure", "statutory", "tax")
    if not any(k in raw for k in keys):
        return None
    try:
        return SourceAnalysisComposition(**{k: Decimal(str(raw.get(k) or "0")) for k in keys})
    except Exception:
        return None


def _parse_source_analysis_quotas(raw) -> list[SourceAnalysisQuota]:
    if not isinstance(raw, list):
        return []
    out: list[SourceAnalysisQuota] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(
                SourceAnalysisQuota(
                    no=str(item.get("no") or ""),
                    name=str(item.get("name") or ""),
                    unit=str(item.get("unit") or ""),
                    qty=Decimal(str(item.get("qty") or "0")),
                    unit_rates=_parse_source_analysis_composition(item.get("unit_rates")),
                    amounts=_parse_source_analysis_composition(item.get("amounts")),
                )
            )
        except Exception:
            continue
    return out


def _parse_source_analysis_materials(raw) -> list[SourceAnalysisMaterial]:
    if not isinstance(raw, list):
        return []
    out: list[SourceAnalysisMaterial] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(
                SourceAnalysisMaterial(
                    name=str(item.get("name") or ""),
                    input_tax_rate=str(item.get("input_tax_rate") or ""),
                    unit=str(item.get("unit") or ""),
                    qty=Decimal(str(item.get("qty") or "0")),
                    price=Decimal(str(item.get("price") or "0")),
                    amount=Decimal(str(item.get("amount") or "0")),
                    provisional_price=Decimal(str(item.get("provisional_price") or "0")),
                    provisional_amount=Decimal(str(item.get("provisional_amount") or "0")),
                )
            )
        except Exception:
            continue
    return out


def _parse_source_analysis(raw) -> SourceAnalysis | None:
    """从工程 JSON 恢复源表分析；缺字段、空或非法则视为无分析，不中断打开旧工程。"""
    if not isinstance(raw, dict):
        return None
    try:
        unit_price_raw = raw.get("unit_price")
        unit_price = None
        if unit_price_raw is not None and str(unit_price_raw).strip() != "":
            unit_price = Decimal(str(unit_price_raw))
        labels_raw = raw.get("day_rate_labels")
        if isinstance(labels_raw, list):
            labels = [str(x) for x in labels_raw if x is not None]
        else:
            labels = []
        return SourceAnalysis(
            day_rate_labels=labels,
            quotas=_parse_source_analysis_quotas(raw.get("quotas")),
            materials=_parse_source_analysis_materials(raw.get("materials")),
            unit_price=unit_price,
        )
    except Exception:
        return None


def _analysis_composition_view(comp: SourceAnalysisComposition | None) -> dict | None:
    if comp is None:
        return None
    return {
        "labor": format(comp.labor, "f"),
        "material": format(comp.material, "f"),
        "machine": format(comp.machine, "f"),
        "overhead_and_profit": format(comp.overhead_and_profit, "f"),
        "measure": format(comp.measure, "f"),
        "statutory": format(comp.statutory, "f"),
        "tax": format(comp.tax, "f"),
    }


def _source_analysis_view(analysis: SourceAnalysis | None) -> dict | None:
    """只读接口里的源表分析。不是本软件套法或组价结果。"""
    if analysis is None:
        return None
    return {
        "day_rate_labels": list(analysis.day_rate_labels),
        "quotas": [
            {
                "no": item.no,
                "name": item.name,
                "unit": item.unit,
                "qty": format(item.qty, "f"),
                "unit_rates": _analysis_composition_view(item.unit_rates),
                "amounts": _analysis_composition_view(item.amounts),
            }
            for item in analysis.quotas
        ],
        "materials": [
            {
                "name": item.name,
                "input_tax_rate": item.input_tax_rate,
                "unit": item.unit,
                "qty": format(item.qty, "f"),
                "price": format(item.price, "f"),
                "amount": format(item.amount, "f"),
                "provisional_price": format(item.provisional_price, "f"),
                "provisional_amount": format(item.provisional_amount, "f"),
            }
            for item in analysis.materials
        ],
        "unit_price": format(analysis.unit_price, "f") if analysis.unit_price is not None else None,
    }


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
                        composition=_parse_composition(bill.get("composition")),
                        source_quotas=_parse_source_quotas(bill.get("source_quotas")),
                        source_analysis=_parse_source_analysis(bill.get("source_analysis")),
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


def _load_meta(project_id: str) -> dict:
    """工程来源元数据（体系识别结果、专业轴、计税…）；旧工程没有就是空 dict。"""
    _dest, data = _load_payload(project_id)
    return dict(data.get("source_meta") or {})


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


def _bind_system(project: Project, system_id: str, src: Path, det: dict | None = None) -> None:
    chosen = (system_id or "").strip()
    if not chosen:
        raise HTTPException(400, "请选择一套合法计价体系")
    try:
        get_system(chosen)
    except UnknownSystemError as exc:
        raise HTTPException(400, str(exc)) from exc
    # 用**带 _src 旁路**的识别结果比对（detect_caliber 单独用会返回 None，那条拦截等于不存在）。
    # 识别到却与所选不一致 → 400，不许只给 warning：实测按错体系绑上照样出数（7,088.29），
    # 页面上没人读的提示在价格链路上等于不存在（测试 2026-11-20）。
    det = det if det is not None else detect_source(src)
    detected = det.get("system_id")
    if detected and detected != chosen:
        raise HTTPException(
            400,
            "文件可识别体系为 %s，与选择的 %s 冲突，未覆盖、未混算（%s）"
            % (detected, chosen, det.get("reason") or ""),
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


def _src_dir() -> Path:
    """原始 .GBQ4 的归档目录（旁路读注释用）。"""
    return _ws() / "out" / "gbq4_export" / "_src"


def detect_source(path: Path) -> dict:
    """读工程注释：清单轴 × 定额轴 × 专业 × 计税，读不到就明说原因。

    三级：① 自己就是 .GBQ4 → 直读；② .xls 同目录有同名 .GBQ4 → 读它；
    ③ 都没有 → 按 **basename 精确**去 `out/gbq4_export/_src/` 找（那里 `_src` 里同时有
    「19#楼室外钢梯.GBQ4」与「19#楼室外钢梯建筑工程.GBQ4」，模糊取会拿错专业口径）。
    全失败 → 体系「靠人选·待核实」，不许默认成任何一套。
    """
    from tools.import_.gbq_source import detect_caliber_ex, read_gbq4_axes
    axes: dict[str, str] = {}
    caliber, reason = detect_caliber_ex(str(path))
    used = path
    if caliber is None:
        cand = _src_dir() / (path.stem + ".GBQ4")
        if cand.is_file():
            used = cand
            caliber, reason = detect_caliber_ex(str(cand))
    if str(used).lower().endswith(".gbq4"):
        try:
            axes = read_gbq4_axes(str(used))
        except Exception:
            axes = {}
    sid = system_id_from_caliber(caliber) if caliber else None
    return {
        "caliber": caliber,
        "system_id": sid,
        "reason": reason,
        "axes": axes,
        "source": str(used),
        "recognized": bool(caliber and sid),
    }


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
        # 体系识别放在绑定之前：识别到却与所选不一致必须 400（不是 warning）
        det = detect_source(src)
        _bind_system(project, system_id, src, det)
        bill_count, attached, missing = _counts(project)
        # 原件有没有组价过：表-08 综合单价/合价全空 = 只出清单、未组价。
        # 这类件即使我们算得出数，也**没有金额锚**，出数时必须标「金额待核实」——
        # 否则 10,121.41 会被读成「能拿去对源件」（Chief 2026-11-20）。
        all_bills = [b for _u, _s, b in _iter_bills(project)]
        source_priced = any((b.amount or 0) != 0 or (b.price or 0) != 0 for b in all_bills)
        det = dict(det)
        det["source_priced"] = source_priced
        det["source_priced_note"] = ("" if source_priced else
                                     "导出件为工程量清单方案，不含价（表-08 综合单价/合价全空）"
                                     "→ 本机无金额锚，金额待核实；行级明细在加密容器，无锚可对")
        pid = _save(project, source=str(src), meta=det)
    finally:
        if cleanup is not None:
            import shutil
            shutil.rmtree(cleanup, ignore_errors=True)
    warnings: list[str] = []
    if not det["recognized"]:
        warnings.append("体系靠人选·待核实：%s" % det["reason"])
    elif det["system_id"] and system_id and det["system_id"] != system_id:
        warnings.append("所选体系 %s 与注释识别结果 %s 不一致（注释：%s）"
                        % (system_id, det["system_id"], det["reason"]))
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
        # 原件是否组价（无锚可对时立刻可见，不必等到出数）
        "source_priced": det.get("source_priced"),
        "source_priced_note": det.get("source_priced_note") or "",
        "detected": det,
        "detected_system_id": det["system_id"],
        "detect_note": det["reason"],
        "warnings": warnings,
        "systems": list_registered_systems(),
        "preflight": preflight,
    }


def list_registered_systems() -> list[dict]:
    """登记表里有哪些体系（页面下拉直接渲染这个，不再写死三串）。"""
    from tools.engine.system_registry import SYSTEMS
    out = []
    for sid, sysdef in SYSTEMS.items():
        out.append({
            "system_id": sid,
            "bill_standard": getattr(sysdef, "bill_standard", ""),
            "quota_series": getattr(sysdef, "quota_series", ""),
            "fee_schedule": getattr(sysdef, "fee_schedule", ""),
            "status": getattr(sysdef, "status", ""),
        })
    return out


@router.get("/api/v1/systems")
def api_list_systems():
    """只读返回登记表，供导入下拉渲染。不登记、不写入。"""
    return {"systems": list_registered_systems()}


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
                "source_composition": _source_composition_view(bill),
                "source_quota_count": len(bill.source_quotas),
                "source_analysis_present": bill.source_analysis is not None,
                "source_analysis_quota_count": (
                    len(bill.source_analysis.quotas) if bill.source_analysis is not None else 0
                ),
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
        "source_composition": _source_composition_view(bill),
        "source_quotas": [_source_quota_view(item) for item in bill.source_quotas],
        "source_analysis": _source_analysis_view(bill.source_analysis),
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
    except QuotaDbError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, f"候选数据读取失败：{exc}") from exc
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
        except QuotaDbError as exc:
            raise HTTPException(503, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, f"候选数据读取失败：{exc}") from exc
        for sim in sims:
            try:
                from tools.engine.plan_price import plans_for
                splans = plans_for(sim.code)
            except QuotaDbError as exc:
                raise HTTPException(503, str(exc)) from exc
            except Exception as exc:
                raise HTTPException(503, f"候选数据读取失败：{exc}") from exc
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
        except QuotaDbError as exc:
            raise HTTPException(503, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(503, f"候选数据读取失败：{exc}") from exc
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
    try:
        candidates = suggest_candidates(bill)
    except HTTPException as exc:
        # 应用级处理器只输出 error.message；候选接口同时给出 FastAPI 兼容的 detail，
        # 现有前端两种错误信封都能读取，缺库文案不会在适配层丢失。
        return JSONResponse(status_code=exc.status_code, content={
            "detail": exc.detail,
            "ok": False,
            "error": {"code": f"E_HTTP_{exc.status_code}", "message": str(exc.detail)},
        })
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
def price_project(project_id: str, body: dict):
    """阶段 4 Task 4.1：正式组价只走 `price_project`，门禁落在这一层。

    · 只算**已确认**的套法：工程 JSON 里没有的候选定额不会进算价（阶段 3 的口径）；
    · 未挂清单保留在 `missing` 里，不冒充已组价；
    · 2013/2017/2024 的展示状态一律「待核实」——引擎给的是「缺定额价/待核实」，
      页面层不许把它翻译成「可用」；
    · 缺定额价 → 不给总造价（`total=None` + `total_status` 说明原因），
      这与「缺源不出数」同一条红线；
    · 不写 `out/gld.sqlite`（引擎以只读方式打开 `gld_derived.sqlite`）。
    """
    project = _load(project_id)
    body = body or {}
    _guard_system(project, body.get("system_id"))
    system_id = (project.system_id or "").strip()
    if not system_id:
        raise HTTPException(400, "工程未绑定计价体系，先选择一套合法体系再组价")
    # 专业默认读工程注释的 Trade（19#楼是「金属结构制作安装工程」）。
    # 读不到才落「建筑工程」，并**明写这是默认值·待核实**——两者相差 5.6%（实测 386.84），
    # 静默用默认值等于把专业白名单也一起定错。
    meta = _load_meta(project_id)
    trade = str((meta.get("axes") or {}).get("Trade") or "").strip()
    asked = str(body.get("profession") or "").strip()
    profession = asked or trade or "建筑工程"
    profession_source = "请求指定" if asked else ("注释 Trade" if trade else "默认值·待核实")

    missing = [bill.code for _u, _s, bill in _iter_bills(project) if not bill.quotas]
    priced_bills = [
        {"code": bill.code, "name": bill.name, "unit": bill.unit,
         "quotas": len(bill.quotas)}
        for _u, _s, bill in _iter_bills(project) if bill.quotas
    ]

    # 人工单价按**工程**传（这本 19#楼是 64/78，nas 是 60/73）：常量只是预设，不是唯一答案。
    labor_price = _parse_labor_price(body.get("labor_price"))
    # 同时把「这套人工价从哪来」交给引擎：不说明时披露会写「来源未标注」，不假装知道
    labor_price_source = str(body.get("labor_price_source") or "").strip() or None

    try:
        result = _pricing.price_project(
            project,
            system_id=system_id,
            profession=profession,
            official_db_path=None,   # 2013/2017 默认只读 out/gld_derived.sqlite
            labor_price=labor_price,
            labor_price_source=labor_price_source,
        )
    except MixedSystemError as exc:
        raise HTTPException(409, "工程已绑定体系与请求体系不一致，不覆盖、不混算：%s" % exc) from exc
    except UnknownSystemError as exc:
        raise HTTPException(400, "未知计价体系：%s" % exc) from exc
    except PricingError as exc:
        # 引擎 §24 契约：专业无映射属「输入不成立」→ 400；费率缺源等 → 422
        code = 400 if type(exc).__name__ == "UnmappedProfessionError" else 422
        raise HTTPException(code, "组价被拒：%s" % exc) from exc

    # 出不出数只看引擎闸门（两条都判事实：组成项齐 + 至少取到一条定额价）。
    # 只看 total_complete() 会漏掉「编号全错、一条价都没取到」那种，页面就会渲染「可用 · 0.00」。
    total_ok = bool(result.total_usable())
    # 原因与抬头取文书 `gate()` 那一份——接口与件不许有两种措辞（唯一来源）。
    try:
        from tools.reports.export_pack import gate as _gate
        g = _gate(project, result, _caliber_of(system_id))
    except Exception:                      # 报表模块不可用时退回本层原因，但要显式说明
        g = {}
    status_text = str(g.get("status") or _display_status(system_id, result, total_ok))
    reasons = list(g.get("reasons") or _fallback_reasons(result))
    reason_text = str(g.get("reason") or "；".join(reasons))

    # 挂了套法但没取到价的清单：必须能被页面标出来（现在会被显示成「已挂、已计价」）。
    # 引擎 2026-11-20 把这件事拆成两条：`missing_unmapped`（未挂套法）与
    # `unpriced`（挂了取不到价，带原因码 not_found/parse_fail/ambiguous/unit_missing/name_mismatch）。
    # 优先取 `unpriced`——它带原因码，能定位；旧的三元组 `missing` 只作兜底。
    unpriced: list[dict] = []
    for row in (getattr(result, "unpriced", None) or []):
        b, q, rcode, why = row
        unpriced.append({"bill": b, "quota": q, "reason_code": rcode, "reason": why})
    if not unpriced:
        unpriced = [{"bill": b, "quota": q, "reason_code": "", "reason": r}
                    for b, q, r in (result.missing or [])]
    unpriced_bills = {u["bill"] for u in unpriced}
    for item in priced_bills:
        got = item["quotas"] - sum(1 for u in unpriced if u["bill"] == item["code"])
        item["priced_quotas"] = max(0, got)
        item["status"] = "已计价" if got > 0 else "未取到价"
        # 标黄依据：整条清单一条价都没取到 → 前端不许当「已计价」渲染
        if item["code"] in unpriced_bills and got <= 0:
            item["status"] = "未取到价"
            item["flag"] = "unpriced"

    # 恒等式单独当事实报出来：`check() != 0` 说明「总造价 ≠ 各组成项之和」，
    # 这时数不能当已对账。**不拿它压 total**（金额本身可能对，坏的是恒等式的键），
    # 但必须在响应里说清，别让读者以为已经闭合。
    identity = result.check()
    identity_ok = (identity == 0)

    # 对照口径：与导出路由共用 `_single_caliber_alts()`（T-20261123-003），
    # 不另写一套、不写死任何工程的数。出不出数都返回字段：无对照数时是空列表，
    # 不缺席、不写 null、不补造数字。
    alt_calibers = _single_caliber_alts(project, result, system_id=system_id,
                                        profession=profession, labor_price=labor_price)

    total = format(result.total(), "f") if total_ok else None
    if total_ok:
        total_status = "出数（定额价口径）"
        # 导出件本身不含价 → 没有金额锚：这个数只证明链路通，不能拿去对源件。
        # 措辞不能说成「原件未组价」——工程本体有价，只是记在原件注释里、
        # 行级明细在加密容器（数据侧 2026-11-20 13:05 更正）。
        if meta and meta.get("source_priced") is False:
            total_status += ("·金额待核实（导出件为工程量清单方案，不含价；"
                             "行级明细在加密容器，无锚可对）")
    else:
        # 不出数时必须能定位到「哪条清单、哪个定额、什么原因」——
        # 只写「挂 N 条、取到价 0 条」在页面上等于不可查（测试 2026-11-20 D5）。
        # 原因码（not_found/parse_fail/ambiguous/unit_missing/name_mismatch）来自引擎，
        # 页面按码标色、按码筛选；原文缀在后面，别只给一句中文。
        detail = "；".join(
            "%s@%s(%s：%s)" % (u["quota"], u["bill"], u["reason_code"] or "原因未标注", u["reason"])
            for u in unpriced[:6])
        if len(unpriced) > 6:
            detail += "…（共 %d 条）" % len(unpriced)
        total_status = "不出数：" + (reason_text or "缺源") + ("｜未取到价：" + detail if detail else "")

    # 三费直接取引擎口径（阶段 1 起就分开记）；A 取费用行里的「A」，
    # 2013/2024 的费用键不是 A..M，这时用三费之和兜住，别把 A 报成 0。
    labor_d = Decimal(str(result.labor or 0))
    material_d = Decimal(str(result.material or 0))
    machine_d = Decimal(str(result.machine or 0))
    a_d = result.fee.get("A")
    if a_d is None:
        a_d = labor_d + material_d + machine_d
    fee = {
        "A": format(Decimal(str(a_d)), "f"),
        "labor": format(labor_d, "f"),
        "material": format(material_d, "f"),
        "machine": format(machine_d, "f"),
    }
    return {
        "project_id": project_id,
        "system_id": system_id,
        "profession": profession,
        "profession_source": profession_source,
        # 状态与原因都来自 gate()：接口与件抬头同一份措辞（唯一来源）
        "status": status_text,
        "engine_status": result.status,
        "total": total,
        "total_status": total_status,
        # 数量口径：本路由固定按表-08 清单量组价（定额单位量＝表-09 含量×清单量），
        # 与导出路由同用 QTY_BASIS_LIST 这一个常量；出不出数都要报，不许留空。
        # T-20261122-007 固定字段名 `qty_basis`（DSH T-20261122-006 消费）。
        "qty_basis": QTY_BASIS_LIST,
        # 字段形态与导出路由对齐（label / A / labor / total），页面只照抄，不相加。
        "alt_calibers": [{"label": a.get("label"), "A": a.get("A"),
                          "labor": a.get("labor"), "total": a.get("total")}
                         for a in alt_calibers],
        "reason": reason_text,
        # 两句必须常驻的披露（引擎 2026-11-20 已给字段，永不为空）：
        #   · 清单规则未参与本次取价（bill_rules 由清单层消费，别让人以为过了清单校验）
        #   · 人工单价来源（按件 InfoPriceDesc.xml / 预设常量 / 未标注）
        "bill_rules_note": (result.bill_rules_note()
                            if hasattr(result, "bill_rules_note") else ""),
        "labor_source_note": (result.labor_source_note()
                              if hasattr(result, "labor_source_note") else ""),
        # 「可用」的依据：可用的是哪一套定额与费用文件（不是体系固有的人工价）
        "status_basis": _status_basis(system_id, result),
        "identity_check": format(identity, "f"),
        "identity_ok": identity_ok,
        "fee": fee,
        # two names for the same fact: `missing` 为兼容保留，`missing_unmapped` 是新名
        "missing": missing,
        "missing_unmapped": missing,
        "unpriced": unpriced,
        # 编号命中但名称/单位不符被拒的（不进金额）：页面按「名称不符·待核实」渲染，
        # 不许静默丢弃——这正是「取了别人的价、算出 total、看起来还成功」那类错价的门。
        "official_rejected": [{"quota": q, "source": s, "official": o, "reason": r}
                              for q, s, o, r in (getattr(result, "official_rejected", None) or [])],
        "official_unverified": [{"quota": q, "note": n}
                                for q, n in (getattr(result, "official_unverified", None) or [])],
        "bills": priced_bills,
        "reasons": reasons,
        "note": ("本表为定额价口径，未含材料/机械市场价差，不可与真实报价直接比较"
                 if total_ok else "本次未出数，原因见 reason"),
    }


@router.post("/api/v1/projects/{project_id}/export")
def export_pack_route(project_id: str, body: dict):
    """阶段 4 Task 4.2：出导出包（表-04/08/09，能出则带 11/13）。

    报表格式**复用** `tools/reports/export_pack.build_pack`，不在这里另写一套；
    抬头状态与原因取它内部那一份 `gate()`——接口与件同源，不是两份措辞。

    T-20261122-005：出件必须同时带「本件口径」与「单条/按件口径」两套标签和数字，
    对照数由本路由按本次组价结果现算（不写死任何工程的数）。
    """
    body = body or {}
    project = _load(project_id)
    _guard_system(project, body.get("system_id"))
    system_id = (project.system_id or "").strip()
    if not system_id:
        raise HTTPException(400, "工程未绑定计价体系，先选择合法体系再出件")
    from tools.reports.export_pack import QTY_BASIS_LIST, QTY_BASIS_TAGS
    # 本路由按表-08 清单量组价，本件口径固定是「按清单量折算」；显式给空口径或给错口径
    # 一律拒件——不接「先出个没标口径的总价，回头再补标签」这条路。
    qty_basis = QTY_BASIS_LIST
    if "qty_basis" in body:
        asked_basis = str(body.get("qty_basis") or "").strip()
        if not asked_basis:
            raise HTTPException(400, "出件必须标明工程量口径：请求给了空口径，拒绝出件")
        if asked_basis not in QTY_BASIS_TAGS:
            raise HTTPException(400, "未知工程量口径「%s」，拒绝出件" % asked_basis)
        if asked_basis != QTY_BASIS_LIST:
            raise HTTPException(
                400, "本路由按表-08 清单量组价，只能标「%s」，不能标「%s」"
                % (QTY_BASIS_LIST, asked_basis))
    meta = _load_meta(project_id)
    trade = str((meta.get("axes") or {}).get("Trade") or "").strip()
    asked = str(body.get("profession") or "").strip()
    profession = asked or trade or "建筑工程"
    labor_price = _parse_labor_price(body.get("labor_price"))
    caliber = _caliber_of(system_id)

    try:
        result = _pricing.price_project(project, system_id=system_id, profession=profession,
                                        official_db_path=None, labor_price=labor_price)
    except MixedSystemError as exc:
        raise HTTPException(409, "工程已绑定体系与请求体系不一致，不覆盖、不混算：%s" % exc) from exc
    except UnknownSystemError as exc:
        raise HTTPException(400, "未知计价体系：%s" % exc) from exc
    except PricingError as exc:
        # 与 /price 同构：专业无映射属「输入不成立」→ 400；费率缺源等 → 422。
        # 两个路由给同一个异常两个码，前端就会把「专业没配」误判成「费率缺源」。
        code = 400 if type(exc).__name__ == "UnmappedProfessionError" else 422
        raise HTTPException(code, "组价被拒：%s" % exc) from exc

    out_dir = _project_dir(project_id) / "export"
    out_path = out_dir / ("%s_%s.xlsx" % (system_id, time.strftime("%Y%m%d_%H%M%S")))
    alt_calibers = _single_caliber_alts(project, result, system_id=system_id,
                                        profession=profession, labor_price=labor_price)
    try:
        from tools.reports.export_pack import build_pack
        info = build_pack(project, result, caliber=caliber, out_path=out_path,
                          project_name=project.name, profession=profession,
                          qty_basis=qty_basis, alt_calibers=alt_calibers)
    except PermissionError as exc:
        # 门禁判「整份不许出」：不写半套件，把原因原样交出去
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:                      # 报表层异常 → 4xx/5xx 由 FastAPI 处理
        raise HTTPException(500, "出件失败：%s" % exc) from exc

    return {
        "project_id": project_id,
        "system_id": system_id,
        "profession": profession,
        "profession_source": "请求指定" if asked else ("注释 Trade" if trade else "默认值·待核实"),
        "path": str(info.get("path") or out_path),
        "sheets": list(info.get("sheets") or []),
        "status": info.get("status"),
        "reason": info.get("reason"),
        "total_ok": bool(info.get("total_ok")),
        "qty_basis": qty_basis,
        "alt_calibers": [{"label": a.get("label"), "A": a.get("A"),
                          "labor": a.get("labor"), "total": a.get("total")}
                         for a in alt_calibers],
    }


# ---------------------------------------------------------------- 对照口径（T-20261122-005）
ALT_CALIBER_MAX = 8
# 单条/按件口径要逐条定额子目复算（每条一次取费），不能无界跑；超出上限只列前 N 条，
# 出表说明仍有「另一套口径存在、不得互否」的默认披露兜底。


def _money_text(value) -> str:
    """金额统一千分位两位小数；None/空 保留空串（不写 0.00 冒充已算）。"""
    if value in (None, ""):
        return ""
    try:
        return format(Decimal(str(value)), ",.2f")
    except Exception:
        return str(value)


def _clone_single_quota(project, bill_code: str, quota_no: str):
    """复制出「单条/按件口径」的工程：只留指定清单下的一条定额，定额单位量取 1。

    「单条」不是把全件所有子目都改成 qty=1（那会得到整件的另一个大数），而是
    **一条定额子目**按 1 个定额单位计价——19#楼样例的 A=5,246.48 就是 A6-29 这一条。
    """
    clone = copy.deepcopy(project)
    for _unit, _section, bill in _iter_bills(clone):
        bill.quotas = [q for q in bill.quotas
                       if bill.code == bill_code and q.no == quota_no]
        for quota in bill.quotas:
            quota.qty = Decimal("1")
    return clone


def _price_single_once(project, *, system_id: str, profession: str, labor_price):
    """单条口径复算一次；取不到价、组成项不齐或恒等式不闭合就返回 None（不端出没闭合的数）。"""
    try:
        r = _pricing.price_project(project, system_id=system_id, profession=profession,
                                   official_db_path=None, labor_price=labor_price)
        if r.priced_quotas <= 0 or not r.total_usable() or r.check() != 0:
            return None
        return r
    except Exception:
        return None


def _single_caliber_alts(project, result, *, system_id: str, profession: str,
                         labor_price) -> list[dict]:
    """按本次组价结果生成「单条/按件口径」对照数（不写死任何工程的数）。

    每条已挂定额按 qty=1 单独复算：A＝该条定额基价，总价随按件人工变。
    请求带了人工单价时同时给「库内基价」与「接人工」两行——19#楼已公布锚
    A=5,246.48/总价=6,938.11 与 A=6,529.52/总价=8,634.87 就是这么来的：
    它们是**两次单条复算**，5,246.48 与 8,634.87 不是同一对。
    """
    if not (getattr(result, "priced_quotas", 0) and result.total_usable()):
        return []
    from tools.reports.export_pack import QTY_BASIS_SINGLE
    # 已知取不到价的子目不占对照名额（它们在主结果里已经进了 missing/unpriced）。
    failed = {(str(row[0]), str(row[1]))
              for row in (list(getattr(result, "missing", [])) +
                          list(getattr(result, "unpriced", [])))}
    targets = [(bill.code, q.no, q.name)
               for _unit, _section, bill in _iter_bills(project) for q in bill.quotas
               if (bill.code, q.no) not in failed]
    alts: list[dict] = []
    for bill_code, quota_no, quota_name in targets[:ALT_CALIBER_MAX]:
        one = _clone_single_quota(project, bill_code, quota_no)
        for state, lp in (("库内基价", None), ("接人工（请求传入）", labor_price)):
            if state != "库内基价" and not labor_price:
                continue
            r = _price_single_once(one, system_id=system_id, profession=profession,
                                   labor_price=lp)
            if r is None:
                continue
            fee = r.fee or {}
            labor = getattr(r, "labor", None)
            alts.append({
                "label": "%s·%s·%s" % (QTY_BASIS_SINGLE, quota_no, state),
                "A": _money_text(fee.get("A")),
                "labor": _money_text(labor if labor not in (None, Decimal("0")) else ""),
                "total": _money_text(r.fee.get(r.total_key)),
                "source": "定额 %s %s 按 qty=1 单条复算（%s；check=0.00）"
                          % (quota_no, quota_name, state),
            })
    return alts


def _status_basis(system_id: str, result) -> str:
    """「可用/待核实」依据哪一套定额与费用文件（Chief 2026-11-20）。

    人工单价**不是**体系固有值（19#楼 64/78 是按件从 InfoPriceDesc.xml 读的），
    所以依据句只说到「定额 + 费用文件」，人工来源另由 `labor_source_note` 说明。
    """
    try:
        sysdef = get_system(system_id)
        return "定额序列=%s｜费用文件=%s｜费率来源=%s" % (
            sysdef.quota_series or "（空）", sysdef.fee_schedule,
            getattr(result, "rate_source", "") or "未标注")
    except Exception:
        return ""


def _parse_labor_price(raw):
    """工程自带的人工单价（定额价, 市场价）→ 引擎入参。

    19#楼那本由 `InfoPriceDesc.xml` 定的是建筑 23.5→64、装饰 33.5→78（赣建价[2013]5号），
    nas 那本是 60/73。**按工程传，绝不默认套某一套**——常量只是预设。
    支持 {"tj2005": [23.5, 64], "zs2005": [33.5, 78]} 或 [23.5, 64]（单值对）。
    """
    if not raw:
        return None
    try:
        if isinstance(raw, dict):
            out = {}
            for lib, pair in raw.items():
                if isinstance(pair, (list, tuple)) and len(pair) == 2:
                    out[str(lib)] = (Decimal(str(pair[0])), Decimal(str(pair[1])))
            return out or None
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            return (Decimal(str(raw[0])), Decimal(str(raw[1])))
    except Exception:
        return None
    return None


def _caliber_of(system_id: str) -> str:
    """体系 → 清单口径标签（gate() 用来判「待核实」）。

    注意 `jx-2013-2004` 是**混合口径**（2013 清单 + 2004 定额），清单轴仍是 2013，
    所以待核实判定按 2013 走；它的费用行名与总键要按 2004 那套（引擎/文书都按体系分派）。
    """
    return {"jx-2008-2004": "2008",
            "jx-2013-2004": "2013",
            "jx-2013-2017": "2013",
            "jx-2024-pending": "2024"}.get(system_id, "")


def _display_status(system_id: str, result, total_ok: bool) -> str:
    """gate() 不可用时的兜底状态：2013/2017/2024 一律待核实；2008 缺源不许标成功。"""
    if system_id in ("jx-2013-2017", "jx-2024-pending"):
        return "待核实"
    return str(result.status) if total_ok else "不出数"


def _fallback_reasons(result) -> list[str]:
    """gate() 不可用时的兜底原因（正常情况下走 gate()，这里是同一批事实的自述）。"""
    out: list[str] = []
    if result.missing:
        out.append("缺项 %d 条（定额号查不到，按不猜处理）" % len(result.missing))
    if result.missing_items:
        out.append("按 0 计（程序行在、源行 rate/base 为空）：" + "、".join(result.missing_items))
    if result.fee_missing:
        out.append("缺源费项：%s" % "、".join(sorted(result.fee_missing)))
    return out
