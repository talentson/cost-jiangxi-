# 终审遗留 2 项真问题：补修报告

- 角色：实现工程师（impl-hardening）
- 时点：2026-12-03 06:41–06:56（Asia/Shanghai）
- 基线解释器：`./.venv/Scripts/python.exe`（Python 3.12.15）
- 环境：`TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1`
- 全量：**1161 passed / 3 skipped / 0 failed，599.60s，EXIT=0**
  （`pytest tests -o addopts="" --basetemp=D:/dsh/_pt/pytest_impl -q`；基线 1150 passed，新增 11 条用例，0 失败）
- 只改了 3 个实现文件 + 3 个对应测试文件 + 本报告；未派生任何子 agent；未 `add -A`、未 `reset/checkout/clean`

## 结论

两个问题都属同一类病：**系统没在说谎，但会说错话**。修法都是「让那句话自己现形」，
不是加免责声明：

| 问题 | 旧行为（实测） | 修法 | 现在 |
|---|---|---|---|
| 1 `_std_merge` 未知 source 静默降级 | `_std_merge(["unknown_third_value"])` → `"computed"` | 选 **c 透传** + 表脚核验说明 + 取值定义从 `provenance` 导入 | `"unknown_third_value"`；表末多一行「注」说明 |
| 2 `explain()` 无口径字段 | 每条只有 5 键，一个字没说差额是全复算口径 | 选 **a 加字段**（`"口径"`），不改返回结构 | 每条带 `"口径": "全复算"`/`"含覆盖"`；demo 摘要写「归因（全复算口径）」 |

未放宽任何断言：新增 11 条用例全部是更严的断言（含 2 条回归护栏，修前就已绿）。

---

## 1. `_std_merge` 对未知 source 静默降级成 `computed`

**现场**（`tools/engine/cost_report.py:145` 旧实现）：先把不认识的取值过滤掉，
剩下空表就 `return COMPUTED`。

**修前实测**（2026-12-03 06:42）：

```
unknown -> 'computed'
computed -> 'computed'
mixed    -> 'copied_from_source'
empty    -> 'computed'
```

**裁定：做法 c（原样透传）**，理由是用户给的判断成立——成果书的 `source` 列本来就是
给人看的，原样输出最诚实；抛错（b）会让「只多了个来源标签」卡住整本签字件，代价大于收益；
返回 `"unknown"`（a）是**又造一个中间态**，读者仍然不知道到底是什么来源。

### 改法

1. **取值定义只留一个事实源**：`COMPUTED` / `COPIED` / `SOURCES` 改为从
   `tools.engine.provenance` 导入（`_load_provenance()` 兼容包内导入 / `tools.engine`
   导入 / 单文件 spec 加载三种路径，与 `fee_engine._prov()` 同一套写法）。模块里不再有
   `COMPUTED = "computed"` 这类字面量。
2. **`_std_merge` 分三种情况**（docstring 里逐条写死，不许互相顶替）：
   - 没有输入（空 / `None` / 空串）→ `computed`。这是「未标来源」的既有约定，与
     `_std_amount` 同口径（不凭空造一笔污染指控），也是 `test_missing_source_defaults_to_computed` 钉住的契约。
   - 只有两个合法取值 → 全是 computed 才 computed，混进一笔 copied 就 copied（原口径不变）。
   - **出现第三种取值 → 原样透传**：按出现顺序去重，多个取值以 `+` 连接；
     单个未知值原样返回，不做小写/别名归一（归一=换词=又一个口径）。
3. **表脚（透传的配套件）**：`_std_sheet()` 里扫数据行的 `source`，只要出现非枚举取值，
   就在**合计行之后**补一行 `序号="注"` 的说明，文本为
   `SOURCE_FOOTNOTE = "source 出现非 computed/copied_from_source 的取值（%s）：本表有金额的来源既不是引擎复算、也不是引用源表，请核验数据来源后再使用。"`
   合计行样式加粗改成按行号钉死（`total_row_idx`），表脚不加粗、不影响合计行观感。
   只有两个合法取值时**一个字节都不多**（有回归用例钉住）。

### 修后实测

```
unknown -> 'unknown_third_value'
manual  -> 'Manual'
mixed1  -> 'computed+estimated'
mixed2  -> 'copied_from_source+estimated'
known   -> 'copied_from_source'
empty   -> 'computed' 'computed'          # [] / [None, ""]
```

