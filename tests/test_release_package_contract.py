import hashlib
import sqlite3

import pytest

from tools import make_release
from tools.qa import package_import_gate


def test_release_declares_current_v1_assets():
    rels = {dst.replace("\\", "/").lower() for _src, dst in make_release.FILES}
    assert "out/sjms_quota.sqlite" in rels
    assert "out/samples/v1_import_sample.xls" in rels
    assert "tools\\model" in make_release.PKG_DIRS


def test_import_gate_covers_v1_and_model():
    assert package_import_gate.PATHWAYS["v1 编制台"] == ["web.v1_workbench"]
    assert package_import_gate.PATHWAYS["工程模型"] == ["model.project"]


@pytest.mark.parametrize(
    "missing_source",
    (
        r"tools\web\v1_workbench.py",
        r"tools\model\project.py",
        r"out\sjms_quota.sqlite",
        r"samples\导出\gbq_all\19#楼室外钢梯\19#楼室外钢梯.xls",
    ),
)
def test_main_preflights_required_sources_before_deleting_release(
    tmp_path, monkeypatch, missing_source
):
    root = tmp_path / "root"
    release = root / "release"
    release.mkdir(parents=True)
    marker = release / "keep.txt"
    marker.write_bytes(b"existing release")

    for src, _dst in make_release.FILES:
        if src == missing_source:
            continue
        path = root / src
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    for rel_dir in make_release.PKG_DIRS:
        (root / rel_dir).mkdir(parents=True, exist_ok=True)
    for src, _dst in make_release.TREES:
        (root / src).mkdir(parents=True, exist_ok=True)
    for src in (r"tools\web\v1_workbench.py", r"tools\model\project.py"):
        if src != missing_source:
            path = root / src
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")

    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release, "REL", str(release))
    monkeypatch.setattr(make_release, "TEMP", str(tmp_path))
    monkeypatch.setattr(make_release, "check_import_closure", lambda: ({}, 0))
    monkeypatch.setattr(make_release, "build_slim_gld", lambda _dst: None)
    monkeypatch.setattr(make_release, "build_slim_index", lambda _dst: None)

    with pytest.raises(SystemExit) as exc:
        make_release.main()

    assert marker.read_bytes() == b"existing release"
    assert missing_source in str(exc.value)


def test_manifest_contract_has_v1_and_quota_db(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg"
    required = (
        "tools/web/v1_workbench.py",
        "tools/model/project.py",
        "out/sjms_quota.sqlite",
        "out/samples/v1_import_sample.xls",
    )
    for rel in required:
        if rel == "out/sjms_quota.sqlite":
            continue
        path = pkg / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    con = sqlite3.connect(pkg / "out/sjms_quota.sqlite")
    con.executescript(
        "CREATE TABLE quota(编号 TEXT); CREATE TABLE bill_quota_ref_all(清单编码 TEXT);"
        "INSERT INTO quota VALUES('A'); INSERT INTO bill_quota_ref_all VALUES('0101');"
    )
    con.commit()
    con.close()
    monkeypatch.setattr(make_release, "ROOT", str(tmp_path))
    doc = make_release.write_package_manifest(str(pkg))
    assert set(doc["required_assets"]) == set(required)
    assert set(doc["assets"]) == set(required)
    for rel in required:
        record = doc["assets"][rel]
        raw = (pkg / rel).read_bytes()
        assert record["path"] == rel
        assert record["bytes"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
    assert doc["data_asset_count"] == 2
    quota_asset = doc["assets"]["out/sjms_quota.sqlite"]
    assert doc["quota_db"]["path"] == quota_asset["path"] == "out/sjms_quota.sqlite"
    assert doc["quota_db"]["bytes"] == quota_asset["bytes"] == (pkg / quota_asset["path"]).stat().st_size
    assert doc["quota_db"]["sha256"] == quota_asset["sha256"]
    assert doc["quota_db"]["quota_rows"] == 1
    assert doc["quota_db"]["bill_quota_ref_all_rows"] == 1
    assert doc["v1"]["entry"] == "tools/web/v1_workbench.py"
    assert doc["v1"]["model"] == "tools/model/project.py"
    assert doc["v1"]["sample"] == "out/samples/v1_import_sample.xls"


def test_files_include_pricing_cli_root_module():
    # export_pack.py（产品路径）import tools.pricing_cli；该模块在 tools 根，不在 PKG_DIRS
    dsts = {dst.replace("\\", "/") for _src, dst in make_release.FILES}
    assert "tools/pricing_cli.py" in dsts


def test_oneoff_chain_rebar_not_packaged(tmp_path):
    # chain_rebar.py：硬编码 D:\dsh\计价软件、模块级连真实 project.db、
    # 依赖已删除的 info_price.InfoPrice（仅存于 _bak_ 备份）——一次性取证脚本，非产品路径
    make_release.copy_pkg_dir("tools\\reports", str(tmp_path))
    reports = tmp_path / "tools" / "reports"
    assert not (reports / "chain_rebar.py").exists()
    assert (reports / "export_pack.py").exists()


def test_files_include_2004_fee_program_csv():
    # v1 jx-2013-2004 组价硬依赖 fee_program.FEE_CSV_2004；缺件时 /price 返回 422
    dsts = {dst.replace("\\", "/") for _src, dst in make_release.FILES}
    assert "out/取费程序_江西2004.csv" in dsts


def test_files_include_total_gate_for_cli_fee():
    # cli.py fee 用 importlib 按路径加载 tools/qa/total_gate.py；qa 目录不入包，
    # 缺件时 quota 模式 FileNotFoundError，fee_result 无 2013 行
    dsts = {dst.replace("\\", "/") for _src, dst in make_release.FILES}
    assert "tools/qa/total_gate.py" in dsts
