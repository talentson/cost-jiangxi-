# Task 1 报告：环境自检（只报告，不安装）

> 执行者：subagent（Task 1）｜日期：2026-11-22｜仓库：`D:\dsh\计价软件`
> 计划：`docs/superpowers/plans/2026-11-22-engine-precision-phase0.md` Task 1
> 简报：`.superpowers/sdd/2026-11-22-engine-precision-phase0/task-1-brief.md`

## 1. 状态

**DONE_WITH_CONCERNS** — 功能与断言全绿；concerns 是**本机既有环境缺陷**（缺 2 个依赖 +
`_pylibs2` 会打断 onnxruntime DLL），已由本工具如实报出，**本任务未安装、未修改任何环境**。

## 2. 改动文件（工作区，未提交）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tools/qa/recon/__init__.py` | 新建 | 空包标记（带一行中文 docstring） |
| `tools/qa/recon/env_check.py` | 新建 | 环境自检实现 + CLI |
| `tests/test_recon_env_check.py` | 新建 | 3 个断言测试（按简报原文） |

未改动：`tools/engine/pricing.py`、`tools/cli.py`、`tools/web/*`、`tools/reports/*`；未写任何 sqlite。

**未提交**（用户 2026-11-22 选择「全部完成再提交」）。`git status` 里其他 M/L/?? 条目是**别的
Agent 的并行改动**，未抢改、未覆盖。

## 3. RED（先失败）

命令：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1
```

输出：

```
FFF                                                                      [100%]
================================== FAILURES ===================================
_________________________ test_utf8_detected_from_env _________________________

    def test_utf8_detected_from_env():
>       from tools.qa.recon.env_check import check
E       ModuleNotFoundError: No module named 'tools.qa.recon'

tests\test_recon_env_check.py:13: ModuleNotFoundError
____________________ test_deps_report_import_not_just_spec ____________________

    def test_deps_report_import_not_just_spec():
>       from tools.qa.recon.env_check import check
E       ModuleNotFoundError: No module named 'tools.qa.recon'

tests\test_recon_env_check.py:21: ModuleNotFoundError
____________________ test_blocking_only_for_utf8_or_basetemp ____________________

    def test_blocking_only_for_utf8_or_basetemp():
>       from tools.qa.recon.env_check import check
E       ModuleNotFoundError: No module named 'tools.qa.recon'

tests\test_recon_env_check.py:31: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_recon_env_check.py::test_utf8_detected_from_env - ModuleNot...
FAILED tests/test_recon_env_check.py::test_deps_report_import_not_just_spec - ModuleNot...
FAILED tests/test_recon_env_check.py::test_blocking_only_for_utf8_or_basetemp - ModuleNot...
```

退出码 1。与简报预期 `ModuleNotFoundError: tools.qa.recon.env_check` 一致。

## 4. GREEN（跑绿）

命令（同一命令，加 `-rA` 让 PASSED 名单可见）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1 -rA
```

输出：

```
...                                                                      [100%]
=================================== PASSES ====================================
=========================== short test summary info ===========================
PASSED tests/test_recon_env_check.py::test_utf8_detected_from_env
PASSED tests/test_recon_env_check.py::test_deps_report_import_not_just_spec
PASSED tests/test_recon_env_check.py::test_blocking_only_for_utf8_or_basetemp
3 passed in 4.35s
```

退出码 0。与简报预期 `3 passed` 一致。（纯 `-q` 时 pytest 只打 `...` 不打 `3 passed` 摘要行，
故补 `-rA` 留证。）

## 5. 实现要点（对照简报接口）

`check(env: dict[str, str] | None = None) -> dict` 返回：

```python
{"python": str, "utf8": bool,
 "deps": {name: {"found": bool, "import_ok": bool, "error": str}},
 "basetemp": {"path": str, "writable": bool},
 "blocking": list[str], "warnings": list[str]}
```

`main(argv: list[str] | None = None) -> int`：`--json PATH` 写 JSON（UTF-8、无 BOM、ensure_ascii=False）；
有 blocking 返回 1，否则 0。

### 5.1 裁决落实

