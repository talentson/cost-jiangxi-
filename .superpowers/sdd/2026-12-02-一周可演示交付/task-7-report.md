# Task 7 实现报告：一条命令跑通演示

- 日期：2026-12-03
- 执行者：impl-task7（子 agent，无派生）
- 基线解释器：`./.venv/Scripts/python.exe`（Python 3.12.15）
- 提交：见文末「提交」节

---

## 0. 一句话结论

`run(demo_dir)` 已把五步串成一条命令，实测 **五步全绿、耗时 0.427 秒**，产出
`造价成果书.xlsx`（合计 10,263,884.88）与 `送审审定对比.xlsx`（审减 850.00）；
关键约束"任一步 FAIL 立刻停"由两个反向用例钉住。**含覆盖口径的合计差额 0.00
没有被写成"复算一致"**——同一条摘要里同时给出全复算差额 18,708.75 与造价层面 20,392.54。

---

## 1. TDD 记录（先红后绿，逐步命令与输出）

### Step 1 写失败测试

新建 `tests/test_demo_week.py`，9 个用例：

| 用例 | 钉住什么 |
|---|---|
| `test_demo_runs_end_to_end` | brief 原始断言：全绿 + 五个步骤名与顺序 |
| `test_step_records_have_fixed_shape_and_artifacts` | 记录只有 4 键；前三步产物 `None`，后两步产物落在 `demo_dir` |
| `test_demo_is_repeatable_in_same_dir` | 同目录连跑两次不炸（覆盖写） |
| `test_report_artifact_matches_source_table` | 表-08 合计 10,263,884.88、表-13 税金 847,476.73、表-11 有 `copied_from_source` |
| `test_compare_artifact_matches_fixture` | 5600／4750／850／审增 −570／未计入 1 行／可盖章 False／TOP 首位 800 |
| `test_stops_at_doctor_failure` | doctor 红 → 只留 1 步、点名坏项、后续产物一个不许生成 |
| `test_stops_at_reconcile_exception` | 中途异常 → 停在 reconcile，异常文本进摘要（不吞） |
| `test_doctor_readings_are_in_summary` | 自检摘要要点名版本/数据库/临时目录 |
| `test_reconcile_summary_carries_both_gaps` | 摘要必须同时给合计差额与全复算差额（含 18,708.75） |

### Step 2 跑测试确认红

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
      -m pytest tests/test_demo_week.py -o addopts="" -q
E       ModuleNotFoundError: No module named 'tools.demo_week'
tests\test_demo_week.py:205: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_demo_week.py::test_demo_runs_end_to_end - ModuleNotFoundErr...
FAILED tests/test_demo_week.py::test_step_records_have_fixed_shape_and_artifacts
FAILED tests/test_demo_week.py::test_demo_is_repeatable_in_same_dir - ModuleN...
FAILED tests/test_demo_week.py::test_report_artifact_matches_source_table - M...
FAILED tests/test_demo_week.py::test_compare_artifact_matches_fixture - Modul...
FAILED tests/test_demo_week.py::test_stops_at_doctor_failure - ModuleNotFound...
FAILED tests/test_demo_week.py::test_stops_at_reconcile_exception - ModuleNot...
FAILED tests/test_demo_week.py::test_doctor_readings_are_in_summary - ModuleN...
FAILED tests/test_demo_week.py::test_reconcile_summary_carries_both_gaps - Mo...
9 failed in 1.27s
```

### Step 3 实现

- 新建 `tools/demo_week.py`：`run(demo_dir) -> dict`，五步顺序执行，任一 FAIL 立即返回。
- 修改 `app/main.py`：`/cost` 页顶部加「一键演示」卡片 + `POST /api/cost/demo`。
  动手前 `git status --short app/main.py` **无输出**（文件干净），故未跳过 Step 3。

### Step 4 跑测试确认绿

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
      -m pytest tests/test_demo_week.py -o addopts="" -q
.........                                                                [100%]
9 passed in 0.89s
```

### Step 5 全量回归

见第 4 节（含基线对照）。

---

