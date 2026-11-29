import ast
import inspect
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from tools import make_release

ROOT = Path(__file__).resolve().parents[1]
SYSTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
CMD = Path(os.environ.get("ComSpec", str(SYSTEM32 / "cmd.exe")))
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows BAT 启动器契约")


def _decode(raw):
    # BAT and Python console output both follow the launcher's cp936 contract.
    return raw.decode("gbk", "replace")


def _run_bat(path, tmp_path, args=(), env=None, timeout=90):
    environment = _base_env(tmp_path)
    if env:
        environment.update(env)
    result = subprocess.run(
        [str(CMD), "/d", "/c", "call", str(path), *args],
        cwd=tmp_path.parent,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
    )
    return result, _decode(result.stdout) + _decode(result.stderr)


def _base_env(tmp_path):
    env = os.environ.copy()
    for key in list(env):
        if key.upper() in {
            "JXJIA_PY", "PYTHONPATH", "LAUNCHER_ENV_LOG", "LAUNCHER_ACTION_LOG",
            "LAUNCHER_LOG_PYTHON", "LAUNCHER_SEQUENCE_LOG", "LAUNCHER_DIAG_LOG",
            "LAUNCHER_GUARD_PYTHON",
        }:
            env.pop(key, None)
    env.update(
        PYTHONUTF8="1",
        PYTHONDONTWRITEBYTECODE="1",
        TEMP=str(tmp_path / "outside temp"),
        TMP=str(tmp_path / "outside temp"),
        PATH=str(SYSTEM32),
    )
    return env


def _require_precheck(path):
    text = path.read_bytes().decode("gbk")
    assert "LAUNCHER_PRECHECK" in text, "启动器尚未实现统一预检，拒绝执行旧启动路径"
    assert "exit /b 4" in text, "启动器尚未实现依赖/导入失败退出码 4"


def _write_launcher(tmp_path, name="start_web.bat"):
    path = tmp_path / name
    writer = make_release.write_bat if name == "start_web.bat" else make_release.write_diag_bat
    writer(str(path))
    _require_precheck(path)
    return path


def _minimal_package(tmp_path):
    files = {
        "tools/__init__.py": "",
        "tools/web/__init__.py": "",
        "tools/model/__init__.py": "",
        "tools/web/v1_workbench.py": (
            "import json, os\n"
            "from pathlib import Path\n"
            "keys = ('JXJIA_WS', 'TEMP', 'TMP', 'PYTHONUTF8', "
            "'PYTHONDONTWRITEBYTECODE', 'PYTHONIOENCODING')\n"
            "log = os.environ.get('LAUNCHER_ENV_LOG')\n"
            "if log:\n"
            "    Path(log).write_text(json.dumps({key: os.environ.get(key) for key in keys}), encoding='utf-8')\n"
            "sequence = os.environ.get('LAUNCHER_SEQUENCE_LOG')\n"
            "if sequence:\n"
            "    with Path(sequence).open('a', encoding='ascii') as stream:\n"
            "        stream.write('precheck\\n')\n"
        ),
        "tools/model/project.py": "VALUE = 'project fixture'\n",
        "tools/web/export_diag.py": "print('DIAG_FIXTURE_RAN')\n",
    }
    for rel, content in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return tmp_path


