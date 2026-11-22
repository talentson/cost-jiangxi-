# -*- coding: utf-8 -*-
"""Phase 0 环境自检（tools/qa/recon/env_check.py）——只报告，不安装。

锁五件事：
  ① `check(env)` 用传入 env（未传才用 os.environ），utf8 由 PYTHONIOENCODING 判定；
  ② 依赖按**真实 import 结果**记，不靠 find_spec 蒙混（onnxruntime 可能装了但 DLL 装不上）；
  ③ blocking 只放 UTF-8/控制台编码与 basetemp 不可写；缺依赖只进 warnings；
  ④ 「找得到但 import 失败」与「压根没装」必须分得开，且都只进 warnings；
  ⑤ CLI 契约：`--json` 落盘 + 有 blocking 退 1 / 无 blocking 退 0。
"""
from __future__ import annotations

import json


def test_utf8_detected_from_env():
    from tools.qa.recon.env_check import check

    assert check({"PYTHONIOENCODING": "utf-8"})["utf8"] is True
    assert check({"PYTHONIOENCODING": "gbk"})["utf8"] is False
    assert check({"PYTHONIOENCODING": ""})["utf8"] is False


def test_deps_report_import_not_just_spec():
    from tools.qa.recon.env_check import check

    deps = check({})["deps"]
    assert deps["openpyxl"]["import_ok"] is True
    assert deps["xlrd"]["import_ok"] is True
    # onnxruntime 可能 find_spec 成功但 import 失败：必须按 import 结果记
    assert "import_ok" in deps["onnxruntime"]


def test_blocking_only_for_utf8_or_basetemp():
    from tools.qa.recon.env_check import check

    assert "PYTHONIOENCODING" in " ".join(check({})["blocking"])


def test_found_but_import_fails_is_not_just_spec(tmp_path, monkeypatch):
    """可发现但 import 抛错（onnxruntime 的 DLL 场景）：必须按 import 结果记。

    只看 find_spec 的实现会把这种情况错记成 import_ok=True，本测试能区分。
    """
    import tools.qa.recon.env_check as env_check

    (tmp_path / "brokendep.py").write_text(
        'raise ImportError("DLL load failed while importing brokendep")\n',
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(env_check, "DEPS", ("openpyxl", "brokendep"))

    result = env_check.check({"PYTHONIOENCODING": "utf-8"})
    dep = result["deps"]["brokendep"]

    assert dep["found"] is True  # 装得上：find_spec 能发现
    assert dep["import_ok"] is False  # 但真 import 失败
    assert dep["error"]  # 有失败原因
    assert "brokendep" in " ".join(result["warnings"])  # 进 warnings
    assert not any("brokendep" in b for b in result["blocking"])  # 不进 blocking
    assert result["blocking"] == []  # utf8 正常 + basetemp 可写 -> 无 blocking
    assert result["deps"]["openpyxl"]["import_ok"] is True  # 同一批里正常依赖照常


def test_main_returns_1_and_writes_json_when_blocking(tmp_path, monkeypatch):
    """无 PYTHONIOENCODING -> 有 blocking -> 退出码 1，且 JSON 落盘。"""
    from tools.qa.recon.env_check import main

    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    out = tmp_path / "env_blocking.json"

    assert main(["--json", str(out)]) == 1

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["utf8"] is False
    assert isinstance(data["deps"], dict) and data["deps"]
    assert "PYTHONIOENCODING" in " ".join(data["blocking"])


def test_main_returns_0_and_writes_json_when_clean(tmp_path, monkeypatch):
    """PYTHONIOENCODING=utf-8 -> 无 blocking -> 退出码 0，且 JSON 落盘。"""
    from tools.qa.recon.env_check import main

    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    out = tmp_path / "env_clean.json"

    assert main(["--json", str(out)]) == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["utf8"] is True
    assert isinstance(data["deps"], dict) and data["deps"]
    assert data["blocking"] == []


def test_forbidden_temp_check_is_path_aware():
    """`D:\\dsh\\pytest_tmp_other` 不是被占用的那个目录，不能误报。"""
    from tools.qa.recon.env_check import _is_forbidden_temp

    assert _is_forbidden_temp(r"D:\dsh\pytest_tmp") is True
    assert _is_forbidden_temp(r"d:\dsh\pytest_tmp") is True
    assert _is_forbidden_temp(r"D:\dsh\pytest_tmp\sub") is True
    assert _is_forbidden_temp(r"D:\dsh\pytest_tmp_other") is False
    assert _is_forbidden_temp(r"C:\Users\admin\AppData\Local\Temp") is False
