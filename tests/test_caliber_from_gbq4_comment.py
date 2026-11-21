# -*- coding: utf-8 -*-
"""D1 修法：体系识别改成直读 .GBQ4 外层 ZIP 注释（两轴齐全才算）。

实测（Chief + 计价测试 各自独立读过，19#楼室外钢梯，279 字节 GBK）：
    BQAccordingAs=工程量清单项目计量规范(2013-江西)      ← 清单轴
    AccordingAs=江西省建筑装饰装修工程消耗量定额及统一基价表(2004)  ← 定额轴
    Trade=金属结构制作安装工程  TaxMethod=增值税
⇒ 「2013 清单 + 2004 定额」，登记为 jx-2013-2004；专业也不是建筑工程，是金属结构制作安装工程。

原来 detect_caliber 只扫表头，对 .GBQ4 与 .xls 都返回 None（D1 根因）。
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from tools.engine.system_registry import system_id_from_caliber
from tools.import_.gbq_source import (
    caliber_from_axes, detect_caliber, find_sidecar_gbq4, read_gbq4_axes, read_gbq4_comment,
)

COMMENT = (
    "[PrivateData]\r\nEncrypt=0\r\n[General]\r\nVersion=4.200.16.6019\r\nRegion=江西\r\n"
    "BQAccordingAs=工程量清单项目计量规范(2013-江西)\r\n"
    "AccordingAs=江西省建筑装饰装修工程消耗量定额及统一基价表(2004)\r\n"
    "Trade=金属结构制作安装工程\r\nTaxMethod=增值税\r\nProjectAmount=72972.81"
)


def _gbq4(path: Path, comment: str = COMMENT) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Config/GBQ/Config.ini", "[General]\r\nRegion=江西\r\n")
        archive.comment = comment.encode("gbk")
    return path


def test_comment_is_read_as_gbk(tmp_path):
    src = _gbq4(tmp_path / "19#楼室外钢梯.GBQ4")
    assert "工程量清单项目计量规范(2013-江西)" in read_gbq4_comment(str(src))


def test_axes_are_parsed(tmp_path):
    src = _gbq4(tmp_path / "19#楼室外钢梯.GBQ4")
    axes = read_gbq4_axes(str(src))
    assert "2013" in axes["BQAccordingAs"]
    assert "2004" in axes["AccordingAs"]
    assert axes["Trade"] == "金属结构制作安装工程"
    assert axes["TaxMethod"] == "增值税"


def test_caliber_is_mixed_and_maps_to_fourth_system(tmp_path):
    src = _gbq4(tmp_path / "19#楼室外钢梯.GBQ4")
    caliber = detect_caliber(str(src))
    assert caliber == "2013清单+2004定额", caliber
    assert system_id_from_caliber(caliber) == "jx-2013-2004"


def test_xls_reads_sidecar_gbq4(tmp_path):
    """导出件 .xls 本身没有注释：去同目录同名 .GBQ4 旁路读。"""
    _gbq4(tmp_path / "19#楼室外钢梯.GBQ4")
    fake_xls = tmp_path / "19#楼室外钢梯.xls"
    fake_xls.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")   # OLE2 头，内容不必可读
    assert find_sidecar_gbq4(str(fake_xls)) is not None
    assert detect_caliber(str(fake_xls)) == "2013清单+2004定额"


def test_2008_comment_gives_2008(tmp_path):
    comment = COMMENT.replace("(2013-江西)", "(2008-江西)")
    src = _gbq4(tmp_path / "老件.GBQ4", comment)
    assert detect_caliber(str(src)) == "2008"
    assert system_id_from_caliber("2008") == "jx-2008-2004"


def test_missing_axis_returns_none(tmp_path):
    """只有清单轴、没有定额轴 → 不拼口径，返回 None（上层报「体系靠推断·待核实」）。"""
    comment = "BQAccordingAs=工程量清单项目计量规范(2013-江西)"
    src = _gbq4(tmp_path / "缺轴.GBQ4", comment)
    assert caliber_from_axes(read_gbq4_axes(str(src))) is None


def test_non_zip_file_is_safe(tmp_path):
    junk = tmp_path / "x.GBQ4"
    junk.write_bytes(b"not a zip")
    assert read_gbq4_comment(str(junk)) == ""


def test_reason_when_no_comment_is_readable(tmp_path):
    """判不出体系时必须带原因：界面据此写「体系靠人选·待核实」，不能默认成某一套。"""
    from tools.import_.gbq_source import detect_caliber_ex

    fake_xls = tmp_path / "19#楼室外钢梯.xls"
    fake_xls.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    caliber, reason = detect_caliber_ex(str(fake_xls))
    assert caliber is None
    assert "体系靠人选·待核实" in reason, reason


def test_reason_when_axes_complete(tmp_path):
    from tools.import_.gbq_source import detect_caliber_ex

    src = _gbq4(tmp_path / "19#楼室外钢梯.GBQ4")
    caliber, reason = detect_caliber_ex(str(src))
    assert caliber == "2013清单+2004定额"
    assert "外层注释" in reason and "2004" in reason


def test_gbq6_axes_come_from_config_ini_not_zip_comment():
    """GBQ6/7：轴在容器内 GSPFiles/Config.ini（与 GBQ4 的外层 comment 相反）。"""
    import glob

    from tools.engine.system_registry import system_id_from_caliber
    from tools.import_.gbq_source import detect_caliber_ex, read_gbq6_axes

    samples = sorted(glob.glob(str(Path(r"D:\dsh\计价软件\samples\GBQ样本") / "*.GBQ6")))
    if not samples:
        import pytest
        pytest.skip("本机无 GBQ6 样本")
    axes = read_gbq6_axes(samples[0])
    assert "13清单" in axes.get("BQAccordingAs", ""), axes
    assert "JiangXi2017" in axes.get("AccordingAs", ""), axes
    caliber, reason = detect_caliber_ex(samples[0])
    assert caliber == "2013", (caliber, reason)
    assert system_id_from_caliber(caliber) == "jx-2013-2017"
    assert "GSPFiles/Config.ini" in reason
