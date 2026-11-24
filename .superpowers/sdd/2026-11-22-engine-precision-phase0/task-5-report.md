# Task 5 报告：清单落盘 `corpus.tsv`

> 执行者：subagent（Task 5）｜日期：2026-11-22｜仓库：`D:\dsh\计价软件`
> 计划：`docs/superpowers/plans/2026-11-22-engine-precision-phase0.md` Task 5
> 简报：`.superpowers/sdd/2026-11-22-engine-precision-phase0/task-5-brief.md`

## 1. 状态

**DONE**——简报 Step 1 的测试**逐字**先红后绿（`ModuleNotFoundError` → 2 passed）；
另补 1 条覆盖测试（`rows` 写行数 + 缺列补空串），同样先红后绿。
最终 `tests/test_recon_write_manifest.py`：**2 passed**，退出码 0。
端到端外部锚通过：合成件 `scan_dir → select → write_tsv → read_tsv` 落出的 `corpus.tsv`
无 BOM / 无 CRLF / 16 列 / `rows` 列 = 明细行数 / `profession_block` 有值 / 两跑逐字节相同。
**未提交**（用户 2026-11-22 选择「全部完成再提交」）。

## 2. 改动文件（工作区，未提交）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tools/qa/recon/write_manifest.py` | 新建 | `COLUMNS` / `write_tsv` / `read_tsv` / `to_text`；只写调用方指定的那一个 TSV |
| `tests/test_recon_write_manifest.py` | 新建 | 2 条（1 条简报原文逐字 + 1 条 Round B 覆盖） |
| `.superpowers/sdd/.../task-5-red.txt` | 新建 | RED 原始输出（`ModuleNotFoundError` × 2） |
| `.superpowers/sdd/.../task-5-green.txt` | 新建 | GREEN 原始输出（`38 passed`） |
| `.superpowers/sdd/.../task-5-recon-suite.txt` | 新建 | 同目录回归输出（`38 passed`） |
| `.superpowers/sdd/.../task-5-e2e-probe.py` / `.txt` | 新建 | 端到端探针脚本与原始输出（可复现） |

未改动：`tools/qa/recon/` 下既有 4 个模块（`env_check.py` / `read_sheets.py` /
`scan_corpus.py` / `select_corpus.py`）、`tools/engine/*`、任何 sqlite；
**未安装任何依赖**；**未 commit**。`git status` 里其他 M/?? 条目是**别的 Agent 的并行改动**，
未抢改、未覆盖、未 `git add`。

## 3. 公开接口

| 符号 | 契约 |
|---|---|
| `COLUMNS: tuple[str, ...]` | spec §4 的 16 列，**顺序固定**：`book_id, path, sha256, family, profession_block, system_id, system_source, system_confidence, rows, t01_rows, t09_rows, t04_a, t04_total, priced, usable, exclude_reason` |
| `write_tsv(rows: list[dict], path: str) -> int` | 写 UTF-8 **无 BOM** / `\t` 分隔 / `\n` 行尾 / 表头第一行的 TSV；**不排序**（调用方负责）；返回写入的**数据行数**（不含表头）；父目录不存在时自动建 |
| `read_tsv(path: str) -> list[dict]` | 读回 `list[dict]`，值均字符串，缺列补 `""`；用 `utf-8-sig` 读（带 BOM 的外来文件也能读） |
| `to_text(value) -> str` | 单元格取值 → 文本（`None`→`""`；bool→`true/false`；`Decimal`/float→定点；int→十进制；list/tuple/dict→`; ` 拼接） |

## 4. 规则落法（简报 Step 3 + spec §4 逐条对照）

| 规则 | 实现 |
|---|---|
| `csv.DictWriter(delimiter="\t", lineterminator="\n")` | 用 `csv.writer` + 同参数（列值已按 `COLUMNS` 预投影，等价于 DictWriter 的 `restval=""`） |
| 缺列补空串 | `_cell()` 取不到 → `to_text(None)` → `""`；**不写 `None`、不写 0 充数** |
| `Decimal` 用 `str()` | 实际用 `format(v, "f")`：`Decimal("1E+2")` → `100`（不是 `1E+2`），`Decimal("1000.00")` → `1000.00`（保两位） |
| 写入前不排序（排序由调用方负责） | `write_tsv` 只按入参顺序逐行写；**模块内无 `sort`、无 `set`** |
| **`rows` 列写 `len(book["rows"])`**（简报重点） | `_cell()` 对 `rows` 列：值是 list/tuple → `str(len(value))`；已是数字 → 原样落 |
| `t01_rows` / `t09_rows` 写整数 | int 原样（`to_text` → `str(int)`），不转 float |
| UTF-8 无 BOM | `open(..., encoding="utf-8")`（无 `utf-8-sig`）→ 首字节不是 `EF BB BF`（实测） |