| 裁决 | 落实方式 | 验证 |
|---|---|---|
| `check(env)` 给了 env 就用 env，否则 `os.environ`；`check({})` = 无 PYTHONIOENCODING | `effective = os.environ if env is None else env`（用 `is None` 判定，`{}` 不被误当成 None） | 见 §6 断言 1–3、§6a |
| `blocking` 只放 UTF-8/控制台编码与 basetemp 不可写 | blocking 只在两处 append | 见 §6 断言 4 |
| 缺依赖进 `warnings` 不进 `blocking` | 缺依赖/import 失败一律 `warnings.append` | 见 §6 断言 4、§7 |
| `basetemp.path` = `tempfile.gettempdir()` | 直接取 `tempfile.gettempdir()` | 见 §6 断言 5 |
| 可写性靠「建临时文件再删掉」判定 | `tempfile.mkstemp(dir=path)` → `os.close` → `os.remove` | 断言 5 |
| `PYTHONIOENCODING` 归一为小写含 `utf-8`/`utf8` 才算 True | `_is_utf8()`：strip→lower→`_`→`-`→判含 `utf-8`/`utf8` | 断言 1 |
| onnxruntime 按**真实 import 结果**记，不用 find_spec 单独判定 | `_check_dep` 先 `find_spec` 记 `found`，再 `importlib.import_module` 记 `import_ok`/`error` | §7 造了个「装得上但 import 抛 DLL 错」的模块实测 |

### 5.2 依赖清单（13 项，键为 import 名）

`openpyxl`、`xlrd`、`onnxruntime`、`rapidocr_onnxruntime`、`rapidfuzz`、`numpy`、`PIL`、
`fastapi`、`multipart`（pip 名 python-multipart）、`pytest`、`cryptography`、`lxml`、`pymupdf`。

选法依据：全仓 `import` 扫描出的一手第三方依赖（openpyxl 143 处、fitz/pymupdf 64+70、
PIL 51、fastapi 12、lxml 12、numpy 10、cryptography 8、rapidfuzz 6、xlrd 7）+
计划 Task 2 明确要用的 `openpyxl`/`xlrd`。**没有引入任何新依赖**。

### 5.3 两处「输出干净」的处理（实现细节，非裁决）

1. **import 探测静音**：`rapidocr_onnxruntime` 等库 import 完会自己 print（OpenCV 提示），
   会把体检报告冲花。故探测 import 时用 `contextlib.redirect_stdout/stderr` 静音。
2. **异常压成单行短句**：numpy 的报错能刷几十行；`_short_error()` 折叠空白并截到 200 字符。

## 6. 契约自检（超出简报断言，额外跑的一轮）

```
1 OK check({}) utf8=False + blocking PYTHONIOENCODING
2 OK check(env) uses env
3 OK check() uses os.environ
4 OK blocking has no dep items; missing deps in warnings: ['rapidfuzz', 'multipart']
5 OK basetemp {'path': 'C:\\Users\\admin\\AppData\\Local\\Temp', 'writable': True}
6 OK deps schema
7 OK top-level schema
8 main() -> 0 json written: True
9 OK json roundtrip; blocking= [] warnings= 2
```

另测退出码语义（子进程实测）：

- 无 `PYTHONIOENCODING` → `rc=1`，stdout 含 `PYTHONIOENCODING` 条目；
- `PYTHONIOENCODING=utf-8` → `rc=0`。

## 6a. 一处与 `progress.md` 预检表的措辞差异（已按简报裁决实现）

`progress.md` 的 T1 预检行写的是「`check({})` must read `env or os.environ`」。**字面照抄会挂**：
`{}` 是 falsy，`env or os.environ` 会回落到 `os.environ`；而测试进程带着
`PYTHONIOENCODING=utf-8` 跑，`check({})` 就会读成 "utf-8"，于是
`"PYTHONIOENCODING" in " ".join(check({})["blocking"])` 断言**失效**。

实测两种写法的差异（子进程带 `PYTHONIOENCODING=utf-8`）：

```
A: check({}) -> PYTHONIOENCODING = 'utf-8'      <- env or os.environ（不可用）
B: check({}) -> utf8 = False                    <- env if env is not None else os.environ（本实现）
-> 写法 B 符合简报裁决：check({}) = 无 PYTHONIOENCODING
```