def _junction(target, source):
    result = subprocess.run(
        [str(CMD), "/d", "/c", "mklink", "/J", str(target), str(source)],
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, _decode(result.stdout) + _decode(result.stderr)


def _action_guards(tmp_path, wait_for_uvicorn=False):
    guards = tmp_path / "command guards"
    guards.mkdir()
    if wait_for_uvicorn:
        (guards / "wait_for_uvicorn.py").write_text(
            "import os, time\n"
            "from pathlib import Path\n"
            "log = Path(os.environ['LAUNCHER_ACTION_LOG'])\n"
            "deadline = time.monotonic() + 15\n"
            "while time.monotonic() < deadline:\n"
            "    if log.exists() and 'uvicorn' in log.read_text(encoding='ascii').splitlines():\n"
            "        break\n"
            "    time.sleep(0.05)\n"
            "else:\n"
            "    raise SystemExit('guarded server action did not appear')\n",
            encoding="ascii",
            newline="\n",
        )
    for command in ("taskkill", "powershell"):
        wait = (
            'set "PYTHONPATH="\r\n'
            '"%LAUNCHER_GUARD_PYTHON%" -B "%~dp0wait_for_uvicorn.py"\r\n'
        ) if command == "powershell" and wait_for_uvicorn else ""
        (guards / f"{command}.bat").write_text(
            f'@echo off\r\n{wait}echo {command}>>"%LAUNCHER_ACTION_LOG%"\r\nexit /b 0\r\n',
            encoding="ascii",
            newline="",
        )
    return guards


def _server_import_guard(tmp_path):
    guard = tmp_path / "server import guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        "log = Path(os.environ['LAUNCHER_ACTION_LOG'])\n"
        "if os.environ.get('LAUNCHER_LOG_PYTHON'):\n"
        "    phase = 'python-precheck' if '-c' in sys.argv else 'python-server'\n"
        "    with log.open('a', encoding='ascii') as stream:\n"
        "        stream.write(phase + '\\n')\n"
        "class BlockServer:\n"
        "    def find_spec(self, fullname, path=None, target=None):\n"
        "        if fullname == 'uvicorn.__main__':\n"
        "            with log.open('a', encoding='ascii') as stream:\n"
        "                stream.write('uvicorn\\n')\n"
        "            raise ImportError('server launch blocked by test')\n"
        "sys.meta_path.insert(0, BlockServer())\n",
        encoding="utf-8",
        newline="\n",
    )
    return guard


def test_launcher_templates_are_portable(tmp_path):
    for name in ("start_web.bat", "diag.bat"):
        dst = tmp_path / name
        writer = make_release.write_bat if name == "start_web.bat" else make_release.write_diag_bat
        writer(str(dst))
        raw = dst.read_bytes()
        text = raw.decode("gbk")
        assert not raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff"))
        assert raw.endswith(b"\r\n")
        assert b"\r\r\n" not in raw
        assert b"\n" not in raw.replace(b"\r\n", b"")
        assert b"\r" not in raw.replace(b"\r\n", b"")
        assert "D:\\工作\\audit" not in text
        assert "JXJIA_PY" in text
        assert ".venv\\Scripts\\python.exe" in text
        assert "where python.exe" in text
        assert "JXJIA_WS" in text
        assert "PYTHONUTF8=1" in text
        assert "PYTHONDONTWRITEBYTECODE=1" in text
        assert "TEMP" in text and "_tmp" in text
        assert "setlocal EnableExtensions DisableDelayedExpansion" in text


def _run_workspace_normalization(tmp_path, name, here):
    text = (ROOT / "tools" / "release" / name).read_bytes().decode("gbk")
    lines = [
        line for line in text.splitlines()
        if line.startswith('set "HERE=') or 'HERE:~0,-1%' in line
    ]
    assert len(lines) == 2, lines
    probe = tmp_path / "workspace_probe.bat"
    body = "\r\n".join([
        "@echo off",
        "setlocal EnableExtensions",
        f'set "HERE={here}"',
        *lines[1:],
        "echo RESULT=%HERE%",
        "",
    ])
    probe.write_bytes(body.encode("ascii"))
    result = subprocess.run(
        [str(CMD), "/d", "/c", str(probe)],
        cwd=tmp_path,
        env=_base_env(tmp_path),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
    )
    output = _decode(result.stdout) + _decode(result.stderr)
    assert result.returncode == 0, output
    return next(line for line in output.splitlines() if line.startswith("RESULT="))


@pytest.mark.parametrize("name", ["start_web.bat", "diag.bat"])
@pytest.mark.parametrize(
    "here, expected",
    [("C:\\", "C:\\"), ("C:\\package\\", r"C:\package")],
    ids=["drive-root", "ordinary-directory"],
)
def test_launchers_preserve_drive_root_workspace(tmp_path, name, here, expected):
    assert _run_workspace_normalization(tmp_path, name, here) == f"RESULT={expected}"


