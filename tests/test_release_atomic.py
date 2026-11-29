import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import make_release


def _fake_source_tree(tmp_path, monkeypatch):
    """Let the legacy main reach its destructive build without real data or git."""
    root = tmp_path / "root"
    release = root / "release"
    release.mkdir(parents=True)
    (release / "old.txt").write_text("old", encoding="utf-8")
    for src, _dst in make_release.FILES:
        path = root / src
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    for src in make_release.REQUIRED_ASSET_SOURCES.values():
        path = root / src
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    for rel_dir in make_release.PKG_DIRS:
        (root / rel_dir).mkdir(parents=True, exist_ok=True)
    for src, _dst in make_release.TREES:
        (root / src).mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release, "REL", str(release))
    monkeypatch.setattr(make_release, "TEMP", str(tmp_path))
    monkeypatch.setattr(make_release, "copy_pkg_dir", lambda *_args: 0)
    monkeypatch.setattr(make_release, "check_import_closure", lambda *_args: ({}, 0))
    monkeypatch.setattr(make_release, "build_slim_gld", lambda _dst: None)
    monkeypatch.setattr(make_release, "build_slim_index", lambda _dst: None)
    monkeypatch.setattr(make_release, "write_package_manifest", lambda _dst: {})
    monkeypatch.setattr(make_release, "write_manifest", lambda _dst: (9, 9))
    return root, release


def _marker_build(dst):
    os.makedirs(dst, exist_ok=True)
    (Path(dst) / "new.txt").write_text("new", encoding="utf-8")
    return 0


def _assert_no_transaction_residue(release):
    assert not list(release.parent.glob("release.staging.*"))
    assert not list(release.parent.glob("release.backup.*"))


@pytest.mark.parametrize("error", (RuntimeError("boom"), SystemExit("build exit")))
def test_build_failure_keeps_old_release(tmp_path, monkeypatch, error):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)

    def broken(_dst):
        raise error

    monkeypatch.setattr(make_release, "build_package", broken, raising=False)
    assert make_release.main() == 1
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    assert not (release / "new.txt").exists()
    _assert_no_transaction_residue(release)


def test_build_nonzero_keeps_old_release_and_cleans_stage(tmp_path, monkeypatch):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)

    def rejected(dst):
        _marker_build(dst)
        return 1

    monkeypatch.setattr(make_release, "build_package", rejected, raising=False)
    assert make_release.main() == 1
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    _assert_no_transaction_residue(release)


def test_verify_nonzero_keeps_old_release_and_cleans_stage(tmp_path, monkeypatch):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(
        make_release.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stdout=b"bad", stderr=b""),
    )
    assert make_release.main() == 1
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    _assert_no_transaction_residue(release)


@pytest.mark.parametrize("phase", ("verify", "activate"))
@pytest.mark.parametrize("error", (RuntimeError("stage exit"), SystemExit("system exit")))
def test_main_catches_stage_exceptions(tmp_path, monkeypatch, capsys, phase, error):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)

    def broken(*_args):
        raise error

    monkeypatch.setattr(
        make_release,
        "verify_staged_package" if phase == "verify" else "activate_package",
        broken,
        raising=False,
    )
    assert make_release.main() == 1
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    _assert_no_transaction_residue(release)
    output = capsys.readouterr().out
    assert phase in output
    assert str(error) in output


@pytest.mark.parametrize("error", (OSError("rename failed"), SystemExit("rename exit")))
def test_activation_failure_restores_old_release(tmp_path, monkeypatch, error):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)
    real_replace = os.replace
    failed = False

    def fail_stage_to_target(src, dst):
        nonlocal failed
        if Path(src).name.startswith("release.staging.") and not failed:
            failed = True
            raise error
        return real_replace(src, dst)

    monkeypatch.setattr(make_release.os, "replace", fail_stage_to_target)
    assert make_release.main() == 1
    assert failed
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    assert not (release / "new.txt").exists()
    _assert_no_transaction_residue(release)


@pytest.mark.parametrize("error", (OSError("restore failed"), SystemExit("restore exit")))
def test_restore_failure_returns_nonzero_and_preserves_exact_backup(
    tmp_path, monkeypatch, capsys, error
):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)
    real_replace = os.replace
    failed = False

    def fail_activation_and_restore(src, dst):
        nonlocal failed
        if Path(src).name.startswith("release.staging.") and not failed:
            failed = True
            raise OSError("activation failed")
        if Path(src).name.startswith("release.backup."):
            raise error
        return real_replace(src, dst)

    monkeypatch.setattr(make_release.os, "replace", fail_activation_and_restore)
    assert make_release.main() == 1
    backups = list(release.parent.glob("release.backup.*"))
    assert len(backups) == 1
    backup = backups[0]
    assert (backup / "old.txt").read_text(encoding="utf-8") == "old"
    assert not release.exists()
    assert not list(release.parent.glob("release.staging.*"))
    assert str(backup) in capsys.readouterr().out