## 2. 五步实际跑通结果（真实输出，未经修饰）

命令：

```
TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -c \
  "from tools.demo_week import run; [print(s) for s in run('out/演示')['步骤']]"
```

实际输出（摘录摘要原文）：

```
[OK] doctor
    解释器 3.12.15（下限 3.12 满足）；库 5 项全在；数据库 4/4 可读；临时目录 D:/dsh/_pt 可写
[OK] reconcile
    对账 7 项：合计差额 0.00（含源表措施费覆盖），全复算差额 18,708.75，
    工程造价层面差 20,392.54；引用源表 1 项。
    含覆盖差额 0.00 是靠 1 项引用源表换来的，不能作为引擎复算一致的证据。
    措施费引擎自算 134,530.40、源表 115,821.65，差 18,708.75。
    全复算差额 18,708.75（互斥项，不重复计汇总层级）；工程造价层面差 20,392.54。
[OK] explain
    归因 7 行：有差额 4 行、待核 3 行；最大差额 费用合计 20,392.54（待核）；
    待核项：其他项目、税前工程造价、费用合计
[OK] report
    五表已出（表-04/08/09/11/13）：工程总造价 10,263,884.88 元
    （税前 9,416,408.15 + 税金 847,476.73）；
    表-11 措施费 115,821.65 标 copied_from_source（引擎自算 134,530.40，比源表多 18,708.75）
    → D:\dsh\计价软件\out\演示\造价成果书.xlsx
[OK] compare
    送审 5,600.00 / 审定 4,750.00 → 审减 850.00（审增合计 -570.00，审增 2 行）；
    未计入合计 1 行（金额缺失，不计入但仍列出）；可盖章=否
    （只表示无行因缺数被排除，不是合规结论）；TOP候选 6 条
    → D:\dsh\计价软件\out\演示\送审审定对比.xlsx

全绿=True 耗时=0.427s
```

### 2.1 产物复核（openpyxl 回读，不是"文件存在"）

`造价成果书.xlsx` sheet：`表-04分部分项 / 表-08清单汇总 / 表-09综合单价 / 表-11措施 / 表-13税金`

表-08 项目级合计行：分部分项 9,083,195.18 + 措施 115,821.65 + 规费 217,391.32
= 税前 9,416,408.15，税金 847,476.73，**合计 10,263,884.88**（= 合盛路源表）。
表-08 里同时保留两条必须看得见的东西：

- `分专业明细合计（逐行相加）` 措施 134,530.40、税前 9,435,116.90
- `措施费源表覆盖调整（源表 115,821.65 − 引擎算得 134,530.40）` −18,708.75，`source=copied_from_source`

即：**成果书没有把 18,708.75 摊掉，也没有把引用源表的数洗成 computed。**

`送审审定对比.xlsx` sheet：`逐项对比 / 合计 / TOP审减`

| 指标 | 值 | 与夹具手算值 |
|---|---|---|
| 送审合计 | 5,600.00 | ✓ |
| 审定合计 | 4,750.00 | ✓ |
| 审减合计 | 850.00 | ✓（恒等式 5600−4750=850 成立）|
| 审增合计 | −570.00 | ✓（−120 + −450，带符号）|
| 审增行数 | 2 | ✓ |
| 未计入合计行数 | 1 | ✓（E 行金额缺失）|
| 可盖章 | False | ✓（有行被排除 → 不可盖章）|

逐项：A 20.00、B −120.00、C 800.00、D −450.00、E `None`（缺数不猜 0）。
TOP 首位 C 800.00（按量级排序，负号保留）。

### 2.2 页面按钮（Step 3）

```
$ ... python -c "from fastapi.testclient import TestClient; ..."
GET /cost 200 （页面含「一键演示」与 runDemo）
POST /api/cost/demo 200
全绿 True 步骤 ['doctor','reconcile','explain','report','compare'] 目录 D:\dsh\计价软件\out\演示
```

---

## 3. 判断与理由

### 3.1 为什么"合计差额 0.00"必须配"全复算差额 18,708.75"一起出现

