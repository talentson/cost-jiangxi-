# 终审必修 3 项 + 连带 2 项：最终修复报告

- 角色：修复工程师（fix-final）
- 时点：2026-12-03 04:0x（Asia/Shanghai）
- 基线解释器：`./.venv/Scripts/python.exe`（Python 3.12.15）
- 环境：`TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1`
- 全量结果：**1150 passed / 0 failed / 3 skipped，578.66s，EXIT=0**（修前 1140 passed / 1 failed / 3 skipped）
- 提交：`cd1c651`（代码 + 用例）+ 本报告单独提交

## 结论

五项全部修完，未放宽任何断言（只把「把 bug 钉成契约」的两处期望改到新口径，并各自补了更严的断言）。
新增 10 条用例，基线 1140 → 1150，全量 0 failed。

---

## 1. 表-04/表-09 合计写 0.00（假数字）→ 已修

**改法**（`tools/engine/cost_report.py`）：

- 新增模块级常量 `NO_AMOUNT = "—"`：**全表统一的「没有值」占位符**，不许用 0.00 冒充。
- `_std_sheet(..., no_detail=...)`：明细为空（`_std_bills()` 取不到清单明细）时
  1. 金额列一律写 `"—"`（数据行与合计行都是），**不再求和成 0.00**；
  2. 先插一行说明：`序号="—"`、`清单名称="分部分项明细：本工程为多专业汇总，无逐条清单明细，分部分项合计见表-08"`（表-09 同措辞，前缀改「综合单价明细」），`合价="—"`；
  3. 说明行不带金额，`source` 留空——不另造第三个 source 取值，机检按 `source in (computed, copied_from_source)` 过滤时自然跳过它。

**实测**（`_tmp/fix_demo/造价成果书.xlsx`，合盛路三专业）：

```
== 表-04分部分项
   ('序号','清单编码','清单名称','项目特征','单位','工程量','综合单价','合价','source')
   ('—', None, '分部分项明细：本工程为多专业汇总，无逐条清单明细，分部分项合计见表-08', None,None,None,None,'—', None)
   ('合计', None,None,None,None,None,None,'—','合计')
== 表-09综合单价
   ('—', None, '综合单价明细：本工程为多专业汇总，无逐条清单明细，分部分项合计见表-08', None,None,None,'—', None)
   ('合计', None,None,None,None,None,'—','合计')
```

修前这两张表只有一行 `合计 0.00`，而同册表-08 分部分项是 9,083,195.18 ——「没有明细」现在读得出来，「金额为零」不再出现。

新增用例：`test_no_item_detail_writes_no_fake_zero`（断言金额既不是数字 0、也不是 "0"/"0.00"，且说明行必须存在并指向表-08）、`test_item_detail_present_keeps_numeric_total`（有明细时合计仍是 6,840.00，占位符不污染正常表）。

---

## 2. 表-13 税金丢 `depends_on_source` → 已修（选做法 a：加列）

**改法**：

- 新增 `DEPENDS_COL = "含源表依赖"`，插在 `source` **之前**（`source` 仍是最后一列，`test_source_is_last_column` 保持绿）。
- 覆盖三处：`_std_tax_rows()`（表-13 数据行）、`_std_summary_rows()`（表-08 专业行/小计行/调整行/整册行）、`_std_summary_total()`（表-08 合计行）；`_std_sheet()` 对合计行兜底：任一数据行含依赖 → 合计行为 True。
- 取数权威顺序写进 `_std_depends()`：① `result["provenance"]`（fee_engine 算的时候打的标记，唯一权威）→ ② 顶层金额块自带的 `depends_on_source` → ③ `措施费覆盖`。三者都取不到就 False，不猜。
- 同时修 `tests/test_report_standard.py:145` 那条把 bug 钉成契约的用例：`source == "computed"` 保留（金额确实是引擎按 9% 算的，改 source 反而错），新增断言「含源表依赖 必须为 True」，另补表-08 同列断言与「无依赖时不许标 True」的反向断言。

**实测**（同一份演示成果书）：

```
== 表-13税金
   ('序号','计税依据','计税基数','税率%','税金','合计','备注','含源表依赖','source')
   (1,'税前工程造价', 9416408.15, 9, 847476.73, 10263884.88, None, True, 'computed')
   ('合计', None, 9416408.15, None, 847476.73, 10263884.88, None, True, '合计')
== 表-08 合计行
   ('合计','项目级合计',None, 9083195.18, 0,0, 115821.65, 0, 217391.32, 0, 9416408.15, 847476.73, 10263884.88, True, '合计')
```

