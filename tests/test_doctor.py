# -*- coding: utf-8 -*-
"""Task 1：环境自检 doctor 的接口测试。

纪律（Task 0 明确）：doctor **只报版本读数，不做等值断言**。
本文件只断言「键存在 / 类型对 / 全绿为 True / 缺失项的降级表现」，
任何依赖升级导致的版本数值变化都不应让 doctor 变红。
"""
from __future__ import annotations

import importlib
import json

import pytest

# 基线实测可 import 的五个库（键名按 brief 的写法）
LIBRARY_KEYS = ("rapidfuzz", "openpyxl", "pymupdf", "python-docx", "rapidocr_onnxruntime")

DB_KEYS = {
    "out/sjms_quota.sqlite",
    "out/信息价/info_price.sqlite",
    "out/gld.sqlite",
    "out/gld_derived.sqlite",
}


def _doctor():
    return importlib.import_module("tools.engine.doctor")


@pytest.fixture(autouse=True)
def _hermetic_temp(monkeypatch, tmp_path):
    """把 TEMP/TMP 钉在 pytest 的 tmp_path 上。

    评审 Important 1：原先用例断言的是「ambient TEMP 可写」，不带 TEMP 的 runner
    （IDE / CI / 别人跑全量回归）会误红。doctor 的读数是环境相关量，测试必须先
    把环境钉住，再去断言读数。
    """
    monkeypatch.setenv("TEMP", str(tmp_path))
    monkeypatch.setenv("TMP", str(tmp_path))


def test_doctor_reports_all_green():
    r = _doctor().check()
    assert r["全绿"] is True
    assert "rapidfuzz" in r["库"] and "openpyxl" in r["库"]
    assert r["数据库"]["out/sjms_quota.sqlite"] is True


def test_result_has_exactly_the_five_agreed_keys():
    assert set(_doctor().check()) == {"解释器", "库", "数据库", "临时目录", "全绿"}


def test_interpreter_reports_version_path_and_floor():
    info = _doctor().check()["解释器"]
    assert isinstance(info["版本"], str)
    assert info["版本"].count(".") == 2, info["版本"]
    assert info["路径"]
    assert info["满足下限"] is True


def test_every_library_reports_a_non_empty_version_string():
    libs = _doctor().check()["库"]
    for name in LIBRARY_KEYS:
        assert name in libs, name
        assert isinstance(libs[name], str) and libs[name].strip(), (name, libs[name])
    assert "缺失" not in libs.values()


def test_four_databases_are_all_openable():
    dbs = _doctor().check()["数据库"]
    assert set(dbs) == DB_KEYS
    assert all(v is True for v in dbs.values()), dbs


def test_temp_dir_is_reported_writable(tmp_path):
    t = _doctor().check()["临时目录"]
    assert t["路径"] == str(tmp_path), t["路径"]
    assert t["可写"] is True


def test_missing_database_is_reported_false_instead_of_raising():
    r = _doctor().check(db_paths=["out/__no_such_db__.sqlite"])
    assert r["数据库"] == {"out/__no_such_db__.sqlite": False}
    assert r["全绿"] is False


def test_missing_library_is_listed_as_missing_but_keeps_green(monkeypatch):
    doctor = _doctor()
    extra = ("__no_such_lib__", "__no_such_lib__", "__no_such_lib__")
    monkeypatch.setattr(doctor, "LIBRARIES", tuple(doctor.LIBRARIES) + (extra,))
    r = doctor.check()
    assert r["库"]["__no_such_lib__"] == "缺失"
    assert r["全绿"] is True


def test_main_prints_json_and_exits_zero(capsys):
    doctor = _doctor()
    assert doctor.main([]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["全绿"] is True


def test_unwritable_temp_dir_turns_red(monkeypatch, tmp_path):
    """Important 2①：临时目录不可写必须拉红「全绿」，且读数如实标记。"""
    doctor = _doctor()
    missing = tmp_path / "__no_such_temp_dir__"
    monkeypatch.setenv("TEMP", str(missing))
    monkeypatch.setenv("TMP", str(missing))
    r = doctor.check()
    assert r["临时目录"]["可写"] is False, r["临时目录"]
    assert r["全绿"] is False


def test_temp_dir_falls_back_to_system_default_when_unset(monkeypatch):
    """终审 fix 3：TEMP/TMP 都没设时回落 ``tempfile.gettempdir()``。

    没设环境变量不等于临时目录不可用。原先只读 TEMP/TMP，没设的机器上第一步就
    判「临时目录不可写」，整条演示死在第 1 步。
    """
    import tempfile

    doctor = _doctor()
    monkeypatch.delenv("TEMP", raising=False)
    monkeypatch.delenv("TMP", raising=False)
    r = doctor.check()["临时目录"]
    assert r["路径"] == tempfile.gettempdir(), r
    assert r["可写"] is True, r
    assert "gettempdir" in r["来源"], r


def test_explicit_unwritable_path_is_not_rescued_by_fallback(monkeypatch, tmp_path):
    """回落不许把「用户显式指了不可写目录」救回来——那是替环境撒谎。

    与 ``test_unwritable_temp_dir_turns_red`` 成对：一条守「没设就回落」，
    一条守「设了不可写就如实报红」，改任一条都会打破另一条的语义。
    """
    import tempfile

    doctor = _doctor()
    missing = tmp_path / "__no_such_temp_dir__"
    monkeypatch.setenv("TEMP", str(missing))
    monkeypatch.setenv("TMP", str(missing))
    r = doctor.check()["临时目录"]
    assert r["路径"] == str(missing), r
    assert r["路径"] != tempfile.gettempdir()
    assert r["可写"] is False, r
    assert "环境变量" in r["来源"], r


def test_below_python_floor_turns_red(monkeypatch):
    """Important 2②：解释器不满足下限必须拉红「全绿」（不写版本等值断言）。"""
    doctor = _doctor()
    monkeypatch.setattr(doctor, "MIN_PYTHON", (99, 0))
    r = doctor.check()
    assert r["解释器"]["满足下限"] is False
    assert r["全绿"] is False


def test_unknown_argument_is_usage_error(capsys):
    """Minor 1：未知参数不许静默全绿；打印用法并返回 2。"""
    doctor = _doctor()
    assert doctor.main(["--bad"]) == 2
    out = capsys.readouterr()
    assert "用法" in out.err, out