表-04 实表（`_tmp/hard_demo/第三取值.xlsx`，一行 computed + 一行 estimated）：

```
(1, 'A1', '引擎算得项', None, 'm2', 1, 10, 10, 'computed')
(2, 'A2', '估算项',     None, 'm2', 1, 20, 20, 'estimated')      ← 原值活到报表里
('合计', None, None, None, None, None, None, 30, '合计')          ← 合计行仍是「合计」
('注', None, 'source 出现非 computed/copied_from_source 的取值（estimated）：本表有金额的
             来源既不是引擎复算、也不是引用源表，请核验数据来源后再使用。', …)   ← 表脚
```

**新增用例**（`tests/test_report_standard.py`）：

- `test_std_merge_passes_unknown_source_through`（红→绿，钉死实测值）
- `test_std_merge_known_values_unchanged`（回归护栏：两个既有取值口径不变 + 空输入仍 computed）
- `test_std_merge_unknown_mixed_with_known_keeps_both_facts`
- `test_third_source_value_is_visible_in_row_and_footnote`（行内原值 + 合计行位置 + 表脚文本）
- `test_no_footnote_when_all_sources_are_enum`（护栏：正常成果书不许被表脚污染）
- `test_cost_report_imports_source_enum_from_provenance`（正则查 `^\s*(COMPUTED|COPIED|SOURCES)\s*=\s*["']`，
  防「又写回字面量」；不靠字符串相等自我证明）

---

## 2. `explain()` 用全复算口径，返回里没有口径字段

**现场**（`tools/engine/diff_cause.py`）：`explain(result)` 优先取 `全复算各项`（对的），
但每条只有 `{"项","差额","可能原因","建议","证据"}`。**修前实测**：

```
keys      -> ['项', '差额', '可能原因', '建议', '证据']
has 口径  -> False
```

**后果（用户点出的那个现场）**：`demo_week` 摘要第 2 步「合计差额 0.00」（含覆盖口径）与
第 3 步「最大差额 20,392.54」（全复算口径）并排出现，一个字都没说这是两个账——
读者只能读成系统自相矛盾。

**裁定：做法 a（每条加 `"口径"` 字段）**，不改返回结构。`explain()` 返回 `list[dict]`，
改成 `{"口径","明细"}` 会破坏所有 `for row in explain(...)` 的调用方（`demo_week`
与后续报表）；口径对每一行都成立，逐行标注信息量相同、破坏面为零。

### 改法

1. 新增闭集常量：`CALIBER_FULL = "全复算"`、`CALIBER_WITH_OVERRIDE = "含覆盖"`、
   `CALIBERS`，并进 `__all__`。
2. `_pick_rows()` 改为同时交出口径：`(rows, 口径)`——**选哪一组行就是选口径**，
   取不到行时口径返回空串、`explain()` 直接返回空表（不产出无口径记录）。
3. `explain()` 每条记录插入 `"口径"` 字段（位次放在 `"差额"` 之后），**永不空着**：
   空着等于又回到「没说」。
4. `demo_week._explain_summary()` 摘要前缀写口径，口径值**取记录自带的字段**、不在此另算
   （另算一遍就是又一个事实源）；取不到时明写「口径未标（explain 未返回口径字段）」，
   不默认成「全复算」——那正是这次要修的病。

### 修后实测

```
单条：{'项': '税金', '差额': 1683.79, '口径': '含覆盖', ...}      # 退回「各项」
单条：{'项': '措施费', '差额': 18708.75, '口径': '全复算', ...}    # 有「全复算各项」
合盛路七行：{x['口径'] for x in explain(reconcile(HESHENGLU_PROJECT))} == {'全复算'}
```

demo 第 3 步摘要（修前「归因 7 行：…」，修后）：

```
归因（全复算口径）7 行：有差额 4 行、待核 1 行；最大差额 费用合计 20,392.54（派生差异）；待核项：其他项目
```

**新增用例**（`tests/test_diff_cause.py` / `tests/test_demo_week.py`）：

- `test_explain_records_carry_caliber_full_recompute`（红→绿）
- `test_explain_records_carry_caliber_when_falling_back`（红→绿）
- `test_explain_caliber_is_one_of_two_and_never_empty`（红→绿）
- `test_heshenglu_explain_is_labelled_full_recompute`（真实数据：7 行全标「全复算」）
- `test_explain_summary_states_caliber`（demo 摘要含「口径」「全复算」「20,392.54」，红→绿）