现在单拿表-13 给审计看，`source=computed` 旁边就写着「含源表依赖 True」——不会被读成「税金全部由引擎复算」。
表-08 里「措施费源表覆盖调整」行也是 `True`，「分专业明细合计」行是 `False`（那三行确实不依赖源表），口径逐行可追。

新增用例：`test_table13_flags_source_dependency`、`test_table08_flags_source_dependency`、`test_table13_dependency_false_when_no_source_override`。

---

## 3. doctor 临时目录不回落 `gettempdir()` → 已修

**改法**（`tools/engine/doctor.py::_temp_dir`）：

- `TEMP` → `TMP` 都没有非空值时，回落 `tempfile.gettempdir()`，读数里新增 `"来源"` 字段写明用的是哪一层：
  `"系统默认（TEMP/TMP 未设置，回落 tempfile.gettempdir()）"` / `"环境变量 TEMP/TMP"`。
- **回落只在两个变量都没设时发生**：显式指了不可写路径就如实报不可写，不许拿平台默认目录救回来。

**实测**：

```
# A) TEMP/TMP 都未设置（终审现场）
{"路径": "D:\\dsh\\计价软件", "可写": true,
 "来源": "系统默认（TEMP/TMP 未设置，回落 tempfile.gettempdir()）"}
全绿= True

# B) 显式设不可写路径（回落不得救）
{"路径": "D:/dsh/_pt/__no_such_dir__", "可写": false, "来源": "环境变量 TEMP/TMP"}
全绿= False
```

`test_unwritable_temp_dir_turns_red` **未改**，仍绿（`tests/test_doctor.py::test_unwritable_temp_dir_turns_red`）。
新增两条成对用例：`test_temp_dir_falls_back_to_system_default_when_unset`、
`test_explicit_unwritable_path_is_not_rescued_by_fallback`（后者守「设了不可写就报红」，防后人把回落写宽）。

---

## 4. 既有失败 `test_negative_m2_result_is_successful_probe` → 已修

**根因**（实测确认）：探针写的是**解析后**的解释器路径（`tools/qa/a0_3_precheck_probes._interpreter()` = `str(Path(sys.executable).resolve())`），
而用例拿裸 `sys.executable` 比；相对调用时裸值带一段 `\.`：

```
./.venv/Scripts/python.exe -c "import sys;print(repr(sys.executable))"
'd:\\dsh\\计价软件\\.\\.venv\\Scripts\\python.exe'
```

**改法**（`tests/test_a0_3_precheck_probes.py:197`）：比较前归一，并加一条同文件性断言（没放宽，反而更严）：

```python
assert result["interpreter"] == str(Path(sys.executable).resolve())
assert Path(result["interpreter"]).samefile(Path(sys.executable))
```

**实测**：`pytest tests/test_a0_3_precheck_probes.py -o addopts="" -q` → **7 passed**（修前该条红）。

---

## 5. 派生差异（Ruling 220 推翻「待核」）→ 已修

**改法**（`tools/engine/diff_cause.py`）：

- 枚举增第六个值 `DERIVED = "派生差异"`，`REASONS = (舍入, 单价口径不同, 工程量不同, 取费基数不同, 派生差异, 待核)`，并补 `SUGGESTIONS[派生差异]`。
- 规则插在「待核」之前：新增 `_find_derivation(diff, others)`，在**其他项**的差额里找一条能精确加出本项差额的算式（1～3 项、系数全 +1、残差 ≤ `DERIVED_TOL = 0.01`）。
- `classify()` 增可选参数 `others`（默认 None，单行调用行为不变）；`explain()` 把整表差额快照传进去。候选**排除同名行与 0 差额行**（同名行不是「其他项」的证据；0 不解释任何事）。
- 只做能精确闭环的：不做「看起来像某个税率」的乘数猜测。能被精确解释的乘数放大，放大那一笔（税金）本身就是对账表里的一行，已经落在求和里；它不在表里时税率只是猜测，仍判「待核」。

**实测**（合盛路三专业，`reconcile(HESHENGLU_PROJECT)` 全复算序）：

```
税前工程造价 | 派生差异   | …本项差额 18,708.75 可由其他项差额精确加出：18,708.75（措施费） = 18,708.75（残差 0.00 ≤ 0.01）…
费用合计     | 派生差异   | …本项差额 20,392.54 可由其他项差额精确加出：18,708.75（措施费）+ 1,683.79（税金） = 20,392.54（残差 0.00 ≤ 0.01）…
措施费       | 取费基数不同 |（项名规则先命中，不被派生规则抢走）
税金         | 单价口径不同 |（同上）
其他项目     | 待核       | 目标为 None（源表未给该值）——未对账项照旧待核
```

**改动的既有用例（两处，都是把 bug 钉成契约的那类）**：

