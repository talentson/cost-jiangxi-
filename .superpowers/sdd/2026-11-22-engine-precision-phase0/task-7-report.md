# Task 7 报告：Phase 0 门禁（两跑一致）

日期：2026-11-23　执行：subagent（T7，免费模型 `opencode-go/hy4-flash-free`）　状态：**停在绿，未提交**（用户 2026-11-22 选「全部完成再提交」）

## 文件（写域）
- 新建 `tests/test_recon_phase0_gate.py`：brief §Step 1 原 1 个用例，逐字照抄。
- 新建 `tools/qa/recon/phase0_gate.py`：`run_once` / `main` + CLI。
- 证据：`task-7-red.txt`、`task-7-green.txt`、`task-7-selftest.txt`（本报告目录）。
- 未改 Task 2–6 任何模块；未写任何真实 sqlite（探针用系统临时目录 + 临时库）；未装依赖；未 commit。

## Step 1 失败测试
`test_two_runs_are_byte_identical`：合成 1 本取费表族 `.xlsx`（经统一夹具 `tests/_recon_fixtures.py::make_xlsx`，未复制 helper），
临时 `q.sqlite` 建 `quota` 表；两次 `run_once` 分落 `a/` 与 `b/`；断言 `corpus.tsv` 字节相等且返回 dict 相等。
夹具金额来源＝brief §Step 1 代码块（A/直接工程费 238.53、总造价 300.00 同属一本同一次复算，非跨组拼对，符合 2026-11-23 复盘 §8）。
`derived_db` 故意复用缺 `official_quota_2017` 表的 `q.sqlite` → 一并验证 R6。

## Step 2 跑红（证据 `task-7-red.txt`）
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7-red
F                                                                        [100%]
E   ModuleNotFoundError: No module named 'tools.qa.recon.phase0_gate'
FAILED tests/test_recon_phase0_gate.py::test_two_runs_are_byte_identical
EXIT=1
```

## Step 3 实现要点
- `run_once`：`scan_dir(root)` → `select(books, 20)` → `sorted(key=book_id)` → `write_tsv` → `run(selected, quota_db, derived_db)` → `metrics.json`。
  - `write_tsv` 不排序，排序在本模块做；`book_id` 含文件 sha256 前 8 位，同语料恒定。
  - `metrics.json`：`json.dump(..., ensure_ascii=False, sort_keys=True, indent=2)` + 单个行尾 `\n`；`newline="\n"` 避免 Windows 换行差异。
  - 返回 dict 只含 `books_scanned` / `books_selected` / `rows` 三个计数 + `corpus_sha256` / `metrics_sha256`；
    **无时间戳、无 mtime、无绝对路径**。mtime 只在 `select` 内部做版本比较，不进任何输出。
  - 不覆盖 `write_manifest` 的 `待核实` 等默认标签，不改写 `run()` 的 m1/m2/m3（含缺表 0/0/0）。
- `main`：`--corpus/--out/--quota-db/--derived-db` 四个参数均可给，默认值
  `_tmp/nas_xlsx` / `out/qa/recon` / `out/sjms_quota.sqlite` / `out/gld_derived.sqlite`
  （Task 8 Step 5 只给 `--corpus --out` 也能跑）。用 `tempfile.mkdtemp(dir=out)` 建 a/b 两个临时目录，
  比对返回 dict 与两个产物字节；PASS 后把首跑两个文件拷到 `--out` 供 Task 8 消费，`finally` 清理临时目录；
  不可读/异常按 FAIL 退出 1。脚本直跑时加仓库根 `sys.path` bootstrap（`__package__ in (None, "")` 才触发）。
- 唯一写文件：`out_dir/corpus.tsv`、`out_dir/metrics.json`（CLI 还拷到 `--out`）；只读打开两个 sqlite。

## Step 4 跑绿（证据 `task-7-green.txt`）
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7
.                                                                        [100%]
EXIT=0
```
显式计数（`-o addopts=""`）复跑：`collected 1 item` → `1 passed in 2.67s`，EXIT=0，符合 brief 预期。
相关回归（全部 `tests/test_recon_*.py`，同一 UTF-8 + 独立 basetemp）：**57 passed，EXIT=0**。
（注：`pytest tests -k recon` 全量收集会撞本机既有的 `python-multipart` 缺 / `onnxruntime` DLL 两处错误，
与 Task 7 无关，属记忆 §1.6 已记录的环境缺陷；按文件名显式指定后全绿。）

