# -*- coding: utf-8 -*-
"""环境整备脚本：只装白名单缺包，打印 UTF-8 启动方式。"""
import sys

import pytest


def test_build_install_command_only_whitelist():
    from tools.qa.env_setup import build_install_command
    cmd = build_install_command(["rapidfuzz"])
    assert cmd[:4] == [sys.executable, "-m", "pip", "install"]
    assert cmd[-1] == "rapidfuzz"
    with pytest.raises(ValueError):
        build_install_command(["requests"])


def test_missing_packages_reads_import_ok():
    from tools.qa.env_setup import missing_packages
    deps = {"openpyxl": {"import_ok": True}, "xlrd": {"import_ok": True},
            "fastapi": {"import_ok": True}, "pytest": {"import_ok": True},
            "rapidfuzz": {"import_ok": False}, "multipart": {"import_ok": False}}
    assert set(missing_packages(deps)) == {"rapidfuzz", "python-multipart"}


def test_check_ready_flags_missing():
    from tools.qa.env_setup import check_ready
    ok, blockers = check_ready({"rapidfuzz": {"import_ok": False, "error": "boom"}})
    assert ok is False
    assert any("rapidfuzz" in b for b in blockers)


def test_utf8_hint_contains_env_and_basetemp():
    from tools.qa.env_setup import utf8_hint
    text = utf8_hint()
    assert "PYTHONUTF8=1" in text and "--basetemp" in text