def test_target_backup_failure_keeps_old_release(tmp_path, monkeypatch):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)

    def fail_first_rename(_src, _dst):
        raise OSError("target is locked")

    monkeypatch.setattr(make_release.os, "replace", fail_first_rename)
    assert make_release.main() == 1
    assert (release / "old.txt").read_text(encoding="utf-8") == "old"
    _assert_no_transaction_residue(release)


def test_success_activates_new_release_and_keeps_sibling_backup(tmp_path, monkeypatch, capsys):
    root, release = _fake_source_tree(tmp_path, monkeypatch)
    seen = {}

    def build(dst):
        seen["stage"] = Path(dst)
        return _marker_build(dst)

    monkeypatch.setattr(make_release, "build_package", build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)
    assert make_release.main() == 0
    assert (release / "new.txt").read_text(encoding="utf-8") == "new"
    assert not (release / "old.txt").exists()
    stage = seen["stage"]
    assert stage.parent == release.parent == root
    assert re.fullmatch(r"release\.staging\.\d+\.\d+", stage.name)
    assert not stage.exists()
    backups = list(release.parent.glob("release.backup.*"))
    assert len(backups) == 1
    backup = backups[0]
    assert backup.parent == release.parent
    assert re.fullmatch(r"release\.backup\.\d+\.\d+", backup.name)
    assert (backup / "old.txt").read_text(encoding="utf-8") == "old"
    assert str(backup) in capsys.readouterr().out


def test_success_without_old_release_creates_no_backup(tmp_path, monkeypatch):
    _root, release = _fake_source_tree(tmp_path, monkeypatch)
    (release / "old.txt").unlink()
    release.rmdir()
    monkeypatch.setattr(make_release, "build_package", _marker_build, raising=False)
    monkeypatch.setattr(make_release, "verify_staged_package", lambda _dst: 0, raising=False)
    assert make_release.main() == 0
    assert (release / "new.txt").read_text(encoding="utf-8") == "new"
    assert not list(release.parent.glob("release.backup.*"))
    assert not list(release.parent.glob("release.staging.*"))


def test_verify_runs_package_and_import_gates_in_order(tmp_path, monkeypatch):
    root = tmp_path / "root"
    dst = str(tmp_path / "release.staging.1.2")
    calls = []

    def run(argv, **_kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout=b"gate ok", stderr=b"")

    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release.subprocess, "run", run)
    assert make_release.verify_staged_package(dst) == 0
    assert calls == [
        [sys.executable, os.path.join(dst, "verify_package.py")],
        [sys.executable, os.path.join(root, "tools", "qa", "package_import_gate.py"),
         "--pkg", dst],
    ]


def _tree_bytes(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _make_bytecode_probe_stage(root, stage):
    gate_source = Path(make_release.__file__).with_name("qa") / "package_import_gate.py"
    gate = root / "tools" / "qa" / "package_import_gate.py"
    gate.parent.mkdir(parents=True)
    gate.write_bytes(gate_source.read_bytes())
    stage.mkdir()
    (stage / "verify_package.py").write_text(
        "import verify_payload\n"
        "assert verify_payload.VALUE == 'stage'\n"
        "print('VERIFY_PACKAGE=PASS')\n",
        encoding="utf-8",
    )
    (stage / "verify_payload.py").write_text("VALUE = 'stage'\n", encoding="utf-8")
    (stage / "stage_probe.py").write_text("VALUE = 'stage'\n", encoding="utf-8")
    for package in ("tools", "tools/reports", "tools/web", "tools/model"):
        path = stage / package / "__init__.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    for rel in (
        "tools/reports/gen_reports.py",
        "tools/reports/gen_settle_reports.py",
        "tools/reports/gen_caliber_reports.py",
        "tools/reports/caliber_profile.py",
        "tools/reports/verify_caliber.py",
        "tools/reports/proj_summary.py",
        "tools/reports/fill_t05_header.py",
        "tools/reports/gen_edit_diff.py",
        "tools/cli.py",
        "tools/web/v1_workbench.py",
        "tools/model/project.py",
    ):
        path = stage / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "from stage_probe import VALUE\nassert VALUE == 'stage'\n", encoding="utf-8"
        )


def test_verify_forces_bytecode_free_environment_for_both_preflights(
    tmp_path, monkeypatch
):
    root = tmp_path / "root"
    dst = str(tmp_path / "release.staging.1.2")
    environments = []
    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "0")
    monkeypatch.setenv("M0_PREFLIGHT_ENV_SENTINEL", "preserved")

    def run(_argv, **kwargs):
        environments.append(kwargs.get("env"))
        return SimpleNamespace(returncode=0, stdout=b"gate ok", stderr=b"")

    monkeypatch.setattr(make_release.subprocess, "run", run)
    assert make_release.verify_staged_package(dst) == 0
    expected = os.environ.copy()
    expected["PYTHONDONTWRITEBYTECODE"] = "1"
    assert len(environments) == 2
    assert all(env == expected for env in environments)
    assert all(env is not os.environ for env in environments)


