#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Checked-in, standard-library-only, read-only A0-3 precheck probes.

A negative business finding (for example missing M2) is a successful probe and
exits 0. Only an inability to run/parse a probe exits nonzero. No product module
is imported and every SQLite connection uses mode=ro.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.machinery
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

SAMPLE_DB = Path("out/projects/real/白改黑-合盛路/project.db")
PRECHECK_SECTIONS = {
    "A0 门禁总表", "M2 契约核对", "复核人登记", "合同口径登记",
    "NAS 与本地资料盘点", "full 门禁", "九栏 A0 阶段复盘", "签署栏", "自审与 Concerns",
}
REPORT_SECTIONS = {
    "状态与结论", "M2 契约核对", "复核人登记", "合同口径登记",
    "NAS 与本地资料盘点", "full 门禁", "九栏 A0 复盘", "解除阻塞清单", "Concerns 与自审",
}
NINE_PART_LABELS = (
    "目标", "实际", "未完成", "指标前→后", "证据", "阻塞", "口径变化", "是否放行", "计划更新",
)


def _interpreter() -> str:
    return str(Path(sys.executable).resolve())


def _readonly_connection(db: Path) -> sqlite3.Connection:
    # Path.as_uri percent-encodes Chinese and spaces; mode=ro forbids creation/writes.
    return sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)


