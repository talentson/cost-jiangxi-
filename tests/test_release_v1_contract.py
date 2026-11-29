# -*- coding: utf-8 -*-
"""发布包 v1 合同：声明、缺件前置门禁及真实 API 调用链都必须可执行。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import unquote

import pytest

from tools import make_release
from tools.qa import package_import_gate

REQUIRED_ASSETS = (
    "tools/web/v1_workbench.py",
    "tools/model/project.py",
    "out/sjms_quota.sqlite",
    "out/samples/v1_import_sample.xls",
)
TARGET_BILL = "011503001001"


def _embedded(source):
    namespace = {"__name__": "_release_contract_test", "__file__": __file__}
    exec(compile(source, "<embedded-release>", "exec"), namespace)
    return namespace


def _make_package(tmp_path):
    pkg = tmp_path / "_tmp" / "package"
    for rel in REQUIRED_ASSETS:
        path = pkg / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"asset")
    return pkg


def _write_package_manifest(pkg, required=True):
    doc = {
        "required_assets": list(REQUIRED_ASSETS),
        "assets": {rel: {"path": rel, "bytes": 5, "sha256": "0" * 64}
                   for rel in REQUIRED_ASSETS},
        "v1": {"entry": REQUIRED_ASSETS[0], "model": REQUIRED_ASSETS[1],
               "sample": REQUIRED_ASSETS[3]},
        "quota_db": {"path": REQUIRED_ASSETS[2], "quota_rows": 1},
    }
    if not required:
        del doc["required_assets"]
    (pkg / "PACKAGE_MANIFEST.json").write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _real_v1_smoke(tmp_path, monkeypatch, alter=None):
    """只替换 HTTP 传输层；导入、模型、候选、确认与组价均走真实实现。"""
    from fastapi.testclient import TestClient
    from tools.web.app import app

    root = Path(make_release.__file__).resolve().parents[1]
    dst = tmp_path / "_tmp" / "package"
    sample = dst / "out" / "samples" / "v1_import_sample.xls"
    sample.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls", sample)
    project_root = tmp_path / "_tmp" / "v1_projects"
    monkeypatch.setenv("JXJIA_WS", str(root))
    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(project_root))
    client = TestClient(app)
    calls = []

    def request(method, url, obj=None):
        relative = url.removeprefix("http://release")
        response = client.request(method, relative, json=obj)
        text = response.text
        if alter:
            text = alter(relative, text)
        calls.append((method, relative, obj))
        return response.status_code, text

    def get(url, timeout=10):
        status, text = request("GET", url)
        assert status == 200, text
        return json.loads(text)

    namespace = _embedded(make_release.SELFTEST)
    assert "v1_api_smoke" in namespace, "SELFTEST 缺可执行 v1 API 冒烟函数"
    checks = namespace["v1_api_smoke"](
        "http://release", str(dst), lambda url: request("GET", url), get,
        lambda url, body, timeout=30: request("POST", url, body),
        lambda url, body, timeout=30: request("PUT", url, body),
    )
    return checks, calls, client, str(sample), project_root


def test_embedded_release_selftest_has_v1_gate():
    for token in ("/api/v1/systems", "/api/v1/import", "v1_import_sample.xls",
                  "tools/model/project.py", "out/sjms_quota.sqlite", "完整定额库"):
        assert token in make_release.SELFTEST


def test_embedded_verifier_requires_v1_assets():
    for token in REQUIRED_ASSETS:
        assert token in make_release.VERIFY_PKG


@pytest.mark.parametrize("missing", REQUIRED_ASSETS)
def test_selftest_asset_preflight_names_each_missing_file(tmp_path, missing):
    pkg = _make_package(tmp_path)
    (pkg / missing).unlink()
    namespace = _embedded(make_release.SELFTEST)
    assert "check_v1_assets" in namespace, "SELFTEST 缺启动 Web 前的资产检查"
    errors = namespace["check_v1_assets"](str(pkg))
    assert errors
    assert any(missing in error and str(pkg / missing) in error for error in errors)


@pytest.mark.parametrize("field", ("required_assets", "assets", "v1", "quota_db"))
def test_verifier_rejects_package_manifest_missing_required_fields(tmp_path, field):
    pkg = _make_package(tmp_path)
    # 独立构造完整 manifest，再仅删除一个必需字段，避免依赖被测生成器。
    doc = {
        "required_assets": list(REQUIRED_ASSETS),
        "assets": {rel: {"path": rel} for rel in REQUIRED_ASSETS},
        "v1": {"entry": REQUIRED_ASSETS[0], "model": REQUIRED_ASSETS[1],
               "sample": REQUIRED_ASSETS[3]},
        "quota_db": {"path": REQUIRED_ASSETS[2]},
    }
    del doc[field]
    (pkg / "PACKAGE_MANIFEST.json").write_text(json.dumps(doc), encoding="utf-8")
    namespace = _embedded(make_release.VERIFY_PKG)
    assert "check_v1_assets" in namespace, "VERIFY_PKG 缺 v1 资产/manifest 检查"
    errors = namespace["check_v1_assets"](str(pkg))
    assert any("PACKAGE_MANIFEST.json" in error and field in error for error in errors)


def test_verifier_accepts_complete_v1_assets_and_manifest(tmp_path):
    pkg = _make_package(tmp_path)
    _write_package_manifest(pkg)
    namespace = _embedded(make_release.VERIFY_PKG)
    assert "check_v1_assets" in namespace
    assert namespace["check_v1_assets"](str(pkg)) == []


def test_missing_quota_database_fails_before_web_process_starts(tmp_path):
    script = tmp_path / "_tmp" / "package" / "release_selftest.py"
    script.parent.mkdir(parents=True)
    script.write_text(make_release.SELFTEST, encoding="utf-8")
    temp = tmp_path / "_tmp" / "temp"
    temp.mkdir()
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp), PYTHONUTF8="1",
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, str(script)], cwd=script.parent,
                            env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "RELEASE_SELFTEST=FAIL" in output
    assert "完整定额库" in output and "out/sjms_quota.sqlite" in output
    assert "干净目录启动 Web" not in output, "缺完整库时仍启动了 Web"


@pytest.mark.parametrize("missing", REQUIRED_ASSETS)
def test_import_gate_rejects_missing_v1_asset_before_import_smoke(
        tmp_path, monkeypatch, missing):
    pkg = _make_package(tmp_path)
    (pkg / missing).unlink()

    def unexpected_import(*_args, **_kwargs):
        raise AssertionError("缺 v1 资产时不得继续 import 冒烟")

    monkeypatch.setattr(package_import_gate, "_try_import", unexpected_import)
    result = package_import_gate.check(str(pkg))
    assert result["status"] == "FAIL"
    assert missing in result["detail"] and str(pkg / missing) in result["detail"]
    assert result["obs"]["smoke"] == []
    assert result["obs"]["pathways"] == []


def test_selftest_runs_real_import_suggest_confirm_and_price(tmp_path, monkeypatch):
    checks, calls, client, sample, project_root = _real_v1_smoke(tmp_path, monkeypatch)
    assert len(checks) == 6 and all(ok for _name, ok, _detail in checks), checks
    pid = _project_id_from_calls(calls)
    assert [(method, unquote(path)) for method, path, _body in calls] == [
        ("GET", "/api/v1/systems"),
        ("POST", "/api/v1/import"),
        ("PUT", "/api/v1/projects/%s/bills/%s/quotas" % (pid, TARGET_BILL)),
        ("GET", "/api/v1/projects/%s/bills/%s/suggest" % (pid, TARGET_BILL)),
        ("POST", "/api/v1/projects/%s/bills/%s/confirm" % (pid, TARGET_BILL)),
        ("POST", "/api/v1/projects/%s/price" % pid),
    ]
    assert calls[1][2] == {"path": sample, "system_id": "jx-2013-2004"}
    assert calls[2][2] == {"quotas": []}
    chosen = client.get("/api/v1/projects/%s/bills/%s/suggest" % (pid, TARGET_BILL)).json()["candidates"][0]
    assert calls[4][2] == {"quotas": [{"no": chosen["no"],
                                        "qty": chosen["qty"] if "qty" in chosen else "1"}]}
    assert calls[5][2] == {"system_id": "jx-2013-2004",
                           "profession": "金属结构制作安装工程"}
    assert (project_root / pid / "project.json").is_file()
    assert project_root.is_relative_to(tmp_path / "_tmp")


def _project_id_from_calls(calls):
    # 从真实导入响应无法回传时，以请求后的确认工程 id 推导；下方由调用参数直接读取。
    return unquote(calls[2][1].split("/")[4])


def test_selftest_price_gate_rejects_target_in_missing(tmp_path, monkeypatch):
    def alter(path, text):
        if path.endswith("/price"):
            payload = json.loads(text)
            payload["missing"].append(TARGET_BILL)
            return json.dumps(payload, ensure_ascii=False)
        return text

    checks, *_rest = _real_v1_smoke(tmp_path, monkeypatch, alter=alter)
    assert any("missing" in name and not ok and TARGET_BILL in detail
               for name, ok, detail in checks)


def test_selftest_candidate_gate_rejects_empty_suggestions(tmp_path, monkeypatch):
    def alter(path, text):
        if path.endswith("/suggest"):
            payload = json.loads(text)
            payload["candidates"] = []
            return json.dumps(payload, ensure_ascii=False)
        return text

    checks, *_rest = _real_v1_smoke(tmp_path, monkeypatch, alter=alter)
    assert any("候选" in name and not ok and "为空" in detail
               for name, ok, detail in checks)


def test_selftest_quota_fee_check_uses_real_fee_result_and_source_rows(tmp_path):
    namespace = _embedded(make_release.SELFTEST)
    assert "quota_fee_smoke" in namespace, "SELFTEST 缺真实 quota/fee_result 复算"
    root = Path(make_release.__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")
    checks = namespace["quota_fee_smoke"](str(root), str(tmp_path / "_tmp"), env)
    assert len(checks) >= 2 and all(ok for _name, ok, _detail in checks), checks
    assert any("fee_result" in name for name, _ok, _detail in checks)


def test_package_selftest_has_no_unverifiable_na_pass_claims():
    assert 'kind="na"' not in make_release.SELFTEST
    assert "真实 GBQ4 .xls 骨架" not in make_release.SELFTEST
    assert "作废值残留（打包时判）" in make_release.SELFTEST