## Step 5 自审（对照 5 个关注点；证据 `task-7-selftest.txt`）
```
run_once_equal      True                       # 同语料两跑返回 dict 完全相同
metrics_sha256      343d5aab...09c52           # 两跑 metrics.json 字节相同（pytest 已断言产物字节）
metrics_trailing_nl True                       # 单个 \n 结尾，ensure_ascii=False / sort_keys=True / indent=2
no_timestamp_path   True                       # 返回 dict + metrics.json 均无 BASE 路径 / 时间戳 / mtime
m2_zeros            True                       # 派生库缺 official_quota_2017 → {total:0,parse_ok:0,verified:0}
corpus_tsv          1 行数据，system 三列「待核实/未判定（Phase 0 无注释来源）/待核实」未被覆盖
cli_module          0 PHASE0_GATE=PASS         # python -m 方式
cli_script          0 PHASE0_GATE=PASS         # python 脚本直跑（bootstrap 生效）
cli_artifacts       ['corpus.tsv', 'metrics.json']
SELFREVIEW_OK
```
- 无时间戳/路径：返回 dict 五个键全为计数或 sha256；`metrics.json` 的 m1/m2/m3 只有计数、比率字符串与 `error`。
- 两跑一致：`main` 既比 dict 又比两个文件字节，缺文件用 `None` 与空字节区分，避免「两边都没有」误判 PASS。
- 缺官方表容忍：`official_2017` 直接返回 0/0/0，本模块未补字段、未伪造。
- 未碰的边界：`git status` 中大量他人未提交改动依纪律 §5 不抢改、不覆盖；未执行任何 git add/commit。

## 关注点 / 待决
1. `corpus.tsv` 的 `path` 列按 `COLUMNS` 必写文件绝对路径（两跑同语料故字节相同）；「输出无绝对路径」落实在
   `run_once` 返回 dict 与 `metrics.json`。若要求 TSV 也去绝对路径，需改 Task 5 的 `COLUMNS`/口径，超出本任务写域。
2. `m1.error`（缺库时）由 Task 6 生成，会含传入的 db 路径；同参数两跑一致，本模块按「不覆盖 run() 输出」不改。
3. CLI 默认 DB 路径相对 CWD（Task 8 Step 5 从仓库根调用即可）；若从其它目录调用需显式传 `--quota-db/--derived-db`。
4. 合成 `.xlsx` 每次生成因 zip 元数据导致文件 sha256 变化（探针两次 `corpus_sha256` 不同）；门禁两跑共用同一
   语料文件，不受影响；真实语料为固定文件，问题不存在。

## 收尾
- 未写真实 sqlite；未装依赖；未改 Task 2–6 模块；**未 commit**。
- 工作区改动（本任务拥有）：`tools/qa/recon/phase0_gate.py`、`tests/test_recon_phase0_gate.py`、
  本目录 `task-7-report.md` / `task-7-red.txt` / `task-7-green.txt` / `task-7-selftest.txt`。

---

# Fix round 1（2026-11-23）

Review：2 Important + 1 Minor，**全部已修**；仍停在绿，未提交。

## 逐项关闭

| # | 级别 | 修复 | 覆盖测试 |
|---|------|------|----------|
| 1 | Important | `main()` 原只有手工探针验证；新增 3 个自动化用例：PASS（rc=0 / `PHASE0_GATE=PASS` / 两产物落 `--out` / 临时目录清理）、FAIL（monkeypatch `run_once` 让第二跑返回不同 dict → rc=1 / `PHASE0_GATE=FAIL` / 不落产物 / 临时目录仍清理）、建目录失败（`--out` 指向已存在文件 → rc=1 / 仍打印 FAIL）。 | `test_main_pass_prints_marker_and_copies_artifacts`、`test_main_fail_when_runs_diverge`、`test_main_prints_fail_when_out_dir_cannot_be_created` |
| 2 | Important | `os.makedirs(out_dir, exist_ok=True)` 从 `try` 外移入；`mkdtemp` / `run_once` / 拷产物也统一由一个外层 `except Exception` 兜住 → 任一失败都打印 `PHASE0_GATE=FAIL` 并返回 1，`finally` 始终清理两个临时 run 目录。Task 8 可无条件依赖标记。 | `test_main_prints_fail_when_out_dir_cannot_be_created`（旧实现在此路径直接抛异常、无标记） |
| 3 | Minor | 默认路径不再 CWD 相对：新增模块级 `_REPO_ROOT`（由 `__file__` 上溯四级，导入为模块时也计算），四个默认值全部 `os.path.join(_REPO_ROOT, ...)`；bootstrap 复用 `_REPO_ROOT`。从 `C:\Users\admin\AppData\Local\Temp` 以 `PYTHONPATH` 导入实测四个默认值仍指向 `D:\dsh\计价软件\...`。 | 手工锚（模块常量打印），不改用例 |
| 4 | Minor | `m1.error` 缺库时可能 embed quota-db 路径：属 Task 6 `coverage()` 的返回字段，本任务按「不覆盖 `run()` 输出」不改；同参数两跑一致，不影响门禁。仅留痕。 | — |

原 brief 用例 `test_two_runs_are_byte_identical` 保持逐字未动；新用例用模块级 helper `_make_corpus` / `_gate_args`，金额来源与 brief 原夹具同源（A/直接工程费 238.53、总造价 300.00 同一次复算，未跨组拼对）。