## 5. 补的覆盖测试（Round B）

简报正文写了、但 Step 1 片段没锁的一条，合成 1 条测试覆盖（先红后绿）：

| # | 规则 | 断言 |
|---|---|---|
| 1 | `rows` 列是**行数**不是 list 的 repr | `rows=[{a},{b},{c}]` → `got["rows"] == "3"` |
| 2 | 缺列补空串 | `system_id` / `system_source` / `system_confidence` → `""` |
| 3 | 金额不出科学计数法 | `t04_total == "1234.56"` 且不含 `"E+"` |
| 4 | `t01_rows` / `t09_rows` / `priced` 是整数 | `"0"` / `"3"` / `"3"` |
| 5 | `profession_block` 取 `profession` | `profession="装饰"` → `profession_block == "装饰"` |
| 6 | 布尔列可读 | `usable=True` → `"true"` |

## 6. RED / GREEN 证据

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_write_manifest.py -q --basetemp=...\sdd-t5
```

RED（`task-5-red.txt`）:

```
FF                                                                       [100%]
E       ModuleNotFoundError: No module named 'tools.qa.recon.write_manifest'
FAILED tests/test_recon_write_manifest.py::test_roundtrip_keeps_columns_and_utf8
FAILED tests/test_recon_write_manifest.py::test_rows_column_is_row_count_0
Exit code: 1
```

GREEN（`task-5-green.txt`，含同目录回归）:

```
......................................                                   [100%]
```

> 38 passed = 本文件 2 条 + `env_check` / `read_sheets` / `scan_corpus` / `select_corpus` 同目录 36 条。

## 7. 外部锚（端到端，`.superpowers/sdd/.../task-5-e2e-probe.py` 可复现）

合成两本 xlsx（取费表族，含「装饰工程」关键字）→ `scan_dir` → `select(limit=5)` →
`write_tsv` → `read_tsv`：

```
scanned=2 selected=2 rows_written=2
BOM=False CRLF=False tabs_per_line=[15, 15, 15]
book_id	path	sha256	family	profession_block	system_id	system_source	system_confidence	rows	t01_rows	t09_rows	t04_a	t04_total	priced	usable	exclude_reason
b_装饰工程_cf8c6ad4	...\b_装饰工程.xlsx	cf8c6ad4…	取费表族	装饰				1	1	0	12.50	20.00	1	true
a_261d988c	...\a.xlsx	261d988c…	取费表族	其他				2	2	0	438.53	500.00	2	true