`合计差额` 是**含覆盖口径**（用源表措施费 115,821.65 顶掉引擎自算 134,530.40）算出来的，
所以它必然是 0.00 —— 这个 0.00 是"引用"换来的，不是"复算一致"。
如果演示只报 0.00，客户会理解成"引擎算的和源表一样"，而事实是引擎自己算会多 18,708.75。
因此摘要里三个数并列：合计差额 0.00 / 全复算差额 18,708.75 / 造价层面 20,392.54，
并把 `reconcile` 自己的结论句原样带上。**这是"数字好看"和"数字诚实"的分界点。**

### 3.2 为什么"可盖章=False"要写进摘要并且注明不是合规结论

MIXED 夹具里 E 行金额缺失，`未计入合计行数=1` → `可盖章=False`。
这个字段的语义只有一条："没有行因缺数被排除"。它既不评价数字真假，也不评价该不该盖章。
所以对比表第 2 个 sheet 里写死一行口径：`「可盖章」只表示没有行因金额缺失被排除，
不代表数字真实或结论正确。` 页面/摘要沿用同一措辞，禁止出现"合规"二字（测试里有断言）。

### 3.3 为什么成果书取"覆盖口径"

延续 Task 5 已建立的合盛路成果书打法（`tests/test_report_standard.py::test_heshenglu_multispecialty_export`），
覆盖口径下合计正好等于源表总造价，可直接与送审值比对；引用关系由 `source` 列和表-11 的
覆盖调整行显式留痕。若改用全复算口径，成果书合计会变成 10,282,593.63 量级，
与源表不可直接比对，反而要额外解释一遍——两种都诚实，但对账/审计场景下覆盖口径更可用。

### 3.4 为什么 `材料询价单.xlsx` 这次不生成

brief 写的是"（若需要）"。询价单要走 `pending_materials.collect()` 全表扫描，
依赖现场库状态、耗时且不稳定；它不是五步链里的任何一步，塞进来会让"一条命令跑通"
变成"一条命令等三分钟，而且库一变动就红"。需要时走既有 `/api/cost/inquiry-sheet`
（页面「导出询价单」）。此裁定写入模块文档字符串，便于后续翻案。

### 3.5 为什么异常转成 FAIL 而不是抛出

演示的用途是"哪一步坏了就停在哪、说清为什么"。抛异常会让调用方只看到堆栈，
拿不到"前几步已经 OK 到哪"。所以 `run` 内每步 try/except，把
`类型: 文本` 原样写进该步 `摘要`，`全绿=False` 返回；**异常文本不吞**（有专门用例
`test_stops_at_reconcile_exception` 断言 `费率表缺市政安装工程` 出现在摘要里）。

### 3.6 为什么夹具用 importlib 按路径加载

`tests/` 没有 `__init__.py`，靠命名空间包能导入，但那依赖 `sys.path` 当前状态
（CLI 起、`app/main.py` 起、pytest 起，三者 rootdir 不同）。演示链不该被这种环境细节搞崩，
所以 `_load_fixture()` 按 `REPO_ROOT/tests/<name>.py` 直接加载。

### 3.7 保留的不确定性（不粉饰）

- `explain` 对 `费用合计 / 税前工程造价 / 其他项目` 三行仍记 `待核`（Task 4 的设计：
  项名没命中规则就不许猜单价/工程量）。演示摘要照实报"待核 3 行"，
  不为了让归因好看去改 Task 4 的规则。
- 全复算差额 18,708.75 是**互斥项**口径（不重复计汇总层级）；工程造价层面差
  20,392.54 含税金放大。两个数口径不同，摘要里并列且各自命名，不许混着引用。

---

## 4. 全量回归

命令：

```
TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
  -m pytest tests -o addopts="" -q
```

结果：**1137 passed / 1 failed / 3 skipped，579.27 秒（9 分 39 秒）**

