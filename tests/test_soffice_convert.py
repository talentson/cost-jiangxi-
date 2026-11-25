# -*- coding: utf-8 -*-
"""LibreOffice 转换边界：成功/失败/超时/缺件四态。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app import soffice_convert as sc


def test_find_soffice_prefers_env(monkeypatch):
    monkeypatch.setenv("SOFFICE_PATH", r"C:\fake\soffice.com")
    assert sc.find_soffice() == r"C:\fake\soffice.com"


def test_convert_raises_when_binary_missing(monkeypatch, tmp_path):
    def boom():
        raise sc.SofficeNotFound("no soffice")

    monkeypatch.setattr(sc, "find_soffice", boom)
    with pytest.raises(sc.SofficeNotFound):
        sc.convert("a.xlsx", "ods", str(tmp_path))


def test_convert_raises_on_nonzero_returncode(monkeypatch, tmp_path):
    src = tmp_path / "a.xlsx"
    src.write_bytes(b"x")
    monkeypatch.setattr(sc, "find_soffice", lambda: "soffice.com")
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "boom"),
    )
    with pytest.raises(sc.SofficeError) as ei:
        sc.convert(str(src), "ods", str(tmp_path))
    assert "boom" in str(ei.value)


def test_convert_raises_when_output_missing(monkeypatch, tmp_path):
    src = tmp_path / "a.xlsx"
    src.write_bytes(b"x")
    monkeypatch.setattr(sc, "find_soffice", lambda: "soffice.com")
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""),
    )
    with pytest.raises(sc.SofficeError) as ei:
        sc.convert(str(src), "ods", str(tmp_path))
    assert "产物" in str(ei.value)


def test_convert_raises_on_timeout(monkeypatch, tmp_path):
    src = tmp_path / "a.xlsx"
    src.write_bytes(b"x")
    monkeypatch.setattr(sc, "find_soffice", lambda: "soffice.com")

    def timeout(*a, **k):
        raise subprocess.TimeoutExpired(a, 1)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(sc.SofficeError) as ei:
        sc.convert(str(src), "ods", str(tmp_path))
    assert "超时" in str(ei.value)


@pytest.mark.integration
def test_convert_real_xlsx_to_ods_with_cn_space_path(tmp_path):
    from openpyxl import Workbook

    src = tmp_path / "样本 表.xlsx"
    wb = Workbook()
    wb.active["A1"] = "测试"
    wb.save(src)

    out = sc.convert(str(src), "ods", str(tmp_path))

    assert Path(out).is_file()
    assert Path(out).stat().st_size > 0
    assert Path(out).suffix == ".ods"