keys == COLUMNS: True
b_装饰工程_cf8c6ad4 | rows_col=1 scan_rows_len=1 | profession_block='装饰' | usable='true' | t04_total='20.00' | priced='1'
a_261d988c       | rows_col=2 scan_rows_len=2 | profession_block='其他' | usable='true' | t04_total='500.00' | priced='2'
两跑一致: True
```

| 锚 | 结果 |
|---|---|
| 无 BOM | ✓ 首字节非 `EF BB BF` |
| 无 CRLF（行尾纯 `\n`） | ✓ |
| 每行 15 个 `\t`（16 列） | ✓（表头 + 2 数据行） |
| 表头 == `COLUMNS` | ✓ 逐项相等 |
| `rows` 列 = 明细行数 | ✓ 1/1、2/2 |
| `profession_block` 有值 | ✓ 装饰 / 其他（`select` 给的是 `profession`，见 §8 偏差 1） |
| 金额原样 | ✓ `12.50` / `438.53`（保两位小数） |
| 两跑逐字节相同 | ✓ |

## 8. 实现要点 / 口径裁决（偏差）

| # | 偏差 | 依据 | 实际做法 |
|---|---|---|---|
| 1 | **`profession_block` 回退取 `profession`** | 简报只说「缺列补空串」；但 Task 4 的 `select` 产出的是 **`profession`**（task-4-report.md §12：「`profession` 取值：建筑/装饰/安装/市政/其他（可直接落 `profession_block` 列）」），spec §4 的列名却是 `profession_block` | `profession_block` 缺时回退读 `profession`；两个都没有 → `""`。**不回退**就不该让 Task 7/8 额外搬运字段 |
| 2 | **`Decimal` 用 `format(v,"f")` 而非 `str(v)`** | 简报写「`Decimal` 用 `str()`」；但 `str(Decimal("1E+2")) == "1E+2"`（科学计数法），会破坏「两跑逐字节可比 + 人工可读」 | 用 `format(v, "f")`：`1E+2` → `100`、`1000.00` → `1000.00`（小数位不变）。这是 `str()` 的**超集**语义（定点化），不改变任何数值 |
| 3 | **`usable` 落 `true`/`false` 而非 `1`/`0`** | 简报未规定；`usable` 在 `select` 里是 bool | 落 `true`/`false`（可读、且与 `""`（无值）区分得开）。若下游要 `1/0`，一行可改 |
| 4 | **父目录不存在时自动创建** | 简报未规定；Task 7 要写到 `out/qa/recon/` | `os.makedirs(parent, exist_ok=True)`（仅父目录，不动别的） |
| 5 | **`read_tsv` 用 `utf-8-sig` 读** | 简报未规定 | 读侧宽容：带 BOM 的外来文件也能读（首列名不会带 `﻿`）。写侧严格无 BOM |
| 6 | **额外导出 `to_text`** | 简报只要求 3 个符号 | 公开 `to_text` 便于 Task 6/7/8 复刻同一套取值口径（尤其 Decimal 定点化） |

## 9. 自查

| 检查项 | 结果 |
|---|---|
| BOM | 两个新文件首字节均非 `EF BB BF`；写出文件实测无 BOM ✓ |
| CRLF / tab / 尾随空白 | 两个新文件：无 CRLF、无 tab 字符、无尾随空白 ✓ |
| 行宽 | 模块最长 94 列、测试最长 77 列（无 >110 行）✓ |
| 行尾 | 写出的 TSV 纯 `\n`（无 `\r\n`）✓ |
| 浮点意外 | `Decimal("1E+2")`→`100`、`1e20`→`100000000000000000000`、`238.53`→`238.53`、`0.1`→`0.1`；`Decimal("NaN"/"Infinity")` 原样落（不做数值判断）✓ |
| 确定性 | 模块内**无 `set`、无 `sort`、无时间戳、无随机**；两跑逐字节相同（实测）✓ |
| 空输入 | `write_tsv([], p)` → 返回 0，只写表头 ✓ |
| 残缺行 | `read_tsv` 遇短行补 `""`、多余列丢弃（`restval=None`→`""`，`restkey` 丢弃）✓ |
| 含 `\t`/`\n` 的值 | 由 `csv` 最小引号规则转义，`read_tsv` 原样读回（实测 `a\tb` 与 `l1\nl2`）✓ |
| 只读边界 | 只写调用方指定的那一个 TSV；无 sqlite 写、无依赖安装、未解密容器、未 commit ✓ |

## 10. 回归与收集

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py tests/test_recon_read_sheets.py \
    tests/test_recon_scan_corpus.py tests/test_recon_select_corpus.py tests/test_recon_write_manifest.py -q \
    --basetemp=...\sdd-t5
→ collected 38 items；38 passed
```

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests -q --collect-only --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0（无收集错误）
```

> 不带两个 `--ignore` 的 `--collect-only` 会在 `test_app_api.py`（缺 `python-multipart`）与
> `test_ocr_quota_parser.py`（`onnxruntime_pybind11_state` DLL 错配 → numpy `_core` 缺失）报 2 个
> 收集错误——这是 Task 1/2/3/4 报告已记的**本机既有环境缺陷**，与本任务无关；本任务未安装/升级任何依赖。
>
> **未跑全量执行套件**：本任务只**新增** 2 个文件、未改任何既有文件（新增模块不被既有代码
> import），回归风险≈0；已用「同目录 38 passed + 全量收集 EXIT=0 + 端到端外部锚」作证据。

## 11. 风险与遗留

1. **Task 7 的两跑一致门禁**：排序在调用方（`write_tsv` 不排序）。Task 7 必须按 `book_id`
   排序后再调 `write_tsv`，否则两跑字节不同——**这是设计如此**（简报明示「排序由调用方负责」）。
2. **`system_id` / `system_source` / `system_confidence` 恒空串**：`select`（Task 4）不产出体系字段，
   本模块只序列化、不编体系（spec §4 规则 6：无法判定即「待核实」，不默认任何一套）。
   **Task 7/8 若要出体系列，必须在调用方显式填**（否则报告的体系节只能是「待核实」）。
3. **`profession_block` 是「专业组」不是「专业块」**：本列取的是 `select` 的 `profession`
   （建筑/装饰/安装/市政/其他，**一本书一个值**）；spec §4 规则 4 的「一书多专业块」
   （`〖xx工程部分〗` 分块计本）在 Phase 0 未落到本列（`scan_book` 的 `blocks` 未进 `COLUMNS`），
   Phase 1 再处理。
4. **`exclude_reason` 只在**有值**时非空**：选中书为 `""`（空单元格），被排除书为
   `errors:…` / `priced=0` / `t04_total=None` / `version_ambiguous:…` / `superseded:…`（Task 4 口径）。
5. **多值单元格用 `; ` 连接**：本列无多值字段；若将来加列（如 `superseded` 路径列表），
   `to_text` 的 list 分支会落成 `; ` 拼接、`\t` 会被 `csv` 转义。

## 12. 给下游（Task 7 / Task 8）的接口提示

- `write_tsv(books, path) -> int`：`books` = Task 4 `select()` 的输出（一本一个 dict）；
  **先自己按 `book_id` 排序**再调；返回数据行数（不含表头）。
- `read_tsv(path) -> list[dict]`：值全是字符串；`rows` 列已是**行数**字符串；缺列 `""`。
  （Fix round 1 后新增可选 `strict=True`，见 §13。）
- `COLUMNS` 即表头顺序，报告里引用列名直接用它，别另起一套。
- 金额列 `t04_a` / `t04_total` 是**定点小数文本**（`Decimal` 保原小数位，如 `438.53`）；
  下游做数值计算前请 `Decimal(...)` 解析，**别用 float**（`438.53` 的 float 尾数会引入误差）。

---

# Fix round 1（评审 findings 返修）

> 评审结论：Needs fixes。5 条 findings（1 Critical / 2 Important / 2 Minor）**全部已修**，
> 每条都补了**先红后绿**的测试。

## 13. 状态

**DONE**——Fix round 1 全部 findings 已修；新增/改写的测试**先红后绿**（RED 5 failed → GREEN 11 passed）。
最终 `tests/test_recon_write_manifest.py`：**11 passed**，退出码 0；
同目录回归（5 个 recon 测试文件）**47 passed**；全量 `--collect-only` **EXIT=0**。
**未提交**（用户 2026-11-22 选择「全部完成再提交」）。

## 14. Findings 逐条修法

| # | Finding | 修法 | 覆盖测试 |
|---|---|---|---|
| **C1** | 体系三列缺时落**空串**，违背 spec §4「无法判定即 `待核实`」 | 新增 `_system_cells(book)`：`system_id` 缺/空 → `待核实` / `未判定（Phase 0 无注释来源）` / `待核实`；`system_id` 有值 → id 原样、来源缺 → `未标注`、置信度缺 → `待核实`。**三列永不为空串** | `test_system_columns_explicit_when_absent`、`test_system_columns_partial_metadata_never_blank`（后者遍历断言三列 `!= ""`） |
| **I1** | 表头断言从 `COLUMNS` 反推（非独立） | 新增 `_LITERAL_HEADER`（**写死的 16 名元组**）：断言 `COLUMNS == _LITERAL_HEADER` **且** 原始首行 `== "\t".join(_LITERAL_HEADER)`（且 15 个 `\t`） | `test_header_line_matches_literal_column_names` |
| **I2** | Decimal 用例是普通定点值，`E+` 断言无效 | 补真边界：`Decimal("1E+2")`→`"100"`、`Decimal("NaN")`/`±Infinity`→`""`、`Decimal("0.00001")`→`"0.00001"`、`Decimal("-12.30")`→`"-12.30"`；**float 口径**有限 → `format(Decimal(str(v)),"f")`、非有限 → `""`（`1e20` → `100000000000000000000`，无 `e`） | `test_decimal_policy_edges`、`test_float_policy_edges` |
| **M1** | 转义往返 / 空输入 / 短行未覆盖 | 补 3 条：值含 `tab`/`\n`/`"` 原样读回；`write_tsv([], p)` → 返回 0 且文件**只有表头一行**；短行 → 缺的列补 `""` 不抛错 | `test_embedded_tab_newline_quote_roundtrip`、`test_empty_rows_writes_header_only`、`test_read_tsv_fills_short_rows` |
| **M2**（可选） | `read_tsv` 无表头校验 | 新增 `read_tsv(path, strict: bool = False)`：`strict=True` 且表头 ≠ `COLUMNS` → 抛 `ValueError`（消息带期望/实际表头）；**默认 `strict=False` 行为完全不变** | `test_read_tsv_strict_validates_header` |

