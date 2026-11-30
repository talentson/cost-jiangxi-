# -*- coding: utf-8 -*-
"""测试分层契约：marker 必须注册，fast 层不得收集 integration/slow。"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.slow
def test_markers_registered():
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "--markers"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    assert "@pytest.mark.integration" in r.stdout
    assert "@pytest.mark.slow" in r.stdout


@pytest.mark.slow
def test_fast_tier_excludes_integration():
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "--collect-only",
         "-m", "not integration and not slow"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr[-1000:]
    assert "test_soffice_convert.py::test_convert_real_xlsx_to_ods_with_cn_space_path" not in r.stdout
    assert "test_app_api.py::test_pipeline_creates_xlsx_ods_pdf" not in r.stdout


def test_collect_only_tier_contract():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "test.ps1"

    def collect(tier: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
             "-Tier", tier, "-CollectOnly"],
            cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60,
        )

    fast = collect("fast")
    assert fast.returncode == 0, fast.stdout + fast.stderr
    assert "72 tests collected" in fast.stdout, fast.stdout + fast.stderr

    core = collect("core")
    assert core.returncode == 0, core.stdout + core.stderr
    assert "tests/test_test_tiers.py::test_markers_registered" in core.stdout, core.stdout + core.stderr
    assert "test_app_api.py::test_pipeline_creates_xlsx_ods_pdf" not in core.stdout, core.stdout + core.stderr

    full = collect("full")
    assert full.returncode == 0, full.stdout + full.stderr
    collected = re.search(r"(\d+) tests collected", full.stdout)
    assert collected is not None, full.stdout + full.stderr
    assert int(collected.group(1)) >= 900, full.stdout + full.stderr