简报裁决原文是「`check(env)` must use `env` when provided, otherwise `os.environ`」——
「when provided」按「参数非 None」理解，`{}` 属于 provided。故本实现用 `is None` 判定。
**建议把 `progress.md` 那行措辞改成 `env if env is not None else os.environ`**（我未改该文件，
它不在本任务边界内；留给统筹者处置）。

## 7. 关键验证：onnxruntime「装得上但 DLL 起不来」

用合成模块实测（临时目录塞一个 `raise ImportError("DLL load failed ...")` 的模块）：

```
brokenmod: {'found': True, 'import_ok': False, 'error': 'ImportError: DLL load failed while importing brokenmod'}
absent:    {'found': False, 'import_ok': False, 'error': "ModuleNotFoundError: No module named 'definitely_not_installed_xyz'"}
warnings:  ['依赖 brokenmod 已安装但 import 失败：ImportError: DLL load failed while importing brokenmod']
OK: import-fail 只进 warnings，不进 blocking
```

`found=True`（装得上）但 `import_ok=False`（起不来）被正确区分——这正是 find_spec 单判会骗人的场景。

## 8. CLI 实跑

```
$env:PYTHONIOENCODING='utf-8'
python tools/qa/recon/env_check.py --json out/qa/recon/env_check.json
```

```
python      : 3.13.7
utf8        : True
basetemp    : C:\Users\admin\AppData\Local\Temp (writable=True)
deps        :
  - openpyxl               OK
  - xlrd                   OK
  - onnxruntime            OK
  - rapidocr_onnxruntime   OK
  - rapidfuzz              MISSING  ModuleNotFoundError: No module named 'rapidfuzz'
  - numpy                  OK
  - PIL                    OK
  - fastapi                OK
  - multipart              MISSING  ModuleNotFoundError: No module named 'multipart'
  - pytest                 OK
  - cryptography           OK
  - lxml                   OK
  - pymupdf                OK
blocking    :
  (无)
warnings    :
  - 缺少依赖 rapidfuzz：ModuleNotFoundError: No module named 'rapidfuzz'
  - 缺少依赖 multipart：ModuleNotFoundError: No module named 'multipart'
```

退出码 0。JSON 写到 `out/qa/recon/env_check.json`（`out/` 已在 .gitignore，不入库）。

> 注：上表是**本机真实体检结果**。另测：当 `sys.path` 含 `_pylibs2`（cp312 的 numpy/pyc）时，
> `onnxruntime` 与 `numpy` 都会报 `DLL load failed` / C 扩展不兼容——本工具如实记为
> `found=True, import_ok=False` 并进 warnings。

## 9. Concerns（本机既有缺陷，本任务只报不改）

1. **缺 2 个依赖**：`rapidfuzz`（引擎 `bill_similar`/`audit_diff`/`join_price`/`quota_suggest`/
   `std17_match` 在用，缺失时有自研回退）、`multipart`（pip 名 python-multipart，
   `tools/web/app.py` 注释说走 base64 JSON **免 multipart 依赖**，故当前 web 上传不受影响；
   但 `tests/test_app_api.py` 收集期就报 `RuntimeError: Form data requires "python-multipart"`）。
   **按约束未安装**，如需安装请另行授权。
2. **`_pylibs2` 与 Python 3.13 不兼容**：`_pylibs2` 里是 cp312 的 numpy/onnxruntime 二进制，
   一旦插进 `sys.path` 就会打断 onnxruntime 的 DLL 加载。`tests/test_ocr_quota_parser.py`
   正是这么干的 → 收集期 `ImportError: DLL load failed while importing onnxruntime_pybind11_state`。
3. **全量测试当前收集不过（与本任务无关，既有问题）**：
   ```
   ERROR tests/test_app_api.py - RuntimeError: Form data requires "python-multip..."
   ERROR tests/test_ocr_quota_parser.py
   !!!!!!!!!!!!!!!!!!! Interrupted: 2 errors during collection !!!!!!!!!!!!!!!!!!!!
   ```
   已用 `git stash push -u -- tools/qa/recon tests/test_recon_env_check.py` 复验：**移除本任务
   文件后同样报这 2 个错**，确认是既有问题、非本任务引入。（stash 当时误与测试并行导致文件被
   暂时移走，已 `git stash pop` 完整还原并复跑绿。）