## 15. 数值口径（评审 Important 2 的正式定义，已写进模块 docstring）

| 输入 | 输出 | 说明 |
|---|---|---|
| 有限 `Decimal` | `format(v, "f")` | 定点；`Decimal("1E+2")` → `"100"`、`Decimal("1000.00")` → `"1000.00"`（保原小数位）；**不出科学计数法** |
| 有限 `float` | `format(Decimal(str(v)), "f")` | 先转十进制字符串再进 `Decimal`（避开 `repr` 的二进制尾数与指数记法）；`238.53`→`"238.53"`、`1e20`→`"100000000000000000000"` |
| 非有限 `Decimal`（`NaN`/`±Infinity`） | `""` | 没有可落盘的金额语义；**不写 `NaN`/`Infinity` 冒充金额** |
| 非有限 `float`（`nan`/`±inf`） | `""` | 同上（用 `math.isfinite` 判） |
| `int` | `str(v)` | 十进制 |
| `bool` | `true` / `false` | 在 `int` 之前判（`bool` 是 `int` 子类） |

> **金额字段（`t04_a` / `t04_total`）预期是 `Decimal`**（引擎全程 Decimal，避免二进制尾数噪声）；
> float 只是兜底路径。已在模块 docstring 与 §16 明确写下。

## 16. 体系三列口径（评审 Critical 1 的正式定义）