def _schema(db: Path) -> dict[str, Any]:
    with _readonly_connection(db) as conn:
        user_version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        columns = {
            table: [row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')]
            for table in tables
        }
        project_rows: list[dict[str, Any]] = []
        if "project" in columns:
            cursor = conn.execute("SELECT * FROM project ORDER BY rowid")
            names = [item[0] for item in cursor.description]
            project_rows = [dict(zip(names, row)) for row in cursor.fetchall()]
    return {
        "interpreter": _interpreter(),
        "db": str(db.resolve()),
        "user_version": user_version,
        "tables": tables,
        "columns": columns,
        "project_rows": project_rows,
        # Supersedes the ambiguous legacy HAS_REPOSITORY_TABLE value.
        "repository_table_present": any("repository" in table.lower() for table in tables),
    }


def run_schema(db: Path) -> dict[str, Any]:
    return _schema(db)


def run_m2(root: Path) -> dict[str, Any]:
    root = root.resolve()
    model_dir = root / "tools/model"
    model_files = sorted(path.name for path in model_dir.glob("*.py")) if model_dir.is_dir() else []
    module_path = model_dir / "project_repository.py"
    # PathFinder checks discoverability without importing product code (or opening a DB).
    spec = importlib.machinery.PathFinder.find_spec("tools.model.project_repository", [str(root)])
    sample_db = root / SAMPLE_DB
    if sample_db.is_file():
        schema = _schema(sample_db)
    else:
        schema = {"db": str(sample_db.resolve()), "tables": [], "columns": {}}
    tables = set(schema["tables"])
    project_columns = set(schema["columns"].get("project", []))
    boq_columns = set(schema["columns"].get("boq_item", []))
    subitem_columns = set(schema["columns"].get("boq_subitem", []))
    checks = {
        "repository_module_file": module_path.is_file(),
        "repository_module_importable": spec is not None,
        "project_schema_version_column": "schema_version" in project_columns,
        "project_profession_column": "profession" in project_columns,
        "project_contract_type_column": "contract_type" in project_columns,
        "project_revision_column": "revision" in project_columns,
        "pricing_run_table": "pricing_run" in tables,
        "source_identity_table": "source_identity" in tables,
        "boq_exact_qty_columns": {"quantity_status", "qty_num", "qty_den"} <= boq_columns,
        "subitem_line_no_column": "line_no" in subitem_columns,
        "subitem_exact_content_columns": {"content_num", "content_den"} <= subitem_columns,
    }
    return {
        "interpreter": _interpreter(),
        "root": str(root),
        "sample_db": schema["db"],
        "model_files": model_files,
        "checks": dict(sorted(checks.items())),
        "m2_core_present": all(checks.values()),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def run_inventory(root: Path, manifest_path: Path) -> dict[str, Any]:
    root_resolved = root.resolve()
    manifest = _load_json(manifest_path)
    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise ValueError("manifest.files must be a list")
    mismatches: list[dict[str, Any]] = []
    verified_files = 0
    verified_bytes = 0
    seen: set[str] = set()
    for entry in entries:
        relative = entry["path"]
        if relative in seen:
            mismatches.append({"path": relative, "fields": ["duplicate_manifest_entry"]})
            continue
        seen.add(relative)
        relative_path = Path(relative)
        if relative_path.is_absolute() or ".." in relative_path.parts:
            mismatches.append({"path": relative, "fields": ["path_outside_root"]})
            continue
        candidate = (root_resolved / relative_path).resolve()
        if not candidate.is_relative_to(root_resolved):
            mismatches.append({"path": relative, "fields": ["path_outside_root"]})
            continue
        path = candidate
        if not path.is_file():
            mismatches.append({"path": relative, "fields": ["missing"]})
            continue
        actual_bytes = path.stat().st_size
        actual_hash = _sha256(path)
        fields = [field for field, actual, expected in (
            ("bytes", actual_bytes, entry.get("bytes")),
            ("sha256", actual_hash, entry.get("sha256")),
        ) if actual != expected]
        if fields:
            mismatches.append({
                "path": relative, "fields": fields,
                "actual_bytes": actual_bytes, "expected_bytes": entry.get("bytes"),
                "actual_sha256": actual_hash, "expected_sha256": entry.get("sha256"),
            })
        else:
            verified_files += 1
            verified_bytes += actual_bytes
    actual_paths = {
        str(path.relative_to(root_resolved))
        for path in root_resolved.rglob("*") if path.is_file()
    }
    for relative in sorted(actual_paths - seen):
        mismatches.append({"path": relative, "fields": ["unlisted"]})
    return {
        "interpreter": _interpreter(),
        "root": str(root_resolved),
        "manifest": str(manifest_path.resolve()),
        "manifest_file_count": manifest.get("file_count"),
        "verified_files": verified_files,
        "verified_bytes": verified_bytes,
        "mismatches": mismatches,
        "inventory_verify": not mismatches and verified_files == manifest.get("file_count"),
    }


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def run_report(
    precheck: Path, report: Path, progress: Path, full: Path, manifest: Path,
) -> dict[str, Any]:
    precheck_text, report_text, progress_text = map(_read, (precheck, report, progress))
    full_summary = _load_json(full)
    manifest_data = _load_json(manifest)
    required_missing: list[str] = []
    for label, path, text, sections in (
        ("precheck", precheck, precheck_text, PRECHECK_SECTIONS),
        ("report", report, report_text, REPORT_SECTIONS),
    ):
        for section in sorted(sections):
            if not re.search(rf"^##\s+\d+\.\s+{re.escape(section)}\s*$", text, re.MULTILINE):
                required_missing.append(f"{label}:section:{section}")
        if "BLOCKED" not in text:
            required_missing.append(f"{label}:A0 BLOCKED")
    if not re.search(r"Status:\s*BLOCKED", report_text):
        required_missing.append("report:Status BLOCKED")

    nine_part_missing: list[str] = []
    for number, label in enumerate(NINE_PART_LABELS, 1):
        if not re.search(rf"^{number}\.\s+\*\*{re.escape(label)}\*\*", report_text, re.MULTILINE):
            nine_part_missing.append(label)

    file_count = manifest_data.get("file_count")
    total_bytes = manifest_data.get("total_bytes")
    src_count = manifest_data.get("src_file_count")
    inventory_documents_match = all(
        str(file_count) in text and str(total_bytes) in text.replace(",", "")
        for text in (precheck_text, report_text)
    )
    inventory_ok = (
        isinstance(file_count, int) and isinstance(total_bytes, int)
        and isinstance(src_count, int) and inventory_documents_match
    )
    inventory = {
        "manifest_file_count": file_count,
        "manifest_total_bytes": total_bytes,
        "manifest_src_file_count": src_count,
        "documents_match": inventory_documents_match,
        "verify": inventory_ok,
    }

    passed, skipped = full_summary.get("passed"), full_summary.get("skipped")
    exit_code, marker = full_summary.get("capture_exit"), full_summary.get("tests_marker")
    full_counts_match = (
        isinstance(passed, int) and isinstance(skipped, int)
        and all(
            f"{passed} passed" in text and f"{skipped} skipped" in text
            for text in (precheck_text, report_text)
        )
    )
    full_ok = (
        isinstance(passed, int) and isinstance(skipped, int)
        and exit_code == 0 and marker == "TESTS=PASS" and full_counts_match
    )
    full_result = {
        "passed": passed, "skipped": skipped, "capture_exit": exit_code,
        "tests_marker": marker, "documents_match": full_counts_match, "verify": full_ok,
    }
    current_progress = progress_text.split("## 当前阶段", 1)[-1].split("\n## ", 1)[0]
    progress_a0_blocked = bool(
        re.search(r"A0[^\n]*BLOCKED", current_progress)
        and "不得进入 A1" in current_progress
    )
    report_verify = not (
        required_missing or nine_part_missing or not inventory_ok or not full_ok
        or not progress_a0_blocked
    )
    return {
        "interpreter": _interpreter(),
        "required_missing": required_missing,
        "nine_part_missing": nine_part_missing,
        "inventory": inventory,
        "full": full_result,
        "progress_a0_blocked": progress_a0_blocked,
        "report_verify": report_verify,
    }


def _emit(result: dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    m2 = subparsers.add_parser("m2", help="probe M2 repository and legacy sample schema")
    m2.add_argument("--root", type=Path, required=True)
    schema = subparsers.add_parser("schema", help="read-only SQLite schema inventory")
    schema.add_argument("--db", type=Path, required=True)
    inventory = subparsers.add_parser("inventory", help="verify files against a manifest")
    inventory.add_argument("--root", type=Path, required=True)
    inventory.add_argument("--manifest", type=Path, required=True)
    report = subparsers.add_parser("report", help="validate A0 report evidence and consistency")
    report.add_argument("--precheck", type=Path, required=True)
    report.add_argument("--report", type=Path, required=True)
    report.add_argument("--progress", type=Path, required=True)
    report.add_argument("--full-summary", type=Path, required=True)
    report.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "m2":
            result = run_m2(args.root)
        elif args.command == "schema":
            result = run_schema(args.db)
        elif args.command == "inventory":
            result = run_inventory(args.root, args.manifest)
        else:
            result = run_report(args.precheck, args.report, args.progress, args.full_summary, args.manifest)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        _emit({"interpreter": _interpreter(), "probe_error": f"{type(exc).__name__}: {exc}"})
        return 2
    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