```
E       AssertionError: assert 'D:\\dsh\\计价软...s\\python.exe' == 'D:\\dsh\\计价软...s\\python.exe'
E         - D:\dsh\计价软件\.\.venv\Scripts\python.exe
E         ?            --
E         + D:\dsh\计价软件\.venv\Scripts\python.exe
tests\test_a0_3_precheck_probes.py:197: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_a0_3_precheck_probes.py::test_negative_m2_result_is_successful_probe
1 failed, 1137 passed, 3 skipped, 2 warnings in 579.27s (0:09:39)
```

**唯一失败是既有 M2 用例**（基线就已红的 `test_a0_3_precheck_probes`，本机此处报
`test_negative_m2_result_is_successful_probe`：断言 `sys.executable` 里多了一段 `\.\.venv`
路径写法，与 Task 7 无关，是解释器路径字符串的环境问题）。

基线对照：1128 passed / 1 failed / 3 skipped → 本次 **1137 passed（+9，正好是新增用例数）
/ 1 failed（同一个既有用例）/ 3 skipped**。既有 1128 例**一例未红**。

---

## 5. 提交

```
$ git commit -m "feat(demo): 一周演示一键跑通（doctor→对账→归因→成果书→对比）" -- \
    tools/demo_week.py tests/test_demo_week.py app/main.py \
    ".superpowers/sdd/2026-12-02-一周可演示交付/task-7-report.md"
[feat/import-pricing 371c9c1] feat(demo): 一周演示一键跑通（doctor→对账→归因→成果书→对比）
 4 files changed, 833 insertions(+)
```

提交 hash：**371c9c1**（分支 `feat/import-pricing`）

| 文件 | 行数 | 性质 |
|---|---|---|
| `tools/demo_week.py` | +334 | 新建 |
| `tests/test_demo_week.py` | +210 | 新建 |
| `app/main.py` | +44 | 仅新增（「一键演示」卡片 + JS + `/api/cost/demo`）|
| `task-7-report.md` | +245 | 本报告 |

提交后复跑：`9 passed in 0.87s`；`git status --short` 对三个代码文件**无输出**（工作树干净）。
纪律自查：未派生 subagent；未用 `git reset --hard` / `git checkout --` / `git clean` / `git add -A`；
只改了 `app/main.py` 一个既有文件，且它是**纯新增**（0 删除）。

---

## 6. 评审 fix 第 1 轮（Important 1 / Important 2 / M1）

评审裁定：判定 A、B 通过，无 Critical，2 条 Important。以下逐条对应修法，**每条都配了
"能变红"的证明**——修完不加护栏，下一轮还会以另一种形状回来。

### 6.1 Important 1：`0.00` 与 `18,708.75` 必须成对断言

**病**：`test_reconcile_summary_carries_both_gaps` 只字面断言 `18,708.75`。
把「合计差额 0.00」从摘要删掉，测试仍绿 → 演示退化成"只报刺眼的大数"
（或反过来只报好看的 0.00），两种都是误导。

**修**：该用例改为**三者齐在，缺一即红**：

```python
assert "合计差额 0.00" in summary, "表头的「合计差额 0.00」被删了（结论句里残留的 0.00 不算数）"
assert "0.00" in summary
assert "18,708.75" in summary
assert "引用源表" in summary, "必须点明 0.00 是引用换来的，不是复算平的"
```

为什么多写一条 `"合计差额 0.00"`：`reconcile()` 的结论句里本来就有「含覆盖差额 0.00」，
只断言裸 `"0.00"` 会被结论句兜住，表头那个数被删了也照样绿。变异验证（见 6.4）
正好撞上这个情形，所以这条加强断言是必要的，不是画蛇添足。

### 6.2 Important 2：`_load_fixture` 纳入对应步骤的 `try`

**病**：两处 `_load_fixture(...)` 在 `try` 之外（`:266`、`:322`）。夹具被删/语法错时
异常逃出 `run()`，调用方拿到堆栈而不是 `{"步骤": [...], "全绿": False}`，
破坏"总返回 dict、坏在哪一步"的契约；页面上会变成 500 而不是一条 FAIL 记录。

**修**：