| `system_id` | `system_source` | `system_confidence` | 触发条件 |
|---|---|---|---|
| `待核实` | `未判定（Phase 0 无注释来源）` | `待核实` | `system_id` 缺/空（**没有 id 就没有体系判定，也就没有「判定的来源」可标**） |
| 原样 | `未标注` | `待核实` | `system_id` 有值、来源缺/空 |
| 原样 | 原样 | 原样 | 三者齐全 |
| 原样 | 原样 | `待核实` | `system_id` + 来源有、置信度缺/空 |

> **三列永不为空串**（`test_system_columns_partial_metadata_never_blank` 遍历断言）。
> 本模块**只序列化**，不替调用方判定体系：判定与来源由调用方给，缺了才落上面的标签
> （spec §4 规则 6：无法判定即「待核实」，不默认任何一套）。

## 17. 覆盖测试与命令

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_write_manifest.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t5-fix
```

RED（`task-5-fix1-red.txt`，把 Fix 前的模块换回去跑出来的真红）:

```
..FF.FF...F                                                              [100%]
FAILED tests/test_recon_write_manifest.py::test_system_columns_explicit_when_absent
FAILED tests/test_recon_write_manifest.py::test_system_columns_partial_metadata_never_blank
FAILED tests/test_recon_write_manifest.py::test_decimal_policy_edges
FAILED tests/test_recon_write_manifest.py::test_float_policy_edges
FAILED tests/test_recon_write_manifest.py::test_read_tsv_strict_validates_header
E       AssertionError: assert '' == '待核实'
E       TypeError: read_tsv() got an unexpected keyword argument 'strict'
Exit code: 1
```

GREEN（`task-5-fix1-green.txt`）:

```
...........                                                              [100%]
```

同目录回归（`task-5-fix1-recon-suite.txt`）:

```
...............................................                          [100%]
```

全量收集（`task-5-fix1-collect.txt`）:

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests -q --collect-only --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0
```

> 两个 `--ignore` 仍是本机既有环境缺陷（`python-multipart` 缺失 / `onnxruntime` DLL 错配），
> 与本任务无关；本任务未安装/升级任何依赖。