---

## 3. 演示回归（用户给的原命令）

```
TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -c \
  "import sys;sys.path.insert(0,'.');from tools.demo_week import run;import json;print(json.dumps(run('_tmp/hard_demo'),ensure_ascii=False,indent=1))"
```

五步全绿，`"全绿": true`，0.635s：

```
doctor    解释器 3.12.15（下限 3.12 满足）；库 5 项全在；数据库 4/4 可读；临时目录 D:/dsh/_pt 可写
reconcile 对账 7 项：合计差额 0.00（含源表措施费覆盖），全复算差额 18,708.75，工程造价层面差 20,392.54；引用源表 1 项…
explain   归因（全复算口径）7 行：有差额 4 行、待核 1 行；最大差额 费用合计 20,392.54（派生差异）；待核项：其他项目
report    五表已出（表-04/08/09/11/13）：工程总造价 10,263,884.88 元（税前 9,416,408.15 + 税金 847,476.73）；
          表-11 措施费 115,821.65 标 copied_from_source（引擎自算 134,530.40，比源表多 18,708.75）
compare   送审 5,600.00 / 审定 4,750.00 → 审减 850.00（审增合计 -570.00，审增 2 行）；…
```

第 3 步与第 2 步的口径现在在摘要里自分得开：**「合计差额 0.00（含源表措施费覆盖）」** vs
**「归因（全复算口径）…最大差额 20,392.54」**。

---

## 4. 全量

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
    -m pytest tests -o addopts="" --basetemp=D:/dsh/_pt/pytest_impl -q
1161 passed, 3 skipped, 2 warnings in 599.60s (0:09:59)     EXIT=0
```

- 修前基线 1150 passed / 0 failed / 3 skipped → 修后 1161 / 0 / 3：**新增 11 条，失败 0，跳过数不变**。
- 跑前记了时点与代码指纹（`md5sum`）：`cost_report.py b1bd7e99…`、`diff_cause.py eb7df02a…`、
  `demo_week.py dd34f7ea…`（最终代码，跑完后未再改实现）。
- 三条 skipped 与基线**同数**（3 项）。**未逐项复核身份**（`-q` 不带 `-rs`，未再花 10 分钟
  重跑取证）：这些跳过点都是「本机缺样本/缺 LibreOffice」类的 `pytest.skip`，与本次改动无关；
  若需要逐项 identity，重跑时加 `-rs` 即可。

---

## 5. 顾虑（写清，不藏）

1. **`_std_merge` 的「空输入 = computed」仍是约定，不是证明。** 有人传 `[]` 时这个函数
   说「引擎算得」，而它其实什么都不知道。这次没动它，因为它与 `_std_amount`
   的既有契约一致，且被 `test_missing_source_defaults_to_computed` 钉住（那条用例的理由是
   「凭空造污染指控和凭空洗白一样坏」）。真要更狠，应改成 `_std_merge` 返回 `""` 并在表脚
   标明「本行未标来源」——那是第三轮改动，牵动 5 张表的过滤口径，不在本次范围。
2. **混合取值的 `+` 拼接是新造的一种「列内语法」**（`computed+estimated`）。
   它只在出现第三种取值时才会产生，表脚会点名具体取值；但下游若有人按 `source == "computed"`
   精确匹配做统计，会把它算作「非复算」——这正是期望行为，只是要提前说一声。
3. **表脚是合计行之后多出来的一行。** 任何「取末行当合计」的下游解析器在第三种取值出现时
   会读到「注」行。现有 5 类读取（测试、web、demo、release 包）都按 `source == "合计"` 过滤，
   不受影响；但这是我的判断，不是他们的断言——新增的 `test_third_source_value_is_visible_in_row_and_footnote`
   把「合计行位置」也钉住了（`rows[-2]["source"] == "合计"`）。
4. **口径标签的语义边界**：「含覆盖」描述的是**用了哪一组行**（`result["各项"]`），
   不是断言「这次真的用了源表覆盖值」。工程没给 `措施费覆盖` 时两者数值相同，标签仍写「含覆盖」。
   docstring 里写清了这一层，避免读者把标签当成「一定引用过源表」的证据。
5. **未改动 web/API 侧**：`explain()` 目前只有 `demo_week` 一个调用方，若将来页面直接吐
   `explain()` 的结果，`"口径"` 会自然出现在 JSON 里（不需要前端改），但这版没验证过前端渲染。