@pytest.mark.parametrize("name", ["start_web.bat", "diag.bat"])
@pytest.mark.parametrize(
    "folder",
    ["中文 空格", "中文 空格 & call injected_marker"],
    ids=["chinese-space", "chinese-space-ampersand"],
)
def test_generated_launchers_run_from_real_chinese_space_paths(tmp_path, name, folder):
    package = tmp_path / folder
    _minimal_package(package)
    _junction(package / ".venv", ROOT / ".venv")
    action_log = tmp_path / "injected-command.log"
    if "&" in folder:
        (package / "injected_marker.bat").write_bytes(
            b'@echo off\r\necho INJECTED>>"%LAUNCHER_ACTION_LOG%"\r\nexit /b 0\r\n'
        )
    launcher = _write_launcher(package, name)
    args = ("--check",) if name == "start_web.bat" else ()
    env = {"LAUNCHER_ENV_LOG": str(package / "environment.json"),
           "LAUNCHER_ACTION_LOG": str(action_log)}

    result, output = _run_bat(launcher, package, args, env=env, timeout=120)

    assert result.returncode == 0, output
    assert not action_log.exists(), f"未加引号的回显执行了第二条命令: {output}"
    local_python = package / ".venv" / "Scripts" / "python.exe"
    assert f'LAUNCHER_PYTHON="{local_python}"' in output
    if name == "start_web.bat":
        environment = json.loads((package / "environment.json").read_text(encoding="utf-8"))
        assert environment["JXJIA_WS"] == str(package)
        assert "LAUNCHER_MODE=check" in output
    else:
        assert f'诊断包在 "{package}\\out\\diagnostics\\"' in output
        assert "DIAG_FIXTURE_RAN" in output


def test_release_manual_restores_pdf_dependency(tmp_path):
    manual_path = tmp_path / "使用说明.md"
    make_release.write_manual(str(manual_path))
    manual = manual_path.read_text(encoding="utf-8")
    dependencies = next(line for line in manual.splitlines() if line.startswith("依赖："))
    assert "pymupdf" in dependencies
    assert "fastapi/uvicorn/openpyxl/xlrd" in dependencies


def test_release_documentation_uses_portable_interpreter_examples(tmp_path):
    manual_path = tmp_path / "使用说明.md"
    make_release.write_manual(str(manual_path))
    manual = manual_path.read_text(encoding="utf-8")
    selftest_doc = ast.parse(make_release.SELFTEST).body[0].value.value
    assert "D:\\工作\\audit" not in manual
    assert "D:\\工作\\audit" not in selftest_doc
    assert r".venv\Scripts\python.exe" in manual
    assert "Get-Command python.exe" in manual
    assert r"<release>\release_selftest.py" in selftest_doc


def test_versioned_templates_are_gbk_crlf_without_bom():
    for name in ("start_web.bat", "diag.bat"):
        raw = (ROOT / "tools" / "release" / name).read_bytes()
        assert not raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff"))
        assert raw.endswith(b"\r\n")
        assert b"\r\r\n" not in raw
        assert b"\n" not in raw.replace(b"\r\n", b"")
        assert b"\r" not in raw.replace(b"\r\n", b"")
        raw.decode("gbk")


def test_root_launcher_matches_template():
    assert (ROOT / "start_web.bat").read_bytes() == (
        ROOT / "tools" / "release" / "start_web.bat"
    ).read_bytes()


def test_build_package_keeps_diagnostic_package_filename():
    tree = ast.parse(inspect.getsource(make_release.build_package))
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "write_diag_bat"
    ]
    assert len(calls) == 1
    join = calls[0].args[0]
    assert isinstance(join, ast.Call) and isinstance(join.func, ast.Attribute)
    assert isinstance(join.args[1], ast.Constant)
    assert join.args[1].value == "诊断包.bat"


def test_real_root_check_imports_without_browser_or_server(tmp_path):
    launcher = ROOT / "start_web.bat"
    _require_precheck(launcher)
    action_log = tmp_path / "actions.log"
    guards = _action_guards(tmp_path)
    server_guard = _server_import_guard(tmp_path)
    env = {
        "JXJIA_PY": str(VENV_PY),
        "LAUNCHER_ACTION_LOG": str(action_log),
        "PYTHONPATH": str(server_guard),
        "PATH": os.pathsep.join((str(guards), str(SYSTEM32), str(VENV_PY.parent))),
    }

    result, output = _run_bat(launcher, tmp_path, ("--check",), env=env, timeout=120)

    assert result.returncode == 0, output
    assert "LAUNCHER_PRECHECK=PASS" in output
    assert "LAUNCHER_MODE=check" in output
    assert f'LAUNCHER_PYTHON="{VENV_PY}"' in output
    assert not action_log.exists(), output