def test_verify_preflight_leaves_stage_tree_byte_for_byte_unchanged(tmp_path, monkeypatch):
    root = tmp_path / "root"
    stage = tmp_path / "release.staging.1.2"
    _make_bytecode_probe_stage(root, stage)
    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    before = _tree_bytes(stage)

    # 本用例只验「预检不改写 stage 字节」：夹具是最小 stage 树，本来没有 v1 必需资产，
    # 跑导入门禁必然 rc=1，会把真正要验的东西盖掉。导入闭包由 package_import_gate 自己的用例覆盖。
    assert make_release.verify_staged_package(str(stage), skip_import_gate=True) == 0

    after = _tree_bytes(stage)
    assert after == before, {
        "created": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": sorted(path for path in before.keys() & after.keys() if before[path] != after[path]),
    }


@pytest.mark.parametrize("returncodes", ((7,), (0, 3)))
def test_verify_stops_at_first_nonzero(tmp_path, monkeypatch, returncodes):
    root = tmp_path / "root"
    dst = str(tmp_path / "release.staging.1.2")
    calls = []

    def run(argv, **_kwargs):
        calls.append(argv)
        code = returncodes[len(calls) - 1]
        return SimpleNamespace(returncode=code, stdout=b"", stderr=("failure %d" % code).encode())

    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release.subprocess, "run", run)
    assert make_release.verify_staged_package(dst) == returncodes[-1]
    assert len(calls) == len(returncodes)


def test_activate_package_restores_backup_and_returns_nonzero(tmp_path, monkeypatch, capsys):
    stage = tmp_path / "release.staging.1.2"
    target = tmp_path / "release"
    stage.mkdir()
    target.mkdir()
    (stage / "new.txt").write_text("new", encoding="utf-8")
    (target / "old.txt").write_text("old", encoding="utf-8")
    real_replace = os.replace

    def fail_stage_to_target(src, dst):
        if Path(src) == stage:
            raise OSError("switch failed")
        return real_replace(src, dst)

    monkeypatch.setattr(make_release.os, "replace", fail_stage_to_target)
    assert make_release.activate_package(str(stage), str(target)) == 1
    assert (target / "old.txt").read_text(encoding="utf-8") == "old"
    assert not list(tmp_path.glob("release.backup.*"))
    assert stage.exists()
    assert "switch failed" in capsys.readouterr().out


def test_sweep_bytecode_uses_explicit_destination(tmp_path, monkeypatch):
    release = tmp_path / "release"
    stage = tmp_path / "release.staging.1.2"
    for base in (release, stage):
        (base / "__pycache__").mkdir(parents=True)
        (base / "loose.pyc").write_bytes(b"x")
        (base / "__pycache__" / "x.pyc").write_bytes(b"x")
    monkeypatch.setattr(make_release, "REL", str(release))
    assert make_release.sweep_bytecode(str(stage)) == (1, 1)
    assert not (stage / "__pycache__").exists()
    assert not (stage / "loose.pyc").exists()
    assert (release / "__pycache__" / "x.pyc").exists()
    assert (release / "loose.pyc").exists()


def test_copy_pkg_dir_uses_explicit_destination(tmp_path, monkeypatch):
    root = tmp_path / "root"
    release = tmp_path / "release"
    stage = tmp_path / "release.staging.1.2"
    source = root / "tools" / "engine" / "mod.py"
    source.parent.mkdir(parents=True)
    source.write_text("VALUE = 1", encoding="utf-8")
    release.mkdir()
    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release, "REL", str(release))
    assert make_release.copy_pkg_dir("tools\\engine", str(stage)) == 1
    assert (stage / "tools" / "engine" / "mod.py").read_text(encoding="utf-8") == "VALUE = 1"
    assert not (release / "tools").exists()


def test_check_import_closure_uses_explicit_destination(tmp_path, monkeypatch):
    root = tmp_path / "root"
    release = tmp_path / "release"
    stage = tmp_path / "stage"
    source = root / "tools" / "engine" / "dependency.py"
    source.parent.mkdir(parents=True)
    source.write_text("VALUE = 1", encoding="utf-8")
    (stage / "tools" / "web").mkdir(parents=True)
    (stage / "tools" / "web" / "app.py").write_text("import dependency", encoding="utf-8")
    (release / "tools" / "engine").mkdir(parents=True)
    (release / "tools" / "engine" / "dependency.py").write_text("VALUE = 1", encoding="utf-8")
    monkeypatch.setattr(make_release, "ROOT", str(root))
    monkeypatch.setattr(make_release, "REL", str(release))
    missing, count = make_release.check_import_closure(str(stage))
    assert count == 1
    assert missing == {"dependency": ["tools/web/app.py"]}
