# -*- coding: utf-8 -*-
"""T-20261122-004 §3：GBQ6 件内出现两个不同定额库代号时，不许静默取第一个。

背景（`out/qa/T-20261122-001_调查证据.md` §二.5 第 3 条）：
`read_gbq6_axes` 原来遍历 `[N]` 段，`ClassificationID` 一旦不等于清单轴就把第一个值
当定额轴并 `break`。若一份件里出现两个不同库代号（等于一份工程混了两套定额），
它会静默取第一个，上层完全看不出冲突——这属于「用假状态换掉真缺口」。

本测试钉三件事：
  1. 单代号路径**保持原行为**（`AccordingAs` 照旧、`detect_caliber_ex` 照旧给口径）；
  2. 多代号路径必须**报冲突**：不设 `AccordingAs`、给出 `AccordingAsConflict`，
     `detect_caliber_ex` 返回 None + 明确写冲突的原文，`detect_caliber` 返回 None；
  3. 真实 5 本 `.GBQ6` 仍是单代号（回归绊线，样本不在时跳过）。
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from tools.import_.gbq_source import (
    caliber_from_axes, detect_caliber, detect_caliber_ex, read_gbq6_axes,
)

SAMPLES = Path("samples/GBQ样本")
BILL_AXIS = "江西13清单规范XML3.3标准"


def _ini(quota_codes: list[str], bill_axis: str = BILL_AXIS) -> str:
    """造一份与真实件同形的 GSPFiles/Config.ini（GBK 落盘时由调用方编码）。"""
    lines = ["[BidTemplate]"]
    lines += ["Region=JiangXi", "ClassificationID=%s" % bill_axis, "BidHashIdent=BidHash", ""]
    for i, code in enumerate(quota_codes, start=2):
        lines += ["[%d]" % i, "HashValue=71E6", "ClassificationID=%s" % code,
                  "Region=JiangXi", "FuncDataHash=9A90", ""]
    return "\r\n".join(lines)


def _gbq6(path: Path, ini_text: str) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Overview.ini",
                         "[General]\r\nVersion=6.4100.16.103\r\nRegion=JiangXi\r\n"
                         "TaxMethod=1\r\nProjectAmount=16845346.19\r\n".encode("gbk"))
        archive.writestr("GSPFiles/Config.ini", ini_text.encode("gbk"))
        archive.writestr("GSPFiles/GBQ_2.GSP", b"\x00")
    return path


# ------------------------------------------------------- ① 单代号：原行为不变

def test_single_quota_code_keeps_old_behaviour(tmp_path):
    src = _gbq6(tmp_path / "single.GBQ6", _ini(["JiangXi2017", "JiangXi2017", "JiangXi2017"]))
    axes = read_gbq6_axes(str(src))
    assert axes.get("AccordingAs") == "JiangXi2017"
    assert "AccordingAsConflict" not in axes, axes
    assert caliber_from_axes(axes) == "2013"
    caliber, why = detect_caliber_ex(str(src))
    assert caliber == "2013", why
    assert "JiangXi2017" in why and "冲突" not in why


def test_section_equal_to_bill_axis_is_not_counted_as_quota_code(tmp_path):
    """有个 `[N]` 段写着清单轴本身时，不能把它当第二个定额库代号去触发冲突。"""
    ini = _ini(["JiangXi2017"]).replace(
        "[3]\r\nHashValue=71E6\r\nClassificationID=JiangXi2017",
        "[3]\r\nHashValue=71E6\r\nClassificationID=%s" % BILL_AXIS)
    src = _gbq6(tmp_path / "echo.GBQ6", ini)
    axes = read_gbq6_axes(str(src))
    assert axes.get("AccordingAs") == "JiangXi2017"
    assert "AccordingAsConflict" not in axes, axes


# ------------------------------------------------------- ② 多代号：必须报冲突

def test_two_quota_codes_are_reported_as_conflict(tmp_path):
    src = _gbq6(tmp_path / "two.GBQ6", _ini(["JiangXi2017", "JiangXi2004", "JiangXi2017"]))
    axes = read_gbq6_axes(str(src))
    assert "AccordingAs" not in axes, "冲突时不许给出单一定额轴：%r" % axes
    conflict = axes.get("AccordingAsConflict", "")
    assert "JiangXi2004" in conflict and "JiangXi2017" in conflict, axes
    # 顺序无关，但每个代号只能出现一次
    assert conflict.count("JiangXi2017") == 1 and conflict.count("JiangXi2004") == 1, conflict


def test_conflict_reaches_detect_caliber_with_reason(tmp_path):
    src = _gbq6(tmp_path / "two2.GBQ6", _ini(["JiangXi2017", "JiangXi2004"]))
    caliber, why = detect_caliber_ex(str(src))
    assert caliber is None, "冲突件不许判出体系：%r" % caliber
    assert "冲突" in why, why
    assert "JiangXi2004" in why and "JiangXi2017" in why, why
    assert "待核实" in why, why
    assert detect_caliber(str(src)) is None


def test_conflict_is_not_reported_as_missing_axis(tmp_path):
    """冲突件的原因必须是「冲突」，不能退化成「两轴不全」——那是两种不同的缺口。"""
    src = _gbq6(tmp_path / "two3.GBQ6", _ini(["JiangXi2017", "JiangXi2004"]))
    _caliber, why = detect_caliber_ex(str(src))
    assert "两轴不全" not in why, why


# ------------------------------------------------------- ③ 真实样本仍是单代号

def test_real_gbq6_samples_are_single_valued():
    files = sorted(SAMPLES.glob("*.GBQ6"))
    if not files:
        pytest.skip("样本目录不在：%s" % SAMPLES)
    for p in files:
        axes = read_gbq6_axes(str(p))
        assert "AccordingAsConflict" not in axes, "%s 出现多个定额库代号：%r" % (p.name, axes)
        assert axes.get("AccordingAs"), "%s 读不到定额轴：%r" % (p.name, axes)


if __name__ == "__main__":       # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