def test_check_prefers_here_venv_and_sets_package_environment(tmp_path):
    _minimal_package(tmp_path)
    _junction(tmp_path / ".venv", ROOT / ".venv")
    env_log = tmp_path / "environment.json"
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(
        launcher,
        tmp_path,
        ("--check",),
        env={"LAUNCHER_ENV_LOG": str(env_log)},
    )

    assert result.returncode == 0, output
    local_python = tmp_path / ".venv" / "Scripts" / "python.exe"
    assert f'LAUNCHER_PYTHON="{local_python}"' in output
    environment = json.loads(env_log.read_text(encoding="utf-8"))
    assert environment["JXJIA_WS"] == str(tmp_path)
    assert environment["TEMP"] == environment["TMP"] == str(tmp_path / "_tmp")
    assert environment["PYTHONUTF8"] == "1"
    assert environment["PYTHONDONTWRITEBYTECODE"] == "1"
    assert environment["PYTHONIOENCODING"] == "gbk:replace"
    assert (tmp_path / "_tmp").is_dir()
    assert not list((tmp_path / "tools").rglob("__pycache__"))
    assert not list((tmp_path / "tools").rglob("*.pyc"))


def test_explicit_interpreter_wins_over_here_venv(tmp_path):
    _minimal_package(tmp_path)
    local = tmp_path / ".venv" / "Scripts" / "python.exe"
    local.parent.mkdir(parents=True)
    local.write_bytes(b"not an executable; must not be selected")
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(
        launcher, tmp_path, ("--check",), env={"JXJIA_PY": str(VENV_PY)}
    )

    assert result.returncode == 0, output
    assert f'LAUNCHER_PYTHON="{VENV_PY}"' in output


def test_missing_explicit_interpreter_exits_three_without_fallback(tmp_path):
    _minimal_package(tmp_path)
    _junction(tmp_path / ".venv", ROOT / ".venv")
    launcher = _write_launcher(tmp_path)
    env_log = tmp_path / "environment.json"

    result, output = _run_bat(
        launcher,
        tmp_path,
        ("--check",),
        env={"JXJIA_PY": str(tmp_path / "missing python.exe"), "LAUNCHER_ENV_LOG": str(env_log)},
    )

    assert result.returncode == 3, output
    assert "LAUNCHER_PRECHECK" not in output
    assert not env_log.exists()


def test_where_python_is_last_interpreter_fallback(tmp_path):
    _minimal_package(tmp_path)
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(
        launcher,
        tmp_path,
        ("--check",),
        env={"PATH": os.pathsep.join((str(SYSTEM32), str(VENV_PY.parent)))},
    )

    assert result.returncode == 0, output
    assert f'LAUNCHER_PYTHON="{VENV_PY}"' in output


def test_no_interpreter_exits_three(tmp_path):
    assert not (SYSTEM32 / "python.exe").exists(), "测试 PATH 夹具含系统 Python，无法证明缺解释器分支"
    _minimal_package(tmp_path)
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(launcher, tmp_path, ("--check",))

    assert result.returncode == 3, output
    assert "LAUNCHER_PRECHECK" not in output


def test_normal_launch_prechecks_before_browser_and_server(tmp_path):
    _minimal_package(tmp_path)
    guards = _action_guards(tmp_path, wait_for_uvicorn=True)
    action_log = tmp_path / "actions.log"
    server_guard = _server_import_guard(tmp_path)
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(
        launcher,
        tmp_path,
        env={
            "JXJIA_PY": str(VENV_PY),
            "LAUNCHER_ACTION_LOG": str(action_log),
            "LAUNCHER_SEQUENCE_LOG": str(action_log),
            "LAUNCHER_LOG_PYTHON": "1",
            "LAUNCHER_GUARD_PYTHON": str(VENV_PY),
            "PYTHONPATH": str(server_guard),
            "PATH": os.pathsep.join((str(guards), str(SYSTEM32))),
        },
        timeout=120,
    )

    assert "LAUNCHER_PRECHECK=PASS" in output
    assert "LAUNCHER_MODE=normal" in output
    sequence = action_log.read_text(encoding="ascii").splitlines()
    # The precheck Python imports v1 before any browser/server action. Only the
    # precheck is ordered; browser scheduling remains asynchronous after it.
    assert sequence[:2] == ["python-precheck", "precheck"], (sequence, output)
    actions = sequence[2:]
    assert Counter(actions) == Counter(
        {"python-server": 1, "taskkill": 1, "powershell": 1, "uvicorn": 1}
    ), (actions, output)
    assert result.returncode == 1  # The test guard deliberately blocks uvicorn startup.