4. **全量回归（排除上述 2 个既有坏文件）实测全绿**：
   ```
   $env:PYTHONIOENCODING='utf-8'
   python -m pytest tests/ --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1 `
         --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py -p no:cacheprovider
   ```
   ```
   ........................................................................ [ 11%]
   ......................ss................................................ [ 23%]
   ........................................................................ [ 35%]
   ........................................................................ [ 46%]
   ........................................................................ [ 58%]
   ........................................................................ [ 70%]
   ........................................................................ [ 81%]
   ........................................................................ [ 93%]
   ........................................                                 [100%]
   614 passed, 2 skipped in 603.49s (0:10:03)
   ```
   只有 `.`（通过）与 `s`（跳过），**无 F、无 E**。收集期计数 616 项，其中
   `tests/test_recon_env_check.py: 3`（本任务）。说明本任务**没有破坏任何既有测试**。
   （`-q` 与 `pyproject.toml` 的 `addopts="-q"` 叠加会吞掉 `N passed` 摘要行，故最后一行
   用不带 `-q` 的命令重跑取到；完整日志存 `task-1-fullsuite.txt`。）
5. **`onxxruntime` 在本机其实是好的**（1.30.0，import 成功）；设计文档 §3 写的「onnxruntime
   当前缺失」已过时——真实缺口是 `multipart` 与 `_pylibs2` 的版本错配。**本任务不擅自改文档**，
   建议 Phase 0 报告（Task 8）按实测口径写。

## 10. 自审（对照简报「不越界」清单）

- [x] 只读环境检查，**不安装任何东西**（无 pip/conda 调用，无写 site-packages）。
- [x] 未改 `tools/engine/pricing.py`、`tools/cli.py`、`tools/web/*`、`tools/reports/*`。
- [x] 未写任何 sqlite 数据库（只 `mkstemp` 建临时文件并立刻删掉）。
- [x] 未 commit（用户选「全部完成再提交」）。
- [x] 未派发 subagent。
- [x] 无新依赖；只用 stdlib（`argparse/contextlib/importlib/io/json/locale/os/platform/sys/tempfile`）。
- [x] 输出干净：import 探测静音、异常单行截断、文本报告与 JSON 都 UTF-8。
- [x] 测试命令用 `PYTHONIOENCODING=utf-8` + `--basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1`
      （未用 `D:\dsh\pytest_tmp`）。
- [x] `__pycache__` 已清（`tools/qa/recon/` 下只剩两个 .py）。
- [x] 不越界：不加简报没要求的接口（没有多余参数、没有 config 文件、没有 install 命令）。

## 11. 遗留

- 探针脚本写在系统临时目录（`C:\Users\admin\AppData\Local\Temp\opencode\_probe_*.py`），
  **未入库**；正式回归由 `tests/test_recon_env_check.py` 承担。
- 依赖清单 `DEPS` 是模块级常量，后续如需扩充由 Task 8 报告环节统一裁决，避免各任务各写一份。

---

# Fix round 1（评审 "Needs fixes" 后的修复轮）

> 日期：2026-11-22｜评审结论：Needs fixes（2 Important + 2 Minor）
> 修复范围：仅 `tools/qa/recon/env_check.py` 与 `tests/test_recon_env_check.py`
> **公开接口未变**（`check(env=None) -> dict`、`main(argv=None) -> int` 签名与返回结构逐项核对过，
> 见 §F.4）。未 commit、未新增依赖、未碰其他文件。

## F.1 改了��么

| 编号 | 评审意见 | 修复 | 落点 |
|---|---|---|---|
| **Important 1** | `assert "import_ok" in deps["onnxruntime"]` 只验键存在，find_spec-only 实现也能过 | 新增 `test_found_but_import_fails_is_not_just_spec`：造一个 `import` 就抛 `ImportError("DLL load failed ...")` 的合成模块，断言 `found=True` / `import_ok=False` / `error` 非空 / 进 warnings / **不进 blocking** / `blocking == []` | `tests/test_recon_env_check.py:44-66` |
| **Important 2** | CLI 契约（`main()`、JSON、退出码 1/0）无任何自动化覆盖 | 新增 2 个测试：`test_main_returns_1_and_writes_json_when_blocking`（删掉 `PYTHONIOENCODING` → 返回 1、JSON `utf8 is False`）与 `test_main_returns_0_and_writes_json_when_clean`（设为 utf-8 → 返回 0、JSON `utf8 is True`）；两者都解析 JSON 并断言 `deps` 存在 | `tests/test_recon_env_check.py:69-99` |
| **Minor 1** | 探针清理无 `finally` 兜底，`close`/`remove` 抛错会漏 fd、留文件 | `_basetemp_status()` 改为结构化清理：`fd`/`tmp` 置 `None` 标记已清理，`finally` 里对未清项兜底 `os.close` / `os.remove`；**原始失败原因保留**（清理异常不覆盖 `err`） | `tools/qa/recon/env_check.py:95-124` |
| **Minor 2** | `bt_path.lower().startswith(FORBIDDEN_TEMP)` 会把 `D:\dsh\pytest_tmp_other` 误判 | 新增 `_is_forbidden_temp(path)`：用 `os.path.normcase(os.path.normpath(...))` 规范化后按**路径分量**比——等于目标，或真在目标之下（`target + os.sep` 前缀） | `tools/qa/recon/env_check.py:127-142`、调用点 `:176-179` |

附带：新测试 `test_forbidden_temp_check_is_path_aware` 锁住 Minor 2 的路径判定（7 个用例）。

## F.2 覆盖测试（命令 + 输出）

命令（按要求用新的 basetemp）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1-fix -rA
```

输出：

```
PASSED tests/test_recon_env_check.py::test_utf8_detected_from_env
PASSED tests/test_recon_env_check.py::test_deps_report_import_not_just_spec
PASSED tests/test_recon_env_check.py::test_blocking_only_for_utf8_or_basetemp
PASSED tests/test_recon_env_check.py::test_found_but_import_fails_is_not_just_spec
PASSED tests/test_recon_env_check.py::test_main_returns_1_and_writes_json_when_blocking
PASSED tests/test_recon_env_check.py::test_main_returns_0_and_writes_json_when_clean
PASSED tests/test_recon_env_check.py::test_forbidden_temp_check_is_path_aware
7 passed in 3.96s
```

退出码 0。测试数 3 → **7**（新增 4 个）。

## F.3 变异测试（证明新测试不是「摆设」）

评审的核心质疑是「测试区分不出真 import 与 find_spec-only」。为此把实现**换成变异体**再跑测试，
确认测试会失败（探针脚本在临时目录，未入库）：

### F.3.1 变异体 A —— `_check_dep` 改成 find_spec-only（`import_ok = found`）

```
MUTANT exit code: 1
...F...                                                                  [100%]
>       assert dep["import_ok"] is False  # 但真 import 失败
E       assert True is False
tests\test_recon_env_check.py:58: AssertionError
FAILED tests/test_recon_env_check.py::test_found_but_import_fails_is_not_just_spec
OK: 变异体被测试抓住（退出码 1）
已还原源文件；还原校验: True
```

**关键**：变异体让 `import_ok` 只由 `find_spec` 决定，`test_deps_report_import_not_just_spec`
（旧测试）**照样通过**，只有新增的 `test_found_but_import_fails_is_not_just_spec` 失败——
证明评审指出的缺口确实存在、且已被新测试补上。

### F.3.2 变异体 B / C —— CLI 契约

```
A-永远退0: 变异体退出码=1 | 末行: FAILED ...::test_main_returns_1_and_writes_json_when_blocking
B-不写JSON: 变异体退出码=1 | 末行: FAILED ...::test_main_returns_0_and_writes_json_when_clean
还原校验: True
OK: 两个 CLI 变异体都被测试抓住
```

三个变异体全部被抓住，源文件已还原且校验通过（`还原校验: True`）。

### F.3.3 Minor 修复的行为验证

```
正常路径: writable= True err= '' 残留探针= set()
Minor1-remove 首次失败: writable=False err='OSError: 模拟 remove 失败' 调用次数=2 残留=[]
OK Minor1-remove 首次失败: 原始原因保留 + finally 兜底清理干净
Minor1-close 首次失败: writable=False err='OSError: 模拟 close 失败' 调用次数=2 残留=[]
OK Minor1-close 首次失败: 原始原因保留 + finally 兜底清理干净
删不掉场景: writable=False err='OSError: 删不掉' delete尝试次数=2 残留=['env_check_rtjkxiax']
OK: 删不掉时不抛异常、原因保留、finally 确实再试过删除
  _is_forbidden_temp('D:\\dsh\\pytest_tmp') = True (want True)
  _is_forbidden_temp('d:\\dsh\\pytest_tmp') = True (want True)
  _is_forbidden_temp('D:\\dsh\\pytest_tmp\\sub') = True (want True)
  _is_forbidden_temp('D:\\dsh\\pytest_tmp_other') = False (want False)
  _is_forbidden_temp('D:\\dsh\\pytest_tmp2') = False (want False)
  _is_forbidden_temp('C:\\Users\\admin\\AppData\\Local\\Temp') = False (want False)
  _is_forbidden_temp('D:\\dsh') = False (want False)
OK Minor 2: 路径分量比对，兄弟目录不误报
  对照：老 startswith 写法对 pytest_tmp_other 的判定 = True (老写法误报)
OK Minor 2: 已修掉老写法的误报
```

- Minor 1：close/remove **首次**失败时 → `writable=False`、**原始原因保留**、finally **把探针文件
  清干净**（残留 `[]`）、删除动作被调用 2 次（try 1 次 + finally 1 次）。
- Minor 1 边界：删除**一直**失败时（物理上删不掉），实现不抛异常、原因保留、finally 确实**再试过**
  （尝试 2 次）；该场景下文件必然残留——这是文件系统限制，非实现缺陷。
- Minor 2：老 `startswith` 写法对 `pytest_tmp_other` 判定为 `True`（误报），新写法为 `False`。

## F.4 公开接口未变（逐项核对）

```
public API: ['DEPS', 'FORBIDDEN_TEMP', 'RECOMMENDED_TEMP', ..., 'check', ..., 'main', ...]
check signature: (env: 'dict[str, str] | None' = None) -> 'dict'
main signature: (argv: 'list[str] | None' = None) -> 'int'
return keys: ['basetemp', 'blocking', 'deps', 'python', 'utf8', 'warnings']
deps schema: ['error', 'found', 'import_ok']
basetemp schema: ['path', 'writable']
blocking type: list | warnings type: list
```

与首轮报告 §5 的接口契约逐字一致。CLI 复跑（退出码 0、文本报告与 JSON 均未变）：

```
$env:PYTHONIOENCODING='utf-8'
python tools/qa/recon/env_check.py --json out/qa/recon/env_check.json
-> EXITCODE=0，输出与首轮 §8 完全一致
```

## F.5 全量回归（修复后）

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t1-fix `
      --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py -p no:cacheprovider
```

输出：

```
........................................................................ [ 11%]
......................ss................................................ [ 23%]
........................................................................ [ 34%]
........................................................................ [ 46%]
........................................................................ [ 58%]
........................................................................ [ 69%]
........................................................................ [ 81%]
........................................................................ [ 92%]
............................................                             [100%]
618 passed, 2 skipped in 579.83s (0:09:39)
```

只有 `.` 与 `s`，**无 F、无 E**。首轮是 `614 passed, 2 skipped`，本轮 **618**——
差的 4 项正是本轮新增的 4 个测试。修复**没有破坏任何既有测试**，也没有引入新的失败。
完整日志：`task-1-fullsuite-fix1.txt`。

## F.6 本轮遗留 / 未变事项

- §9 的 5 条 concerns **全部未变**（本轮只补测试与修 2 个 Minor，未安装任何东西、未改环境）：
  缺 `rapidfuzz` / `multipart`；`_pylibs2` 打断 onnxruntime DLL；2 个既有收集错误；全量绿；
  设计文档 §3「onnxruntime 缺失」已过时。
- `progress.md` 的 `env or os.environ` 措辞问题（首轮 §6a）**仍在**，未改（不在本任务边界）。
- 探针/变异脚本仍在系统临时目录、未入库；正式回归由 `tests/test_recon_env_check.py` 承担。
- 未 commit。