## 18. 端到端外部锚（`task-5-fix1-e2e-probe.txt`，脚本 `task-5-e2e-probe.py` 可复现）

```
scanned=2 selected=2 rows_written=2
BOM=False CRLF=False tabs_per_line=[15, 15, 15]
book_id	path	sha256	family	profession_block	system_id	system_source	system_confidence	rows	t01_rows	t09_rows	t04_a	t04_total	priced	usable	exclude_reason
b_装饰工程_f161f99e	...\b_装饰工程.xlsx	f161f99e…	取费表族	装饰	待核实	未判定（Phase 0 无注释来源）	待核实	1	1	0	12.50	20.00	1	true
a_3f85e31c	...\a.xlsx	3f85e31c…	取费表族	其他	待核实	未判定（Phase 0 无注释来源）	待核实	2	2	0	438.53	500.00	2	true

keys == COLUMNS: True
两跑一致: True
```

| 锚 | 结果 |
|---|---|
| 体系三列**不留空** | ✓ 全缺 → `待核实` / `未判定（Phase 0 无注释来源）` / `待核实` |
| 无 BOM / 无 CRLF / 16 列 | ✓（与 Fix 前同） |
| `rows` 列 = 明细行数 | ✓ 1/1、2/2 |
| 金额定点、无科学计数法 | ✓ `12.50` / `438.53` |
| 两跑逐字节相同 | ✓ |

## 19. Fix round 1 附带修正（自查发现，非评审 findings）

1. **证据文件的编码**：PowerShell 的 `Tee-Object` 把 pytest 输出写成了 **UTF-16LE**，
   且控制台代码页把中文打成了乱码。本轮所有 `.txt` 证据改为**直接由 Python 写 UTF-8**
   （`subprocess` 捕获 → `decode("utf-8")` → `write(encoding="utf-8", newline="\n")`），
   RED 里的中文断言现在是可读的 `assert '' == '待核实'`。
2. **float 有限性判定**改用 `math.isfinite`（stdlib，不算新依赖），比 `v != v`/`in (inf,-inf)`
   判法更直白；行为等价。
3. **`read_tsv` 的短行处理**由 `DictReader` 改成**按表头逐列取值**（`csv.reader`），
   短行补 `""`、多余列丢弃，行为与 Fix 前一致但更显式。

## 20. Fix round 1 后的文件与风险

| 文件 | 状态 |
|---|---|
| `tools/qa/recon/write_manifest.py` | 改（体系三列显式标签 + 数值口径 + `strict` 参数） |
| `tests/test_recon_write_manifest.py` | 改（11 条：2 条原有 + 9 条 Fix 新增/改写） |
| `.superpowers/sdd/.../task-5-prefix-module.py` | 新建（**Fix 前的模块副本**，仅用于复现 RED，不参与生产调用） |
| `.superpowers/sdd/.../task-5-fix1-{red,green,recon-suite,collect,e2e-probe}.txt` | 新建（证据） |

- `COLUMNS` **内容未变**（16 名同序）；新增的 `_LITERAL_HEADER` 是测试侧的**独立写死**副本。
- 未改动其他模块；无 sqlite 写；未安装依赖；**未 commit**。
- **遗留风险**：Task 7 若把 `select()` 的结果直接落盘，体系三列会是「未判定」标签
  （这是**正确**的——Phase 0 无注释来源）；Task 7/8 若拿到真实体系判定，调用方显式传
  `system_id` / `system_source` / `system_confidence` 即可，**有 id 就绝不会有空的来源/置信度**。

---

# Fix round 2（剩余 Minor 回归返修）

> 评审结论：Needs fixes（1 条 Minor 回归）。已修 + 补测试 + 先红后绿。

## 21. 状态

**DONE**——Fix round 2 的 1 条 Minor 回归已修。
最终 `tests/test_recon_write_manifest.py`：**12 passed**，退出码 0；
同目录回归（5 个 recon 测试文件）**48 passed**；全量 `--collect-only` **EXIT=0**。
**未提交**（用户 2026-11-22 选择「全部完成再提交」）。

## 22. Finding 修法