## 跑绿证据（Fix round 1）

命令（review 指定）：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7-fix
```
```
....                                                                     [100%]
EXIT=0
```
显式计数复跑（证据 `task-7-fix1-green.txt`）：
```
collected 4 items
tests\test_recon_phase0_gate.py ....                                     [100%]
============================== 4 passed in 7.88s ==============================
EXIT=0
```
相关回归（全部 `tests/test_recon_*.py`，显式文件名避开本机既有的 multipart/onnxruntime 收集错误）：
```
============================= 60 passed in 12.73s =============================
EXIT=0
```
探针复跑（`task-7-selftest.txt` 同口径）：`run_once_equal=True`、`no_timestamp_path=True`、
`m2_zeros=True`、`cli_module=0 PHASE0_GATE=PASS`、`cli_script=0 PHASE0_GATE=PASS`、`SELFREVIEW_OK`。

## 收尾（Fix round 1）
- 未写真实 sqlite；未装依赖；未改 Task 2–6 模块；**未 commit**。
- 新增证据文件：`task-7-fix1-green.txt`。两份 `progress.md` 接续卡已同步本轮修复结果。

---

# Final review fix（2026-11-23）

整支终审 2 个 Important，**全部已修**；未提交。

## 逐项关闭

| # | 级别 | 修复 | 覆盖测试 |
|---|------|------|----------|
| 1 | Important（空语料静默 PASS） | 新增 `EmptyCorpusError`；`run_once` 在 `selected == 0` 或 `write_tsv` 返回 0 数据行时抛错，不落「表头-only + 全零指标」；`main` 单独捕获它，stdout 打印 `PHASE0_GATE=FAIL` + `FAIL reason: 空语料：未选中任何书`，返回 1，不拷产物。 | `test_run_once_raises_on_empty_corpus`、`test_main_fails_on_empty_corpus`（断言无 PASS 标记、无产物）、`test_main_fails_when_all_books_unusable`（有书但 `priced=0` 全被排除） |
| 2 | Important（`superseded` 审计丢失） | `write_manifest.COLUMNS` 16 列**未动**；`run_once` 另调 `evaluate(books)` 取审计底稿，新增 `excluded.tsv`（UTF-8 无 BOM / `\t` 分隔 / `\n` 行尾），表头 `book_id / path / exclude_reason / superseded_by`；被取代副本的原因规范成 `superseded`、`superseded_by` 填胜者 `book_id`；按 `(exclude_reason, book_id)` 排序；加入 `_ARTIFACTS` → 参与两跑字节比对与拷到 `--out`；返回 dict 增 `excluded` 计数与 `excluded_sha256`。 | `test_excluded_tsv_records_superseded_copy`（重复副本语料：1 selected / 1 excluded；`superseded` 行的 `superseded_by` == 胜者 book_id）；PASS 用例增断言三产物均已拷贝 |

`excluded.tsv` 用 tab 分隔（与 `corpus.tsv` 同族；finding 里的逗号仅为列名罗列）；每个被排除的 book **恰好一行**，不重复输出被取代副本。
未改 Task 1–6 模块，未写真实 sqlite，未装依赖。

## 自动化证据（Fix2）

命令（终审指定）：
```
PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7-fix2
```
```
........                                                                 [100%]
EXIT=0
```
显式计数（证据 `task-7-fix2-green.txt`）：
```
collected 8 items
tests\test_recon_phase0_gate.py ........                                 [100%]
============================== 8 passed in 3.32s ==============================
EXIT=0
```
相关回归（全部 `tests/test_recon_*.py`）：`70 passed, 1 warning in 11.98s`，EXIT=0。
探针复跑：`run_once_equal=True`、`no_timestamp_path=True`、`m2_zeros=True`、
`cli_module=0 PHASE0_GATE=PASS`、`cli_script=0 PHASE0_GATE=PASS`、
`cli_artifacts=['corpus.tsv', 'excluded.tsv', 'metrics.json']`、`SELFREVIEW_OK`。

## 真实门禁复跑（终审指定）

```
PYTHONIOENCODING=utf-8 python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon
PHASE0_GATE=PASS
EXIT=0
```
产物核对：`corpus.tsv` 21 行 = 表头 1 + **20 本数据行**（满足 20 本要求）；
`excluded.tsv` 217 行 = 表头 1 + 216 条审计行，其中 `superseded` 行 91 条；`metrics.json` 33 行。
`baseline_20261123.md`（Task 8 产物）**未改动**；`corpus.tsv` / `metrics.json` 因门禁重跑被同内容重写，
并新增 `excluded.tsv`。

## 收尾（Final review fix）
- 未 commit；证据 `task-7-fix2-green.txt`；两份 `progress.md` 接续卡已同步。