@pytest.mark.parametrize("args", [("--check",), ()], ids=["check", "normal"])
@pytest.mark.parametrize("failure", ["dependency", "project-import"], ids=["dependency", "project-import"])
def test_precheck_failure_exits_four_before_actions(tmp_path, args, failure):
    _minimal_package(tmp_path)
    if failure == "dependency":
        (tmp_path / "fastapi.py").write_text(
            "raise ImportError('dependency fixture failure')\n", encoding="utf-8"
        )
    else:
        (tmp_path / "tools" / "model" / "project.py").write_text(
            "raise ImportError('project import fixture failure')\n", encoding="utf-8"
        )
    guards = _action_guards(tmp_path)
    action_log = tmp_path / "actions.log"
    launcher = _write_launcher(tmp_path)

    result, output = _run_bat(
        launcher,
        tmp_path,
        args,
        env={
            "JXJIA_PY": str(VENV_PY),
            "LAUNCHER_ACTION_LOG": str(action_log),
            "PATH": os.pathsep.join((str(guards), str(SYSTEM32))),
        },
    )

    assert result.returncode == 4, output
    assert "LAUNCHER_PRECHECK=FAIL" in output
    assert not action_log.exists(), output


def test_diag_precheck_failure_exits_four_before_export(tmp_path):
    _minimal_package(tmp_path)
    (tmp_path / "tools" / "web" / "export_diag.py").write_text(
        "raise ImportError('diag import fixture failure')\n", encoding="utf-8"
    )
    launcher = _write_launcher(tmp_path, "diag.bat")

    result, output = _run_bat(
        launcher, tmp_path, env={"JXJIA_PY": str(VENV_PY)}
    )

    assert result.returncode == 4, output
    assert "LAUNCHER_PRECHECK=FAIL" in output


def test_diag_prechecks_then_runs_here_relative_export_without_bytecode(tmp_path):
    _minimal_package(tmp_path)
    diag_log = tmp_path / "diag.jsonl"
    (tmp_path / "tools" / "web" / "export_diag.py").write_text(
        "import json, os\n"
        "from pathlib import Path\n"
        "def record(phase):\n"
        "    payload = {'phase': phase, 'cwd': os.getcwd(), 'ws': os.environ.get('JXJIA_WS'), "
        "'temp': os.environ.get('TEMP')}\n"
        "    with Path(os.environ['LAUNCHER_DIAG_LOG']).open('a', encoding='utf-8') as stream:\n"
        "        stream.write(json.dumps(payload) + '\\n')\n"
        "if __name__ != '__main__':\n"
        "    record('import')\n"
        "    print('DIAG_FIXTURE_IMPORTED')\n"
        "if __name__ == '__main__':\n"
        "    with Path(os.environ['LAUNCHER_DIAG_LOG']).open('a', encoding='utf-8') as stream:\n"
        "        stream.write(json.dumps({'phase': 'run', 'cwd': os.getcwd(), "
        "'ws': os.environ.get('JXJIA_WS'), 'temp': os.environ.get('TEMP')}) + '\\n')\n"
        "    print('DIAG_FIXTURE_RAN')\n",
        encoding="utf-8",
        newline="\n",
    )
    launcher = _write_launcher(tmp_path, "diag.bat")

    result, output = _run_bat(
        launcher,
        tmp_path,
        env={"JXJIA_PY": str(VENV_PY), "LAUNCHER_DIAG_LOG": str(diag_log)},
    )

    assert result.returncode == 0, output
    assert "LAUNCHER_PRECHECK=PASS" in output
    records = [json.loads(line) for line in diag_log.read_text(encoding="utf-8").splitlines()]
    assert [record["phase"] for record in records] == ["import", "run"]
    assert all(record["cwd"] == str(tmp_path) for record in records)
    assert all(record["ws"] == str(tmp_path) for record in records)
    assert all(record["temp"] == str(tmp_path / "_tmp") for record in records)
    assert not list((tmp_path / "tools").rglob("__pycache__"))
    assert not list((tmp_path / "tools").rglob("*.pyc"))
