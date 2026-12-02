# Task 5 报告：造价成果书导出（表-04/08/09/11/13）

- 执行人：impl-task5（subagent）
- 时间：2026-12-03
- 解释器：`./.venv/Scripts/python.exe`（Python 3.12.15），`PYTHONUTF8=1`，`TEMP=TMP=D:/dsh/_pt`
- 改动文件：`tools/engine/cost_report.py`（+302 → 最终 +387 行，**0 行删除**）、新增 `tests/fixtures_report.py`、`tests/test_report_standard.py`
- 未触碰：`tools/engine/provenance.py` / `reconcile.py` / `diff_cause.py` / 任何既有测试

---

## 0. 交付物

`export_standard(result: dict, path: str) -> str`，写出含五张江西标准表的 xlsx：

| # | sheet 名（一字不改） | 内容 | 数据行 | 合计行 |
|---|---|---|---|---|
| 1 | `表-04分部分项` | 清单项逐条：序号/清单编码/清单名称/项目特征/单位/工程量/综合单价/合价/**source** | 一清单一行 | 末行 `source=合计`，合价求和 |
| 2 | `表-08清单汇总` | 序号/单位工程/清单项数/分部分项/材料价差/管理费与利润/措施项目/其他项目/规费/未归属差额/税前工程造价/税金/合计/**source** | 无分专业=1 行；有 `分专业`=一专业一行 | 同上 |
| 3 | `表-09综合单价` | 序号/清单编码/清单名称/单位/工程量/综合单价/合价/**source** | 一清单一行（不展开人材机） | 同上 |
| 4 | `表-11措施` | 序号/项目名称/单位/工程量/计算基础/费率%/合价/依据/**source** | 一措施项一行 | 同上 |
| 5 | `表-13税金` | 序号/计税依据/计税基数/税率%/税金/合计/备注/**source** | 1 行 | 同上 |

**三条来源硬约定（本任务的全部意义）**

1. `source` 永远是**最后一列**，列名就叫 `source`，数据行取值只有 `computed` / `copied_from_source`。
2. 每表**最后一行是合计**，其 `source` 写 `合计`（不是 computed/copied）；首列也写「合计」，
   下游按 `source` 过滤数据行时不会把同一笔钱再加一遍 —— 与 `provenance.summary()`
   排除汇总层级是同一条纪律。
3. ``copied_from_source`` 必须原样活到报表里。表-08 的汇总行只要混进一笔源表值就降级为
   `copied_from_source`（`_std_merge`），不许「措施费是抄的、汇总行却标 computed」。

**版式**：表头在第 1 行（brief 的断言取 `ws[1]`，所以**不能**沿用 `cost_collect._sheet`
那种「第 1 行大标题、第 2 行列名」的版式），数据自第 2 行起；宋体 9 号、表头加粗灰底、
冻结 `A2`、按列名给列宽。

---

## 1. TDD 过程（命令与输出）

### Step 1 写失败测试

先写夹具 `tests/fixtures_report.py::DEMO_RESULT`，金额链自洽且可手算：

```
分部分项  2,238.00 + 4,602.00                        = 6,840.00   computed
措施项目  1,200.00(computed) + 3,000.00(copied_from_source) = 4,200.00
其他项目  1,000.00 / 规费 1,500.00                    computed
税前工程造价 = 6,840 + 4,200 + 1,000 + 1,500          = 13,540.00
税金 9%     = 1,218.60                                computed（depends_on_source=True）
合计        = 14,758.60
```

措施项里那条 `copied_from_source` 是钉子：报表最容易犯的错就是把「引用源表的值」顺手写成
`computed`，于是「钱对上了」被误读成「引擎独立复算一致」。

### Step 2 跑测试确认失败

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
    -m pytest tests/test_report_standard.py -o addopts="" -q
E   ImportError: cannot import name 'export_standard' from 'tools.engine.cost_report'
9 failed, 1 passed in 1.00s
```

**红得对**：9 条按预期缺实现而失败；第 10 条 `test_existing_export_still_works` 一开始就是绿的
—— 它守的是既有 `export()`，说明基线本身是通的，不是「全红所以看不出问题」。

### Step 3 实现

`cost_report.py` 新增（**全部是追加，`export()` 一个字节没动**）：

```
STANDARD_SHEETS / TOTAL_ROW / COMPUTED / COPIED   ← 口径常量
_std_merge(sources)        一行里混进源表值就降级
_std_amount(x, *keys)      兼容 {"金额","source"} 与 {"合价":...}/裸数值
_std_bills(result)         清单项归一（编码/名称/量/价/合价自洽）
_std_measures(result)      措施项归一 + 总价措施残差行
_std_tax_rows(result)      税金行，合计=基数+税金
_std_summary_rows(...)     表-08 汇总（可加平，见 §2.2）
_std_sheet(wb, ...)        表头在第 1 行 + 合计行
export_standard(result, path) -> str
```

### Step 4 跑测试确认通过

```
$ ... -m pytest tests/test_report_standard.py -o addopts="" -q
.............                                                            [100%]
13 passed in 2.21s
```

`export()` 未被改坏的证据（两次跑，改动前后同结果）：

```
改动前  tests/test_plan_report.py tests/test_recon_report.py  →  6 passed in 1.68s
改动后  tests/test_plan_report.py tests/test_recon_report.py  →  6 passed in 1.45s
git diff --numstat -- tools/engine/cost_report.py  →  302  0  tools/engine/cost_report.py
```

（302/0 = 纯追加、零删除，`export()` 与其常量、`main()` 均未变。）

### Step 5 提交

见 §5。

---

## 2. 判断与理由（三处不是照抄需求，而是自己发现的）

### 2.1 表头必须放第 1 行 —— 照抄 `_sheet` 会直接红

brief 的断言是 `assert "source" in [c.value for c in wb["表-11措施"][1]]`；`ws[1]` 是**第 1 行**。
仓库既有 `cost_collect._sheet` 的版式是「第 1 行大标题、第 2 行列名」，沿用它这条断言必红。
故 `export_standard` 自带 `_std_sheet`，表头置第 1 行；代价是少了「表-04分部分项工程量清单
计价表」这种大标题行 —— 表名已在 sheet 页签上，且成果书按表号索引，可接受。

### 2.2 表-08 一开始**加不平**，是真 bug，已修

第一版按「分部分项 / 措施项目 / 其他项目 / 规费」四列出表，拿真引擎结果一跑就露馅：

```
真引擎结果（full_cost.build）：分部分项 38,183.64 措施 609,140.63 规费 52,235.51 税前 878,639.50
按四列相加 = 699,559.78  ≠  878,639.50   （差 179,079.72）
```

差额来源是 full_cost 把管理费 73,287.06、利润 50,316.02 放在**顶层**（清单合价里不含），
且措施只累加了单价措施，漏了组织措施 55,476.64。**一张加不出税前造价的汇总表就是假表**，
故：

- 加列 `管理费与利润`（`管理费`+`利润`）：不折进「分部分项」，因为折进去会让人误以为清单
  综合单价含管理费利润；
- 加列 `材料价差`（`材料价差合计`）；
- 措施列优先取权威键 `措施项目合计`，而不是自己把明细加一遍；
- 加列 `未归属差额` = 税前造价 − 各列之和（正常 0.00）。**残差显式列出来，不藏在任何一列里**，
  这样「加得平」这件事在表上自证，而不是靠我口头保证。

修后：`38,183.64 + 0 + 123,603.08 + 664,617.27 + 0 + 52,235.51 + 0 = 878,639.50` ✔

### 2.3 表-11 会漏掉「总价措施（组织措施）」，已修

`措施一明细`/`措施二明细` 只列**单价措施**（脚手架/模板/垂直运输/进出场），组织措施在
full_cost 里只有 `措施项目合计` 一个总数（实测 664,617.27 − 609,140.63 = 55,476.64 无人认领）。
所以 `_std_measures` 在「明细与 `措施项目合计` 差 > 0.02」时补一行
`总价措施费（组织措施，未展开明细）`，`依据` 列写 `措施项目合计 − 单价措施明细`，`source=computed`。

理由：表-11 合计必须等于 `措施项目合计`，否则报表与引擎两个数并存、无人能判谁对。
**不静默摊进已有行**（那会让某一措施项金额虚高），也**不吞掉**（那会让措施费少算 5.5 万）。
调用方若自己给了全量 `措施项目` 列表，则以它为准，不补残差行。

### 2.4 `source` 缺省记 `computed`，不记 `copied_from_source`

未标来源的行按 `computed` 记（`test_missing_source_defaults_to_computed`）。理由：凭空造一笔
「这是抄来的」污染指控，与凭空洗白一样坏。真正的来源必须由 `provenance.mark()` 在算的时候打上；
本函数不猜。`税金` 行 `depends_on_source=True` 这一层信息不进 `source` 列（列只有两个取值），
落在表-13 的「备注」列（实测：「基数含引用源表措施费，非独立复算」）。

---

## 3. 实测产物（DEMO_RESULT，逐表打印）

```
== 表-04分部分项 4 x 9
  序号 | 清单编码 | 清单名称 | 项目特征 | 单位 | 工程量 | 综合单价 | 合价 | source
  1 | 010101003001 | 挖沟槽土方 | 三类土，挖深 2m 以内 | m3 | 120 | 18.65 | 2238 | computed
  2 | 010501001001 | 基础垫层 | C15 混凝土，厚 100mm | m3 | 10 | 460.2 | 4602 | computed
  合计 | | | | | | | 6840 | 合计
== 表-08清单汇总 3 x 14
  序号|单位工程|清单项数|分部分项|材料价差|管理费与利润|措施项目|其他项目|规费|未归属差额|税前工程造价|税金|合计|source
  1 | 演示工程（框架结构 6 层）| 2 | 6840 | 0 | 0 | 4200 | 1000 | 1500 | 0 | 13540 | 1218.6 | 14758.6 | copied_from_source
  合计 | … | 14758.6 | 合计
== 表-09综合单价 4 x 8
  序号 | 清单编码 | 清单名称 | 单位 | 工程量 | 综合单价 | 合价 | source
  1 | 010101003001 | 挖沟槽土方 | m3 | 120 | 18.65 | 2238 | computed
  2 | 010501001001 | 基础垫层 | m3 | 10 | 460.2 | 4602 | computed
  合计 | … | 6840 | 合计
== 表-11措施 4 x 9
  序号 | 项目名称 | 单位 | 工程量 | 计算基础 | 费率% | 合价 | 依据 | source
  1 | 综合脚手架 | m2 | 800 | 建筑面积 | | 1200 | 定额 FJ17-12-1 | computed
  2 | 安全文明施工费 | 项 | 1 | 分部分项工程费 | 43.86 | 3000 | 赣建价〔2017〕6 号 | copied_from_source
  合计 | … | 4200 | 合计
== 表-13税金 3 x 8
  序号 | 计税依据 | 计税基数 | 税率% | 税金 | 合计 | 备注 | source
  1 | 税前工程造价 | 13540 | 9 | 1218.6 | 14758.6 | 基数含引用源表措施费，非独立复算 | computed
  合计 | | 13540 | | 1218.6 | 14758.6 | | 合计
```

关键读数：**表-08 汇总行的 `source` 是 `copied_from_source`**（因为措施费里有一笔是抄的），
而两条清单项、综合脚手架、税金仍是 `computed` —— 污染只沿「含它的那一行」传播，不外溢。

## 4. 真引擎结果实测（`full_cost.build`，1 清单 + 1 机械 的样板）

```
表-04  1 行数据   表-08  1 行数据   表-09  1 行数据   表-11  7+1 行数据   表-13  1 行数据
表-08 行：分部分项 38,183.64 | 材料价差 0 | 管理费与利润 123,603.08 | 措施 664,617.27
          其他 0 | 规费 52,235.51 | 未归属 0 | 税前 878,639.50 | 税金 79,077.55
          合计 957,717.05 | source computed
引擎读数：税前造价 878,639.50 / 工程总造价 957,717.05  → 三处完全一致
表-11 合计 = 664,617.27 = 引擎「措施项目合计」（含补出的组织措施 55,476.64）
```

这条已固化成 `test_integrates_with_real_engine_result`（真调 `full_cost.build`，不是打桩）。

## 5. 测试清单（13 条）

| 测试 | 守什么 |
|---|---|
| `test_export_standard_has_five_sheets` | brief 原断言 + sheet 名不多不少不乱序 |
| `test_source_is_last_column` | 五表末列都是 `source`，且只有一列 |
| `test_data_rows_source_enum_and_heji_row` | 数据行取值只有两枚举；末行 `source=合计` 且首列写「合计」 |
| `test_table04_lists_items_with_amounts` | 表-04 列齐、合价 = 工程量×综合单价、合计 6,840 |
| `test_table09_one_row_per_item` | 表-09 一清单一行，不展开人材机 |
| `test_measure_copied_source_survives` | **copied 不被洗成 computed**；合计 4,200 |
| `test_table08_flags_source_dependency` | 汇总行含源表值 → 降级 `copied_from_source` |
| `test_table08_foots_to_pretax` | 各列相加 = 税前工程造价；未归属残差 0 |
| `test_table13_tax_fields` | 基数/税率/税金/合计；合计=基数+税金；source 只有单值 |
| `test_missing_source_defaults_to_computed` | 未标来源不臆断成 copied |
| `test_measures_cover_total_measures_residual` | 组织措施不被漏（补残差行，合计=措施项目合计） |
| `test_integrates_with_real_engine_result` | 真引擎跑通，税前/总造价/措施合计三处对齐 |
| `test_existing_export_still_works` | 护栏：`export({})` 仍只出「造价汇总」无 source 列 |

## 6. 全量回归

```
$ TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe \
    -m pytest tests -o addopts="" -q
1 failed, 1088 passed, 3 skipped, 2 warnings in 584.65s (0:09:44)
```

| 口径 | 通过 | 失败 | 跳过 |
|---|---|---|---|
| 基线（改动前） | 1075 | 1 | 3 |
| 本次（改动后） | **1088** | 1 | 3 |

- 1088 − 1075 = **13**，正好是本任务新增的 13 条用例；**既有用例零转红**。
- 唯一失败仍是基线里那条既有 M2 用例 `test_a0_3_precheck_probes::test_negative_m2_result_is_successful_probe`，
  失败原因是解释器路径字符串差异（`D:\dsh\计价软件\.\.venv\Scripts\python.exe` vs
  `D:\dsh\计价软件\.venv\Scripts\python.exe`），与报表无关，属并行 M2 任务的在飞改动。
- 报表侧定向回归（文件名含 report 的三支）：
  `test_plan_report.py + test_recon_report.py + test_report_standard.py → 6 + 13 = 19 passed`。

## 7. 顾虑（交给 lead 判）

1. **表-08/表-11 与 full_cost 的键耦合是「约定」不是「接口」**：我按 `分部分项`/`管理费`/`利润`/
   `材料价差合计`/`措施项目合计` 这五个键做加平，键名一变表就退化成「未归属差额 ≠ 0」而不是报错。
   我选了「显式残差列」而不是抛 `ValueError`：抛错会让 CLI（Task 7）在遇到未建模费用时整条链断掉，
   残差列至少让人看得见。若 lead 认为成果书宁可不发也不能带残差，改成抛错只需一行。
2. **表-08 是「单位工程」颗粒，`分专业` 分支未实测**：DEMO_RESULT 与真引擎结果都是单专业。
   多专业分支只按 `p.get(...)` 取数，没有任何真实多专业结果验证过（合盛路是三专业，但它走的是
   `reconcile()` 出 `各项` 而不是 full_cost 结果）。要覆盖需 Task 3 的 `HESHENGLU_PROJECT` 跑一遍，
   超出本任务「只创建两个测试文件」的边界，**未做**。
3. **表-09 按裁定不展开人材机**：江西标准的表-09 其实是「综合单价分析表」，逐清单展开
   人材机+管理费+利润。本表只到「一清单一行」，签字方若按标准表样式核会问「分析呢」。
   这是 brief 明确划出范围的（「另一个量级的工作」），非缺陷，但对外交付时要先说清。
4. **`费率%` 为空的处理**：措施项没给费率时写空字符串而非 0，避免「0% 却有钱」的自相矛盾读数。
   代价是列内混排 `""` 与 `float`，下游若直接 `sum()` 该列会 `TypeError` —— 我判断比写 0 安全。
5. **`sys.stdout.reconfigure` 与 `sys.path.insert` 仍在模块顶层**（原有代码），未动；
   `export_standard` 没有重复插 path（openpyxl 由既有环境提供）。
