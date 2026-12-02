# -*- coding: utf-8 -*-
"""Focused regression tests for the checked-in A0-3 read-only probes."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

from tools.qa import a0_3_precheck_probes as probes


def test_schema_reports_repository_table_absent_explicitly(tmp_path: Path) -> None:
    db = tmp_path / "legacy.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO project (name) VALUES ('sample')")

    result = probes.run_schema(db)

    assert result["repository_table_present"] is False
    assert result["user_version"] == 0
    assert result["tables"] == ["project"]
    assert result["columns"] == {"project": ["id", "name"]}
    assert result["project_rows"] == [{"id": 1, "name": "sample"}]
    assert "HAS_REPOSITORY_TABLE" not in result


def test_inventory_detects_changed_file_hash(tmp_path: Path) -> None:
    root = tmp_path / "sample"
    root.mkdir()
    sample = root / "project.db"
    sample.write_bytes(b"original")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "file_count": 1,
        "total_bytes": 8,
        "files": [{
            "path": "project.db",
            "bytes": 8,
            "sha256": probes.hashlib.sha256(b"original").hexdigest(),
        }],
    }), encoding="utf-8")
    sample.write_bytes(b"modified")

    result = probes.run_inventory(root, manifest)

    assert result["verified_files"] == 0
    assert result["verified_bytes"] == 0
    assert result["inventory_verify"] is False
    assert len(result["mismatches"]) == 1
    assert result["mismatches"][0]["path"] == "project.db"
    assert "sha256" in result["mismatches"][0]["fields"]


def _write_outside_inventory_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    root = tmp_path / "sample"
    root.mkdir()
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    return root, outside, tmp_path / "manifest.json"


def test_inventory_rejects_absolute_path_without_hashing_external_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, outside, manifest = _write_outside_inventory_fixture(tmp_path)
    manifest.write_text(json.dumps({
        "file_count": 1,
        "files": [{
            "path": str(outside.resolve()),
            "bytes": 7,
            "sha256": probes.hashlib.sha256(b"outside").hexdigest(),
        }],
    }), encoding="utf-8")
    hashed_paths: list[Path] = []
    original_sha256 = probes._sha256

    def record_sha256(path: Path) -> str:
        hashed_paths.append(path)
        return original_sha256(path)

    monkeypatch.setattr(probes, "_sha256", record_sha256)

    result = probes.run_inventory(root, manifest)

    assert result["verified_files"] == 0
    assert result["verified_bytes"] == 0
    assert result["inventory_verify"] is False
    assert result["mismatches"] == [{
        "path": str(outside.resolve()), "fields": ["path_outside_root"],
    }]
    assert hashed_paths == []


def test_inventory_rejects_parent_traversal_without_hashing_external_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, outside, manifest = _write_outside_inventory_fixture(tmp_path)
    manifest.write_text(json.dumps({
        "file_count": 1,
        "files": [{
            "path": "../outside.bin",
            "bytes": 7,
            "sha256": probes.hashlib.sha256(b"outside").hexdigest(),
        }],
    }), encoding="utf-8")
    hashed_paths: list[Path] = []
    original_sha256 = probes._sha256

    def record_sha256(path: Path) -> str:
        hashed_paths.append(path)
        return original_sha256(path)

    monkeypatch.setattr(probes, "_sha256", record_sha256)

    result = probes.run_inventory(root, manifest)

    assert result["verified_files"] == 0
    assert result["verified_bytes"] == 0
    assert result["inventory_verify"] is False
    assert result["mismatches"] == [{
        "path": "../outside.bin", "fields": ["path_outside_root"],
    }]
    assert hashed_paths == []


def _write_report_fixture(tmp_path: Path) -> dict[str, Path]:
    paths = {
        "precheck": tmp_path / "precheck.md",
        "report": tmp_path / "report.md",
        "progress": tmp_path / "progress.md",
        "full": tmp_path / "full.json",
        "manifest": tmp_path / "manifest.json",
    }
    paths["precheck"].write_text(
        "# A0 开工前置核查\n\n" + "\n".join(
            f"## {number}. {section}" for number, section in enumerate([
                "A0 门禁总表", "M2 契约核对", "复核人登记", "合同口径登记",
                "NAS 与本地资料盘点", "full 门禁", "九栏 A0 阶段复盘", "签署栏", "自审与 Concerns",
            ], 1)) + "\nA0 放行 **BLOCKED**。\n"
        "47 files/4,067,958 bytes/src=0\n948 passed / 2 skipped\n", encoding="utf-8")
    report_headings = "\n".join(
        f"## {number}. {title}" for number, title in [
            (1, "状态与结论"), (3, "M2 契约核对"), (4, "复核人登记"),
            (5, "合同口径登记"), (6, "NAS 与本地资料盘点"), (7, "full 门禁"),
            (8, "九栏 A0 复盘"), (9, "解除阻塞清单"), (10, "Concerns 与自审"),
        ])
    nine_parts = "\n".join(f"{number}. **{label}**" for number, label in enumerate([
        "目标", "实际", "未完成", "指标前→后", "证据", "阻塞", "口径变化", "是否放行", "计划更新",
    ], 1))
    paths["report"].write_text(
        f"# Task A0-3 报告\n\n**Status: BLOCKED（A0 门禁）**\n\n{report_headings}\n\n"
        f"{nine_parts}\n\n47 files/4,067,958 bytes/src=0\n948 passed / 2 skipped\n", encoding="utf-8")
    paths["progress"].write_text(
        "## 当前阶段\nA0-3 核查完成，**A0 门禁为 BLOCKED**，不得进入 A1。\n", encoding="utf-8")
    paths["full"].write_text(json.dumps({
        "passed": 948, "skipped": 2, "capture_exit": 0, "tests_marker": "TESTS=PASS",
    }), encoding="utf-8")
    paths["manifest"].write_text(json.dumps({
        "file_count": 47, "total_bytes": 4067958, "src_file_count": 0,
        "files": [],
    }), encoding="utf-8")
    return paths


def test_report_probe_fails_when_a0_blocked_removed(tmp_path: Path) -> None:
    paths = _write_report_fixture(tmp_path)
    assert probes.run_report(**paths)["report_verify"] is True
    paths["precheck"].write_text(
        paths["precheck"].read_text(encoding="utf-8").replace("BLOCKED", "PASS"),
        encoding="utf-8")

    result = probes.run_report(**paths)

    assert result["report_verify"] is False
    assert "precheck:A0 BLOCKED" in result["required_missing"]


def test_negative_m2_result_is_successful_probe(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = probes.main(["m2", "--root", str(tmp_path)])

    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert code == 0
    assert result["m2_core_present"] is False
    assert result["checks"]["repository_module_file"] is False
    assert set(result["checks"]) == {
        "repository_module_file", "repository_module_importable",
        "project_schema_version_column", "project_profession_column",
        "project_contract_type_column", "project_revision_column",
        "pricing_run_table", "source_identity_table", "boq_exact_qty_columns",
        "subitem_line_no_column", "subitem_exact_content_columns",
    }
    # 探针写的是「解析后的解释器路径」（tools/qa/a0_3_precheck_probes._interpreter）。
    # 直接用 sys.executable 比会随调用方式漂：`./.venv/Scripts/python.exe` 这种相对
    # 调用会在里面留下 `软件\.\.venv\...` 的 `\.` 段，绝对路径调用则没有——
    # 同一台机器同一条用例一时红一时绿。比较前先归一，断言的仍是「同一个解释器」。
    assert result["interpreter"] == str(Path(sys.executable).resolve())
    assert Path(result["interpreter"]).samefile(Path(sys.executable))
    assert Path(result["sample_db"]).parts[-5:] == (
        "out", "projects", "real", "白改黑-合盛路", "project.db")
    assert not (tmp_path / "out").exists()


def test_cli_output_is_deterministic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first_code = probes.main(["m2", "--root", str(tmp_path)])
    first = capsys.readouterr().out
    second_code = probes.main(["m2", "--root", str(tmp_path)])
    second = capsys.readouterr().out
    assert first_code == second_code == 0
    assert first == second