- `reconcile` 步骤：`_load_fixture("fixtures_heshenglu")` 与取 `HESHENGLU_PROJECT/TARGET`
  一并进 `try`，失败记 `夹具加载失败（fixtures_heshenglu）：类型: 文本`；
  另加空值守卫——夹具在但 `units` 空（被改坏）也记 FAIL，不是继续跑出空对账。
- `compare` 步骤：`_load_fixture("fixtures_audit")` 移入原有 `try`。

**新增两条测试**（两个调用点各一条，证明不是只修了一处）：

| 用例 | 断言 |
|---|---|
| `test_fixture_load_failure_stops_at_reconcile` | `isinstance(r, dict)`、键集仍是三键、`全绿=False`、步骤只剩 `["doctor","reconcile"]`、摘要含「夹具加载失败」+「fixtures_heshenglu」+ 原始异常文本、`产物=None`、成果书未生成 |
| `test_fixture_load_failure_stops_at_compare` | 停在第 5 步（前四步保留）、摘要带原始 `SyntaxError` 文本、`造价成果书.xlsx` 在而 `送审审定对比.xlsx` 不在 |

### 6.3 M1：算不出全复算差额时不许静默

**病**：`_measure_self_computed()` 返回 `None` 时 `caveat` 是空串，report 摘要那句
「比源表多 18,708.75」无声消失——缺席的那个数会被读成 0。

**修**：`measure_src`/`measure_self` 任一为 `None` 时，摘要显式写
`；⚠ 无法计算全复算差额：全复算明细里没有措施费行，引擎自算值取不到`
（另一种情形写「项目未给「措施费覆盖」，本次不是覆盖口径」）。

**新增测试** `test_report_summary_says_so_when_full_recalc_gap_unknown`：
monkeypatch 让 `_measure_self_computed` 返回 `None`，断言摘要含「无法计算全复算差额」
且**不含** `copied_from_source`（算不出来就不许装作算出来了）。

> 用例数说明：评审口径是 9 → 11（两条夹具用例）。实际做到 **9 → 12**，多出的一条是 M1 的护栏。
> 理由：M1 与 Important 1 是同一类病（缺席被当成 0），不加断言下一轮会以别的形状回来。

### 6.4 变异验证（证明断言真的会咬人）

把 `_reconcile_summary` 改成"只报全复算差额"（即评审担心的退化形态），实跑：

```
$ ... -m pytest tests/test_demo_week.py -o addopts="" -q
E       AssertionError: assert '合计差额' in '对账 7 项：全复算差额 18,708.75，工程造价层面差 20,392.54；
        引用源表 1 项。含覆盖差额 0.00 是靠 1 项引用源表换来的，不能作为引擎复算一致的证据。…'
tests\test_demo_week.py:281: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_demo_week.py::test_reconcile_summary_carries_both_gaps - As...
1 failed, 11 passed in 1.02s
```

注意失败信息里结论句仍带 `0.00` —— 这正是 6.1 加强断言的由来。验证完立即还原，
还原后复跑 `12 passed in 0.94s`。

### 6.5 修完实测

主链实跑（`run('out/演示')`）：五步全绿，**0.417 秒**，摘要与修复前逐字一致
（合计差额 0.00 / 全复算差额 18,708.75 / 工程造价层面 20,392.54 / 引用源表 1 项 /
10,263,884.88 / 850.00 / −570.00 / 可盖章=否），说明三条修复没有动任何数字。

目标用例：**12 passed in 0.94s**。
全量回归：见 6.6。

### 6.6 全量回归（fix 后）

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest tests -o addopts="" -q
FAILED tests/test_a0_3_precheck_probes.py::test_negative_m2_result_is_successful_probe
1 failed, 1140 passed, 3 skipped, 2 warnings in 573.82s (0:09:33)
```

- 1140 passed = fix 前 1137 + 本次新增 3 条护栏（9 → 12 用例）。
- 唯一失败仍是既有 M2 `test_a0_3_precheck_probes`（解释器路径字符串 `\.\.venv`），与 Task 7 无关。
- **没有一条原本绿的用例转红。**
