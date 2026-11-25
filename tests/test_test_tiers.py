# -*- coding: utf-8 -*-
"""测试分层契约：marker 必须注册，fast 层不得收集 integration/slow。"""
from __future__ import annotations

import subprocess
import sys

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