| # | Finding | 修法 | 覆盖测试 |
|---|---|---|---|
| **M2（round 2）** | `DictReader` → `csv.reader` 改写后**不再跳过物理空行**：默认 `strict=False` 会为每条空行产出一个「全空 dict」的**伪数据行**，违反「默认行为不变」，且会给清单添**虚行** | 新增 `_is_blank_row(raw)`：**空 list 或所有字段都是 `""`** → 不是数据行。`read_tsv` 里：① 表头取**首个非空行**（表头前的空行跳过）；② 数据行逐条判 `_is_blank_row` → 跳过。`strict=True` 的表头校验**不变**（表头必须逐项等于 `COLUMNS`，错/多列都抛 `ValueError`） | `test_read_tsv_skips_blank_lines`（默认与 `strict=True` 都只返回 2 条数据行；错表头 `strict=True` 仍抛 `ValueError`） |

## 23. 与旧 `csv.DictReader` 语义的逐案对照（实测）

| 场景 | 旧 `DictReader` | 修后 `read_tsv` | 说明 |
|---|---|---|---|
| 数据行之间有物理空行 | 2 行 | **2 行** ✓ 一致 | 修前是 3 行（多一条伪数据行） |
| 一行「全是空字段」（15 个 `\t`） | 3 行 | **2 行** | 有意为之：全空行不是数据行 |
| 表头前有空行 | 2 行（但表头解析错乱，`fieldnames=[]`） | **1 行**（表头正确解析） | 有意为之：修前表头前空行会把表头吃掉 |
| 全是空行 | 0 行 | 0 行 ✓ | |
| 空文件 | 0 行 | 0 行 ✓ | |
| 只有表头 | 0 行 | 0 行 ✓ | |
| 末尾有空行 | 1 行 | 1 行 ✓ | |
| CRLF + 空行 | 2 行 | 2 行 ✓ | |

> **与旧行为的差异只有一处，且是向「更正确」的方向**：旧 `DictReader` 把「全空字段行」
> 和「表头前的空行」当数据/表头处理（后者会把表头解析坏），修后统一按「空行不是数据行」处理。
> 评审要求的「默认行为不变」指的是**不再为物理空行产出伪数据行**，这一点已达成。

## 24. 覆盖测试与命令

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_write_manifest.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t5-fix2
```

RED（`task-5-fix2-red.txt`）:

```
...........F                                                             [100%]
>       assert len(default) == 2
E       AssertionError: assert 4 == 2
E        +  4 = len([{'book_id': 'A', ...}, {'book_id': '', ...}, {'book_id': '', ...}, {'book_id': 'C', ...}])
FAILED tests/test_recon_write_manifest.py::test_read_tsv_skips_blank_lines
Exit code: 1
```

GREEN（`task-5-fix2-green.txt`）:

```
............                                                             [100%]
```

同目录回归（`task-5-fix2-recon-suite.txt`）:

```
................................................                         [100%]
```

全量收集（`task-5-fix2-collect.txt`）:

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests -q --collect-only --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0
```

## 25. Fix round 2 后的文件与自查

| 文件 | 状态 |
|---|---|
| `tools/qa/recon/write_manifest.py` | 改（新增 `_is_blank_row`；`read_tsv` 跳空行 + 表头取首个非空行；模块 docstring 补「空行不是数据行」） |
| `tests/test_recon_write_manifest.py` | 改（12 条：新增 `test_read_tsv_skips_blank_lines`） |
| `.superpowers/sdd/.../task-5-fix2-{red,green,recon-suite,collect,e2e-probe}.txt` | 新建（证据） |

| 自查项 | 结果 |
|---|---|
| `COLUMNS` 内容 | **未变**（16 名同序） |
| BOM / CRLF / tab / 尾随空白 | 两个文件：无 BOM、无 CRLF、无 tab、无尾随空白 ✓ |
| 确定性 | 无 `set`、无 `sort`、无时间戳；两跑逐字节相同 ✓ |
| 只读边界 | 只写调用方指定的那一个 TSV；无 sqlite 写、未装依赖、**未 commit** ✓ |
| 端到端锚 | `task-5-fix2-e2e-probe.txt`：体系三列显式标签、无 BOM/CRLF、`rows`=行数、两跑一致 ✓ |
| 遗留风险 | 清单里**不会**再出现「全空 dict」的伪数据行；Task 7 的两跑门禁与 Task 8 的行数统计不再被空行污染 ✓ |