- `tests/test_diff_cause.py::test_heshenglu_attribution_makes_sense`：原断言 `费用合计 == "待核"` → 改 `派生差异`，并新增 5 条更严的断言（证据里必须出现 18,708.75 / 1,683.79 / 措施费 / 税金 / 「残差 0.00」），另加税前工程造价一条。
- 同文件 `REASONS` 常量（五值 → 六值，独立写死，不 import 实现常量）。

新增用例：`test_derived_gap_is_explained_by_other_rows`、`test_derived_needs_exact_closure`（差一分钱闭合不上仍判待核）、`test_derived_single_row_input_still_pending`。
`test_quantity_reason_is_declared_unreachable_today` 未改仍绿，并补一条 `assert "派生差异" not in reached`（该探测每批行同名，派生规则必须不可达——它不是靠单行金额就能命中的第五条规则）。

---

## 全量测试

```
TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest tests -o addopts="" -q
→ 1150 passed, 3 skipped, 2 warnings in 578.66s (0:09:38)   EXIT=0
```

修前基线 1140 passed / 1 failed / 3 skipped → 修后 **0 failed**，新增 10 条用例。

## 演示（五步）

**A) TEMP/TMP 未设置（终审现场，本次修复的目标场景）**：五步全绿，0.489s

```
doctor    OK  解释器 3.12.15（下限 3.12 满足）；库 5 项全在；数据库 4/4 可读；临时目录 D:\dsh\计价软件 可写
reconcile OK  对账 7 项：合计差额 0.00（含覆盖），全复算差额 18,708.75，工程造价层面差 20,392.54；引用源表 1 项
explain   OK  归因 7 行：有差额 4 行、待核 1 行；最大差额 费用合计 20,392.54（派生差异）；待核项：其他项目
report    OK  五表已出；总造价 10,263,884.88（税前 9,416,408.15 + 税金 847,476.73）
compare   OK  送审 5,600.00 / 审定 4,750.00 → 审减 850.00；未计入 1 行；可盖章=否
```

**B) `TEMP=D:/dsh/_pt TMP=D:/dsh/_pt`（仓库既有纪律）**：五步全绿，0.494s，产物落在 `_tmp/fix_demo/`（本报告第 1、2 项引用的就是它）。

**C) 终审给的字面命令（不带 TEMP）在本会话内第 1 步仍 FAIL** —— 见「顾虑」第 1 条，是环境事实、不是代码问题，且 doctor 的报错文本准确。

## 顾虑

1. **本会话内 `.venv` 解释器写不了 C: 盘**（环境限制，影响终审字面命令 2 的复现）。实测
   `./.venv/Scripts/python.exe` 对 `C:\Users\admin\AppData\Local\Temp` 与 `C:\Windows\Temp` 写探针均 `Errno 13`，
   而 `D:\dsh\_pt`、`D:\dsh\计价软件\_tmp` 正常；同一时刻 `python3.13`（`C:\Users\admin\AppData\Local\Programs\Python\Python313`）
   与 MSYS `touch` 对同一 Temp 目录可写，`icacls` 显示 `LAPTOP\admin:(F)`、`LingxiSandboxUsers:(M)`。
   因此本会话里不带 TEMP 覆盖跑 demo 时，第 1 步如实报「临时目录不可写（C:\Users\admin\AppData\Local\Temp）」——
   **读数是对的**（那个进程确实写不进去），且按第 3 项要求不许拿平台默认目录把它救回来。
   要在本机复现「字面命令五步全绿」，需用能写 %TEMP% 的解释器/终端跑，或按仓库纪律带 `TEMP/TMP`。这条无法用改代码解决，如实记录。
2. **`含源表依赖` 只加在表-08/表-13**（终审点名的两处）。表-04/09/11 未加列：它们的 `source` 已经逐行区分
   `computed` / `copied_from_source`，且表-11 的覆盖残差行本身就是 `copied_from_source`；若终审要求五表统一，
   加一列即可，但会改动表-04/09 列数，我按「只改必要处」没有扩大。
3. **派生差异的候选算式只到 3 项、系数全 +1**。真实对账表里项名唯一、项数 ≲ 10，这已覆盖「措施费 + 其税金」这类
   一阶放大；更长的链（4 项以上、或含减号抵消）会落回「待核」，属于「验不出来就不猜」的方向，但若将来出现
   4 项闭合的工程，会有一条本可解释的差额仍显示待核。
4. **说明行的 `source` 留空**。这是我对「不许另造第三个 source 取值」与「说明行没有金额」的取舍：机检按
   `source in (computed, copied_from_source)` 过滤时自然跳过它。若下游有「每行 source 必非空」的硬校验，需要知会。
