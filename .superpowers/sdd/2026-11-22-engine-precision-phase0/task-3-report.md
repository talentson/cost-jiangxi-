# Task 3 报告：语料扫描（报表族、专业块、行数、金额）

> 执行者：subagent（Task 3）｜日期：2026-11-22｜仓库：`D:\dsh\计价软件`
> 计划：`docs/superpowers/plans/2026-11-22-engine-precision-phase0.md` Task 3
> 简报：`.superpowers/sdd/2026-11-22-engine-precision-phase0/task-3-brief.md`

## 1. 状态

**DONE_WITH_CONCERNS** — 简报 4 条断言全绿（`-q` 退出码 0 / `-v` 显示 `4 passed`）；
对两本真书（清单族锚书、取费表族真书）做了外部锚核对，恒等式内的关键金额全部回表对上；
`scan_dir` 的「不可读书只记 errors、不崩整轮」与「两跑结果一致」均实测通过。
**未提交**（用户 2026-11-22 选择「全部完成再提交」）。

Concerns 是三处**必须记录的口径/范围裁决**（详见 §10），不是缺陷：
1. 比 Task 3 简报多出 `name/mtime/size/compile_date` 四个元数据字段（为下游 Task 4 / plan
   「Type consistency」补的），`compile_date` 按「不猜」置 `None`；
2. 简报 Step 4 写「Expected: 3 passed」，但简报 Step 1 + 上级任务书明确是 **4 个测试**
   （含 unreadable 用例）——以 4 个为准；
3. 本仓库 `addopts = "-q"`，命令里再 `-q` 变成 `-qq`，pytest 不打计数行（与 Task 1/2 同一现象），
   故 GREEN 计数证据用 `-v` 补跑。

## 2. 改动文件（工作区，未提交）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tools/qa/recon/scan_corpus.py` | 新建 | `classify` / `scan_book` / `scan_dir`；只读、异常收进 `errors`、记 `reader` |
| `tests/_recon_fixtures.py` | 新建 | `make_xlsx(tmp_path, name, rows_by_sheet)`（Task 7 复用，R4 统一夹具） |
| `tests/test_recon_scan_corpus.py` | 新建 | 4 个测试（按简报原文，补 `Decimal` import） |
| `.superpowers/sdd/.../task-3-red.txt` | 新建 | RED 原始输出 |
| `.superpowers/sdd/.../task-3-green.txt` | 新建 | GREEN `-q` 原始输出 |
| `.superpowers/sdd/.../task-3-green-v.txt` | 新建 | GREEN `-v` 原始输出（带 `4 passed` 计数行） |

未改动：`tools/engine/pricing.py`、`tools/cli.py`、`tools/web/*`、`tools/reports/*`、
`tools/import_/gbq_xls.py`、`tools/qa/recon/read_sheets.py`（只读消费）；未写任何 sqlite；
未安装任何依赖；未解密任何 GBQ/GSP 容器。
`git status` 里其他 M/?? 条目是**别的 Agent 的并行改动**，未抢改、未覆盖、未 `git add`。

## 3. 公开接口

| 符号 | 契约 |
|---|---|
| `classify(sheet_names: list[str]) -> str` | 同时含「表-08」「表-09」→`清单族`（优先）；含 `(3)/(2)/(1)`、`工程预`、`取费` →`取费表族`；否则`其他` |
| `scan_book(path: str) -> dict` | 恒定返回、不抛；字段见下 |
| `scan_dir(root: str) -> list[dict]` | 递归 `.xls/.xlsx/.xlsm`；路径排序保证可复现；跳过 `~$` 锁文件；单本失败只记 `errors` |

`scan_book` 字段（**前 12 个是简报原字段**，后 4 个为下游补的元数据）：

| 字段 | 类型 | 口径 |
|---|---|---|
| `path` | str | 传入路径（原样 `os.fspath`） |
| `family` | str | `classify` 结果；读表异常时保持 `其他` |
| `blocks` | list[dict] | `{"name","a","total"}`；由 `〖…工程部分〗`/`【…】` 开块；无块标记 → `[]`（不虚构） |
| `t01_rows` | int | 取费表族主明细表解析行数（清单族/其他 = 0） |
| `t09_rows` | int | 清单族主明细表解析行数（取费表族/其他 = 0） |
| `rows` | list[dict] | `{"code":str,"unit":str,"qty":Decimal|None,"price":Decimal|None,"amount":Decimal|None}` |
| `t04_a` | Decimal\|None | 汇总表首个「直接工程费/分部分项」行的「最后一个可转数值」 |
| `t04_total` | Decimal\|None | 汇总表最后一个「造价合计/总造价/投标报价合计/总计」行的值 |
| `priced` | int | 只数 `qty` 与 `amount` 都非 `None` 的明细行 |
| `errors` | list[str] | 读表/解析异常文本（`str(exc)`）；**收集不抛**，`select` 据此排除 |
| `warnings` | list[str] | 「未取到」类事实（缺汇总表/缺明细表/缺总造价行），不影响筛选 |
| `reader` | str\|None | `xlrd`/`openpyxl`/`gbq_xls`（来自 `read_sheets_with_reader`，R7） |
| `name` | str | 去扩展名的文件名（Task 4 版本分组用） |
| `mtime` / `size` | float / int | `os.stat`；缺文件回落 `0.0`/`0` |
| `compile_date` | None | Phase 0 无统一可信来源，按「不猜」置 `None`（版本规则回落 mtime/size） |

## 4. RED（先失败）

命令（PowerShell 等价写法；简报写的是 bash 式 `PYTHONIOENCODING=utf-8 ...`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3
```

输出（原文另存 `task-3-red.txt`）：

```
FFFF                                                                     [100%]
================================== FAILURES ===================================
_________________________ test_classify_two_families __________________________
    def test_classify_two_families():
>       from tools.qa.recon.scan_corpus import classify
E       ModuleNotFoundError: No module named 'tools.qa.recon.scan_corpus'
tests\test_recon_scan_corpus.py:21: ModuleNotFoundError
________________________ test_scan_blocks_and_amounts _________________________
>       from tools.qa.recon.scan_corpus import scan_book
E       ModuleNotFoundError: No module named 'tools.qa.recon.scan_corpus'
_____________________ test_empty_price_book_is_not_priced _____________________
E       ModuleNotFoundError: No module named 'tools.qa.recon.scan_corpus'
____________ test_unreadable_book_records_error_and_does_not_raise ____________
>       import tools.qa.recon.scan_corpus as sc
E       ModuleNotFoundError: No module named 'tools.qa.recon.scan_corpus'
=========================== short test summary info ===========================
FAILED tests/test_recon_scan_corpus.py::test_classify_two_families - ModuleNo...
FAILED tests/test_recon_scan_corpus.py::test_scan_blocks_and_amounts - Module...
FAILED tests/test_recon_scan_corpus.py::test_empty_price_book_is_not_priced
FAILED tests/test_recon_scan_corpus.py::test_unreadable_book_records_error_and_does_not_raise
EXIT=1
```

与简报预期 `ModuleNotFoundError: tools.qa.recon.scan_corpus` 一致。
（模块级 `from tests._recon_fixtures import make_xlsx` 成功——`tests` 作为命名空间包可导入，
不需要 `tests/__init__.py`；Task 7 用同一写法。）

## 5. GREEN（跑绿）

命令（简报原命令，`-q`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3
```

输出（`task-3-green.txt`）：

```
....                                                                     [100%]
EXIT=0
```

> 本仓库 `pyproject.toml` 里 `addopts = "-q"`，命令再加 `-q` 即 `-qq`，pytest **不打**
> `N passed` 摘要行（只打 `.. [100%]`）。与 Task 1/2 报告同一现象，故补跑 `-v` 让计数可见。

`-v` 证据（`task-3-green-v.txt`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3
```

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 4 items

tests\test_recon_scan_corpus.py ....                                     [100%]

============================== 4 passed in 1.83s ==============================
EXIT=0
```

（首轮 `-v` 为 `4 passed in 1.79s`；修复 §6.1 的 qty 列误判后按同命令复跑为 `1.83s`，
文件里存的是复跑后的最终输出。）

**简报 Step 4 写「Expected: 3 passed」是笔误**：Step 1 的片段 + 上级任务书都明确 4 个测试
（`test_unreadable_book_records_error_and_does_not_raise` 是后补的）。实测 `collected 4 items /
4 passed`，以 4 为准。

## 6. 实测发现与口径裁决（真书核对）

用 `read_sheets_with_reader` 只读盘点了 `samples/` 下 151 本，并对两本真书逐字段核对
（一次性脚本放临时目录 `C:\Users\admin\AppData\Local\Temp\opencode\t3_*.py` / `t3_verify.py`，
**未入库**）。

### 6.1 【缺陷→修复】表名行「分部分项工程量清单与计价表」污染表头识别

首轮 GREEN 后做外部锚核对，清单族锚书 `rows[0]` 是
`qty=Decimal('1')`（错误，应为 `146.36`）：表-08 第 1 行是表名
`分部分项工程量清单与计价表`，其中「工程量清单」的**「工程量」**被 `_KW_QTY` 命中到第 0 列，
`first()` 就把「数量列」误判成第 0 列（序号）。

**根因定位**（非试错）：表头扫描把「长文本标题行」也当成了列名。
**修复**：`_header_map` 只认长度 ≤ 8 的短标签列，`len(t) > 8` 的表名/工程名称/标段/页脚一律跳过。
修复后复核：`qty=Decimal('146.36')`、`price=Decimal('0.65')`、`amount=Decimal('95.13')`、`unit='m2'` 全对；
4 个测试复跑仍 `4 passed`。

### 6.2 两族真书的「汇总表」与「多专业块」在哪

| 事实 | 实测 |
|---|---|
| 清单族锚书 `samples/nas_工程样本/建筑工程.xls` | `reader=gbq_xls`；24 张表；`表-04 单位工程投标报价汇总表` 里 r04「分部分项工程」=258753.27、r32「投标报价合计=一+二+三+四+五」=**355564.14**（字符串单元格）；无 `〖…〗` 标记 → `blocks=[]` |
| 取费表族真书 `samples/兴丰和园5#/兴丰和园5#基础以上建筑.xls` | 表：`(4)工程预算书`/`(3)工程预（结）算表`/`(2)价差汇总表`/`(1)工程造价取费表`/`Sheet1`；`(1)` 表 A1 单元格写「表-04」，含 `〖土建工程部分〗`、`〖装饰工程部分〗` 两块 |
| 取费表族「总造价」的标签 | 块级用「土建造价合计」「装饰工程造价合计」；书末 r60「**土建装饰安装总计**」=**2757807.32**（真正的合计）。故 `_TOTAL_LABELS` 除简报三词外**必须含「总计」**，否则 `t04_total` 会错取装饰块的 9112.59 |
| `(3)工程预（结）算表` 明细列 | 两行表头（r05/r06）：`序/定额编号/项目名称/单位/数量/单价(元)/工资/总价(元)/工资`；`总价` 在第 7 列，最后一列是「工资」——所以 `rows.amount` 必须按**列**取，不能「取整行最后一个数值」 |

### 6.3 关键金额外部锚（全部对上，未写进逻辑）

```
清单族锚书   : family=清单族 | t04_a=258753.27 | t04_total=355564.14 | reader=gbq_xls
取费表族真书 : family=取费表族 | t04_a=893231.85 | t04_total=2757807.32 | reader=gbq_xls
              blocks=[('土建工程部分',893231.85,2748694.73), ('装饰工程部分',3687.66,9112.59)]
              t01_rows=58 | rows[0].code='A3-66换' qty=14.287 amount=24244.32
```

### 6.4 与简报的偏差（都在本报告说明）

| 偏差 | 简报原文 | 实际做法 | 理由 |
|---|---|---|---|
| 测试数量 | Step 4「Expected: 3 passed」 | 4 个测试 | 简报 Step 1 片段 + 上级任务书明确 4 个（含 unreadable）；`4 passed` |
| `Decimal` import | 片段用了 `Decimal(...)` 却没 import | 测试文件加 `from decimal import Decimal` | 照抄会 `NameError`；与 Task 2 片段同类问题 |
| 「找表-01（取费表族）」 | 字面像有一张叫「表-01」的表 | 取费表族实际明细表是 `(3)工程预（结）算表`（其 A1 单元格写「表-01」） | 真书无「表-01」表；按 `(3)`/「工程预（结）算」定位 |
| 多专业块在「表-04」 | 「表-04 里 `〖…工程部分〗`」 | 真书的 `〖…〗` 在 `(1)工程造价取费表` 里（该表 A1 写「表-04」）；清单族 `表-04` 无 `〖…〗` | 实测如此；`_find_summary` 两族都覆盖，`blocks` 由标记开 |
| `总计` 标签 | total 只列「造价合计/总造价/投标报价合计」 | 追加「总计」 | 不追加会把书末真合计 2757807.32 漏掉（§6.2） |
| 额外元数据字段 | 简报 12 字段 | 追加 `name/mtime/size/compile_date` | Task 4 简报「Consumes」+ plan「Type consistency」要求；见 §10.1 |

## 7. 实现要点

- **异常边界**：`read_sheets_with_reader(path)` 用 `try/except Exception` 包住（Task 2 双读器失败会抛
  `ValueError`），异常文本 `str(exc)` 进 `errors` 并**立即返回**默认值（`family=其他`、`rows=[]`、
  `priced=0`、`reader=None`）；`_analyze` 再包一层 `try/except`，解析异常也只记 `errors`。
  `scan_dir` 因此绝不会因单本崩掉。
- **模块级导入** `from ... import read_sheets_with_reader`，使测试 `monkeypatch.setattr(sc, ...)` 能拦截。
- **明细表**：按表头关键字（`定额/编号/编码`、`单位/计量单位`、`数量/工程量`、`单价/综合单价`、
  `合价/总价` 优先于 `金额`）定位列；「合价/总价」优先解决表-08「金额（元）」是跨列组表头的问题。
  无表头关键字时退回默认列位 `(1,3,4,5,7)`（合成夹具口径）。跳过空 code / 表头词 / 小计合计行。
  金额一律 `cell_num` → `Decimal|None`，不猜数。
- **汇总表**：`t04_a` = 首个 a 标签行、`t04_total` = 最后一个 total 标签行，值取该行最后一个可转数值；
  `blocks` 由 `〖…〗/【…】` 开块，块内 `a`=首个直接工程费、`total`=块内最后一个「造价合计」，
  书末「…总计」是全局、不归块。无块标记 → `blocks=[]`（不虚构专业块）。
- **`priced`**：`qty is not None and amount is not None` 的行数；空价/占位行不算。
- **`scan_dir`**：`dirnames.sort()` + `filenames` 排序 → 两跑字节级可复现（Task 7 门禁前提）；
  跳过 `~$` 锁文件与非表格扩展名。
- **只读**：只 `os.stat` + `read_sheets_with_reader`（内部只读），无写入、无 sqlite、无依赖安装。

## 8. 自查（不新增功能，只验证口径）

| 检查项 | 结果 |
|---|---|
| 4 个测试 | `-q` 退出 0（4 dots）；`-v` `4 passed in 1.83s` |
| 清单族锚书外部锚 | `t04_total==355564.14` ✓、`t04_a==258753.27` ✓、`reader==gbq_xls` ✓、`family=清单族` ✓ |
| 取费表族真书外部锚 | `t04_total==2757807.32` ✓、2 个专业块 ✓、`rows[0].code='A3-66换'` ✓、`family=取费表族` ✓ |
| 修复后表-08 列位 | `qty=146.36`、`price=0.65`、`amount=95.13`、`unit=m2` 全对（§6.1） |
| 不可读书隔离 | `scan_dir` 目录放「好书 + 损坏 .xls」→ 未抛异常，坏书 `errors` 非空、`rows=[]`、`family=其他`、`priced=0` |
| 两跑一致性 | 同一目录 `scan_dir` 两次，`[(k,str(v))]` 归一化后完全相等 ✓ |
| `classify` 边界 | `['表-08','表-09']`→清单族；`['(3)...','(1)...']`→取费表族；`['Sheet1']`→其他；清单族优先（含 `(3)` 仍判清单族）|
| 硬编码锚数字 | `grep 355564\|2508038\|3000000\|893231\|2757807\|258753\|2748694 scan_corpus.py` → **无匹配**（锚值只在测试与本报告） |
| 代码风格 | 3 个新文件：行长 ≤110、无尾随空白、无 UTF-8 BOM |
| 版本元数据 | `name`=去扩展名文件名；`mtime`=float、`size`=int（真书）；缺文件回落 `0.0/0`；`compile_date=None` |

## 9. 回归与收集

同目录回归（产品解析器 + Phase 0 前三个任务，30 条）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py tests/test_recon_read_sheets.py \
    tests/test_recon_scan_corpus.py tests/test_gbq_xls.py -v \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-reg
→ 30 passed in 7.62s
```

全量收集（带 Task 1/2 记录的两个本机既有环境缺陷 `--ignore`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --collect-only -q \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-collect \
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0（无收集错误）
```

> 不带两个 `--ignore` 的 `--collect-only` 会在 `test_app_api.py`（缺 `python-multipart`）与
> `test_ocr_quota_parser.py`（`onnxruntime_pybind11_state` DLL 错配）处报 2 个收集错误——
> 这是 Task 1/2 报告已记的**本机既有环境缺陷**，与本任务无关，本任务未安装/升级任何依赖。
>
> **未跑全量执行套件**：本任务只**新增** 3 个文件、未改任何既有文件（新增模块不被既有代码
> import，`_recon_fixtures.py` 不匹配 `test_*.py` 故不被收集为测试），回归风险≈0；
> 已用「同目录 30 passed + 全量收集 EXIT=0 + 两本真书外部锚」作证据。若终审要求，
> 可按 Task 2 §9 同口径补跑（预期 627+4=631 passed, 2 skipped）。

## 10. 风险与遗留（给评审/下一任务）

> **注意：本 §10 的第 3 / 4 / 5 条已被 §12「Fix round 1」取代**（清单族改取 表-09 定额行、
> 多块 `t04_a` 求和、`t04_total` 全局/块合计分治）。请以 §12 为准，§10 旧文留作沿革记录。

1. **多出的 4 个元数据字段**：Task 3 简报只列 12 字段；`name/mtime/size/compile_date` 是
   为 Task 4 简报「Consumes」和 plan「Type consistency」（明示 `scan_book` 用 `mtime/size/compile_date`）
   补的，避免 Task 7 的 `run_once` 走真实 `scan_dir → select` 时缺键。**额外 dict 键对 Task 3 测试无害**；
   若终审要求严格 12 字段，删这 4 个即可（但 Task 4 需自行从 `path` 派生）。
2. **`compile_date=None`（未取得）**：真书里有「编制日期：2024年7月22日」，但 Phase 0 没有
   「统一、可信、可验证」的抽取规则，按项目「不猜/不伪造」红线置 `None`；版本规则因此回落到
   `mtime/size`。建议 Phase 1 先立「日期抽取口径 + 测试」再补，不要在门禁里悄悄补逻辑。
3. **`blocks=[]`（无 `〖…〗` 标记的书）**：按简报「`〖…工程部分〗` 开一块」字面实现，单专业书
   `profession_block` 会是空串；`t04_a/t04_total` 仍由整张汇总表算出。若下游要「每本至少一个块」，
   可在 `_parse_summary` 末尾补一个 `name=""` 的隐式块（**本轮未做，避免超范围**）。
4. **`t01_rows/t09_rows` 是 Phase 0 简化口径**：= 本族主明细表解析行数（取费表族记 t01、清单族
   记 t09，另一族 0）。清单族主明细取 `表-08`（清单项，12 位编码）；`表-09` 定额明细反算按 R5
   **留 Phase 1**，故清单族 `rows.code` 是清单编码而非定额号，M1 覆盖会如实偏低——这是基线事实，
   不是 bug。
5. **`t04_total` = 最后一个 total 标签行**：单块/清单族书正确；多专业块书取书末「…总计」
   （实测 2757807.32 对）。若某书无「总计」而有多个「造价合计」，`t04_total` 会取最后一个块合计，
   块级明细仍在 `blocks` 里，由 Phase 1 多块对账细化。
6. **表头识别依赖短标签（≤8 字）**：异常布局的表（超长列名）可能退回默认列位；`errors` 不会因此
   非空（只是列位不优），`priced/t04_*` 仍可信。发现新布局再补口径，不预造通用解析器。
7. `warnings` 只记「未取到」事实，`select` 只看 `errors`；两者都不含时间戳/绝对临时路径，
   不影响 Task 7 两跑一致性。

## 11. 给下游（Task 4/6/7）的接口提示

- `scan_dir` 输出已含 Task 4 需要的 `name/family/priced/t04_total/errors/mtime/size/compile_date`；
  `compile_date` 恒 `None`，`version_key` 的 `compile_date or ""` 会自然回落。
- `rows` 的 `qty/price/amount` 是 **`Decimal` 或 `None`**（不是 str）；Task 6 的 `l1_baseline`
  若用 `Decimal(str(v))` 同时兼容 str/Decimal 即可（其自带测试用字符串，需宽容）。
- `t04_total` 是 `Decimal|None`；Task 5 `write_tsv` 用 `str()` 落盘（简报已要求）。
- `reader` 字段可直接进诊断/报告；`errors` 非空即「读不出来的书」，与「`priced=0` 的空价书」是
  两种不同结论，别混。
- `blocks` 的 `a/total` 也是 `Decimal|None`，多专业块按块记账（Review Focus #3）从这里取。

---

## 12. Fix round 1（评审「Needs fixes」后的修复）

> 评审 5 条（Critical 2 / Important 3）**全部处置**；新增 5 个覆盖测试（原 4 条原样保留），
> 未改 `read_sheets.py`，未改 `scan_book`/`scan_dir` 公开签名，未写 sqlite、未装依赖、**未提交**。
> 改动文件：`tools/qa/recon/scan_corpus.py`、`tests/test_recon_scan_corpus.py`。
> 产物：`task-3-fix1-green-q.txt`、`task-3-fix1-green.txt`。
> 一次性核对脚本放临时目录 `C:\Users\admin\AppData\Local\Temp\opencode\t3_t09_probe.py` /
> `t3_fix_verify.py`（**未入库**）。

### 12.1 意见 → 处置

| 编号 | 评审意见 | 处置 | 位置 |
|---|---|---|---|
| **Critical 1** | 清单族误用 表-08 清单行；通用解析器把 表-09 的 `A1-130` 单位读成 `0.57` | 新增 `_is_t09_sheet` + **专用** `_parse_t09`（固定列位，不通用表头推断）；`_find_detail` 的清单族 `表-08` 分支删除；`_analyze` 清单族只从合格 表-09 取 `rows`/`t09_rows`/`priced` | `scan_corpus.py:135-153,230-276,366-381` |
| **Critical 2** | 多块书 `t04_a` 只暴露首块 A | `_parse_summary`：有块时 `t04_a = sum(blocks[*].a)`；缺任一块 a → `None` + warning；`blocks[*].a` **保持块级原值**供 Phase 1 L2 | `scan_corpus.py:320-327` |
| **Important 1** | 测试未覆盖绑定风险 | 新增 5 条覆盖测试（表-09 定额行 / 两块求和 / 无全局行 / 缺值 None+warning / 混合目录） | `tests/test_recon_scan_corpus.py` |
| **Important 2** | `t04_total` 静默回落到最后一块合计 | 块内「造价合计」只写 `blocks[*].total`，**绝不**写 `total_last`；全局标记=`总造价`/`投标报价合计`/`总计`/`工程造价合计`（块外「造价合计」也算）；无全局行且各块都有合计 → `sum(块合计)`，否则 `None` + warning | `scan_corpus.py:312-335` |
| **Important 3** | 不可读测试没走 `scan_dir` | 新增混合目录测试：好书 + 损坏 `.xls`，断言 `scan_dir` 返回 2 本、坏书 `errors`、好书仍 `priced=1` | `tests/test_recon_scan_corpus.py::test_scan_dir_isolates_unreadable_book` |

### 12.2 表-09 专用解析（锚书实测列位，非猜测）

先用只读脚本 `t3_t09_probe.py` 在 `建筑工程.xls` 上核实（**锚事实只用于验证，未写进逻辑**）：

```
表-09 主表 1598 行；col0 匹配 `^[A-Z]{0,2}\d{1,2}-\d{1,3}$` 的定额行 = 67 行
排除：表-09（不含风险）/ 表-09-1 技术措施 /（招投标专用）表-09 … 共 7 张副本
跳过：风险费用 / 人工单价 / 未计价材料费 / 材料费小计 / 清单项目综合单价 / 页脚
  （这些行 col0 均不匹配定额正则；无任何「匹配正则且含跳过词」的行）
r07 = ['A1-130','场地平整30cm内 推土机(75kw)','1000m2','0.001','',
       '60','','570.48','17.52','0.06','','','0.57','0.02']
```

`_parse_t09` 口径：
- `code=col0`（正则校验）、`unit=col2`、`qty=col3`；
- `p5/p6/p7/p8` = col5/6/7/8 单价，`h9/h11/h12` = col9/11/12 合价；
- L1 `amount` = `qty × (p5+p6+p7)`（三个单价齐全）**否则** `h9+h11+h12`；**绝不含** col8/col13 管理费和利润；
- `price` = `amount/qty`（qty>0）**否则** `p5+p6+p7+p8`；
- 只收「校验过的定额行」，`t09_rows = len(rows)`、`priced` 只数 `qty` 与 `amount` 都非 `None` 的行。

### 12.3 新增覆盖测试（5 条）→ 绑定意见

| 测试 | 锁定什么 |
|---|---|
| `test_qingdan_uses_t09_quota_rows` | Critical 1 + Important 1a：清单族 `rows` 是 `A1-130`/`A1-131` 定额号、`unit=1000m2`/`100m3`、`qty` 精确；L1 `amount` = 人工+材料+机械（`0.36`、`1.00`），不含管理费；`price=amount/qty`；`t01_rows=0`、`t09_rows=2`、`priced=2`；**断言 12 位清单码不得混入**；含「三个单价齐全」与「材料单价缺失回落合价」两条分支 |
| `test_two_block_summary_sums_book_a_and_uses_global_total` | Critical 2 + Important 1b：两块 `blocks[*].a` 保持原值，整本 `t04_a=1018518.95`（和，不是首块）；全局「工程总计」`1220000.00` 胜出，不是最后块合计 `20000.00` |
| `test_multi_block_without_global_total_sums_block_totals` | Important 2 + Important 1c：无全局行时 `t04_total=1220000.00`（各块合计之和），不是「最后块合计 20000」 |
| `test_multi_block_missing_values_are_none_with_warning` | Critical 2 / Important 2 的「否则 `None` + warning」分支：缺任一块 a、块合计不全 → `t04_a/t04_total` 均 `None` 且 warnings 含「直接工程费」「总造价」 |
| `test_scan_dir_isolates_unreadable_book` | Important 3：混合目录返回 2 本，坏书 `errors` 非空/`rows=[]`/`family=其他`/`priced=0`，好书 `errors=[]`/`family=取费表族`/`priced=1` |

原 4 条（`test_classify_two_families` / `test_scan_blocks_and_amounts` /
`test_empty_price_book_is_not_priced` / `test_unreadable_book_records_error_and_does_not_raise`）
**逐字保留**，全部仍绿。测试文件仅新增 `import os` 与 5 个函数。

### 12.4 RED 叙事（旧行为，来自 §6.3/§8 已记录的实测）

本轮不重造旧模块；旧行为是本报告前一轮**实测并留档**的事实，新增断言正是把它们钉死：

| 项 | 旧行为（上轮实测） | 新行为（本轮实测） | 由哪条测试锁定 |
|---|---|---|---|
| 清单族明细 | `表-08`：48 行、`rows[0].code='010101001001'`、`qty=146.36` | `表-09`：67 行、`rows[0].code='A1-130'`、`qty=0.001`、`amount=0.63` | `test_qingdan_uses_t09_quota_rows` |
| 多块 `t04_a` | 首块 `893231.85` | 两块和 `896919.51` | `test_two_block_summary_sums_book_a_and_uses_global_total` |
| 无全局行 `t04_total` | 取最后一个「造价合计」= `20000.00` | 各块合计之和 `1220000.00` | `test_multi_block_without_global_total_sums_block_totals` |
| 块合计污染整本 | 块「造价合计」会写 `total_last` | 只写 `blocks[*].total` | 同上 + `test_two_block_...` |

### 12.5 GREEN（覆盖测试命令 + 输出）

评审指定命令（PowerShell 等价）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix
```

输出（`task-3-fix1-green-q.txt`）：

```
.........                                                                [100%]
EXIT=0
```

> 同 Task 1/2：`addopts = "-q"` 使 `-q` 变 `-qq`，不打计数行，故补跑 `-v` 让计数可见。

`-v` 证据（`task-3-fix1-green.txt`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix
```

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 9 items

tests\test_recon_scan_corpus.py .........                                [100%]

============================== 9 passed in 2.47s ==============================
EXIT=0
```

（4 条原测试 + 5 条新增 = 9；退出码 0。）

### 12.6 真书外部锚（修复后复测，`t3_fix_verify.py`）

```
清单族锚书 建筑工程.xls：family=清单族 | reader=gbq_xls
  t01/t09_rows = 0 / 67 | rows=67 | priced=67
  rows[0] = {'code':'A1-130','unit':'1000m2','qty':'0.001','price':'6.3E+2','amount':'0.63'}
  t04_a=258753.27 | t04_total=355564.14 | blocks=[] | errors=[] | warnings=[]
  ASSERT t09_rows==67 : True
  ASSERT rows 全是定额号（无 12 位清单码）: True
  ASSERT rows[0] = A1-130 / 1000m2 / qty 0.001 : True
  ASSERT rows[0].amount == 0.63（人工+材料+机械合价，不含管理费）: True
  ASSERT t04_total 仍为 355564.14 : True

取费表族真书 兴丰和园5#基础以上建筑.xls：family=取费表族 | reader=gbq_xls
  blocks=[('土建工程部分',893231.85,2748694.73), ('装饰工程部分',3687.66,9112.59)]
  t04_a=896919.51 | t04_total=2757807.32 | t01/t09_rows=58/0 | errors=[]
  ASSERT t04_a==896919.51（两块之和，旧值 893231.85）: True
  ASSERT blocks[*].a 仍是块级原值 : True
  ASSERT t04_total==2757807.32（全局「总计」，非最后块合计 9112.59）: True
  ASSERT 块合计未被当作整本合计 : True

表-09 排除规则：主表 True；「（不含风险）」False；「表-09-1」False；「（招投标专用）」False；表-04 False

scan_dir 混合目录：books=2；bad.xls family=其他 errors=True priced=0；
  good.xlsx family=取费表族 errors=False priced=1；两跑一致 True
```

> `price` 出现 `6.3E+2` 是 `Decimal` 除法的科学计数表示（值 = 630，与 `Decimal('630')` 相等）。
> 它不进 `corpus.tsv` 的列（COLUMNS 无 `price`），`Decimal` 比较/求和/序列化都正确且两跑一致。

### 12.7 回归与自查

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py tests/test_recon_read_sheets.py \
    tests/test_recon_scan_corpus.py tests/test_gbq_xls.py -v \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix-reg
→ collected 35 items；35 passed in 7.79s；EXIT=0
```

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --collect-only -q \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix-collect \
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0（无收集错误；两个 --ignore 仍是 Task 1/2 记的本机既有环境缺陷）
```

| 自查项 | 结果 |
|---|---|
| 公开签名 | `classify`/`scan_book`/`scan_dir` 未变；`read_sheets.py` 一行未改 |
| 只读边界 | 未写 sqlite、未装依赖、未解密容器、未 commit |
| 硬编码锚数字 | `grep` 在 `scan_corpus.py` → **无匹配**（§6 的锚值只在测试与报告里） |
| 代码风格 | 3 个文件：行长 ≤110、无尾随空白、无 UTF-8 BOM（`scan_corpus.py` 452 行 / 测试 196 行 / 夹具 31 行） |
| 异常边界 | `read_sheets_with_reader` 仍 `try/except Exception`，坏 `.xls` 只记 `errors`（混合目录实测不崩） |
| 可复现 | `scan_dir` 路径排序 + 两跑归一化结果相等 ✓ |

### 12.8 本轮遗留 / 口径裁决

> **注意：本 §12.8 第 1 条已被 §13「Fix round 2」取代**（全局「工程造价合计」跟在末块之后的
> 边缘布局已按评审规则修好并加回归测试）。下文留作沿革记录。

1. **「工程造价合计」的归类**：评审把它列为全局标记，但真书块合计标签是
   「土建工程造价合计」「装饰工程造价合计」（**包含**「工程造价合计」子串）。
   裁决：`〖…部分〗` 块**内**出现「造价合计」一律判为块合计（只进 `blocks[*].total`）；
   全局标记只在**块外**（含 `总计`/`总造价`/`投标报价合计` 等强标记，块内也生效）才写整本。
   这样真书 r60「土建装饰安装总计」=2757807.32 仍是整本合计，块合计不污染。
   若某书把全局「工程造价合计」写在最后一个块之后（无新 `〖…〗`），会被并入该块合计——
   属未覆盖的边缘布局，Phase 1 多块对账再细化（已写进 §10 沿革）。
2. **L1 `amount` 两分支**：三个单价齐全走 `qty × (p5+p6+p7)`，否则走 `col9+col11+col12`；
   两者都不含管理费和利润（spec §5.2）。测试用空合价列锁定分支 1、缺材料单价锁定分支 2。
3. **`price` 的科学计数表示**：见 §12.6，值正确、不影响下游列与两跑一致性；如需统一
   定点表示，可在消费侧 `quantize`，本轮不改（避免超范围）。
4. **清单族 `rows.code` 现为定额号**（`A1-130` 等），M1 覆盖不再因 12 位清单码而系统性偏低；
   §10 第 4 条「表-08 清单编码」的说法**已作废**。
5. `compile_date=None`、4 个额外元数据字段、`blocks=[]`（无块标记书）等上轮遗留不变，见 §10 第 1/2 条。

---

## 13. Fix round 2（评审「Important 2 仍开放」后的修复）

> 唯一剩余意见：`t04_total` 仍把跟在末块之后的全局「工程造价合计」误判为块合计。
> 按评审**给定规则逐条**实现，新增 1 条精确回归测试；原 9 条逐字保留，全部仍绿。
> 未改 `read_sheets.py`、未改 `scan_book`/`scan_dir` 公开签名、未写 sqlite、未装依赖、**未提交**。
> 改动文件：`tools/qa/recon/scan_corpus.py`、`tests/test_recon_scan_corpus.py`。
> 产物：`task-3-fix2-green-q.txt`、`task-3-fix2-green.txt`。
> 一次性核对脚本：`C:\Users\admin\AppData\Local\Temp\opencode\t3_fix2_red.py`（**未入库**）。

### 13.1 问题复现（原码逐字复刻，RED 证据）

评审锚：块合计 `120` / `20`，末块之后全局 `工程造价合计 140`，期望 `t04_total=140`。
Fix round 1 的循环「块内 `造价合计` 优先且 `cur` 不关闭」把 140 覆盖成末块合计，再走
「各块合计求和」得 260 且无 warning。`t3_fix2_red.py` 复刻该循环实测：

```
OLD blocks   : [{'name': '土建工程部分', 'a': Decimal('100'), 'total': Decimal('120')},
                {'name': '装饰工程部分', 'a': Decimal('15'), 'total': Decimal('140')}]
OLD t04_a    : 115
OLD t04_total: 260 (expected regression value 260)
OLD warnings : []
ASSERT old == 260 : True
ASSERT old blocks 末块 total 被覆盖成 140 : True
```

即评审所述 `260 / 无 warning` 完全复现；新增测试因此确实绑定该分支。

### 13.2 实现（按评审 4 条规则，逐条落地）

`_parse_summary` 合计循环改为三选一（位置 `scan_corpus.py:280-352`）：

| 规则 | 实现 |
|---|---|
| ① 开着的块 + 标签含「造价合计」+ **不以「工程」开头** → 块合计并**关闭块** | `is_block_total = cur is not None and any(k in label for _BLOCK_TOTAL_LABELS) and not s.startswith("工程")`；命中后 `cur["total"] = num; cur = None` |
| ② 全局标记 → 整本合计 | `is_global = any(k in label for _GLOBAL_TOTAL_LABELS) or s.startswith(_GLOBAL_PREFIX)`；`elif is_global: total_last = num`（**不以 `cur is None` 为门**，故「块刚关闭」也生效） |
| ③ 其余「造价合计」行 → 忽略 | `if/elif` 无 `else`：既非块关闭也非全局的行不写任何值 |
| ④ 无全局行且各块都有合计 → 求和；否则 `None` + warning | 沿用 Fix round 1 尾部逻辑，未改 |

常量随之调整（去掉 Fix round 1 的「块外 `造价合计` 也算全局」回退）：

```
_BLOCK_TOTAL_LABELS = ("造价合计",)
_GLOBAL_TOTAL_LABELS = ("总造价", "投标报价合计", "总计")   # 去掉子串 "工程造价合计"
_GLOBAL_PREFIX = "工程造价合计"                              # 改按「标签前缀」判
```

> 「工程造价合计」不再放进子串全局表，是因为块合计标签「土建工程造价合计」**包含**该子串；
> 若保留，`cur` 关闭后这类块合计行会被误判成全局（违反规则 ③）。
> 关键：`s = label.strip()`；`_row_label` 会把空首格拼成前导空格，故必须先 strip 再判前缀。

`t04_a` 行为**未改**（多块 = 各块 `a` 之和，缺任一 → `None` + warning；`blocks[*].a` 保持块级原值）。

### 13.3 精确回归测试

`tests/test_recon_scan_corpus.py::test_global_gongcheng_zaojia_heji_after_final_block_is_book_total`：

```python
p = make_xlsx(tmp_path, "global_heji.xlsx", {
    "(3)工程预（结）算表": [表头一行],
    "表-04 单位工程投标报价汇总表": [
        ["序号", "项目名称", "金额(元)"],
        ["", "〖土建工程部分〗", ""],
        ["一", "直接工程费", "100"],
        ["", "土建工程造价合计", "120"],
        ["", "〖装饰工程部分〗", ""],
        ["一", "直接工程费", "15"],
        ["", "装饰工程造价合计", "20"],
        ["", "工程造价合计", "140"],
    ],
})
b = scan_book(p)
assert b["t04_total"] == Decimal("140")
assert b["t04_a"] == Decimal("115")
assert b["blocks"] == [
    {"name": "土建工程部分", "a": Decimal("100"), "total": Decimal("120")},
    {"name": "装饰工程部分", "a": Decimal("15"), "total": Decimal("20")},
]
assert b["errors"] == []
```

与评审要求的夹具/断言逐项一致（块名、金额、Decimal、blocks 列表）。旧码上该测试
`t04_total=260` 且末块 `total=140`，必失败 → 绑定成立。

### 13.4 GREEN（评审指定命令 + 输出）

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix2
```

输出（`task-3-fix2-green-q.txt`）：

```
..........                                                               [100%]
EXIT=0
```

> 同 Task 1/2/3 惯例：`addopts = "-q"` 使 `-q` 变 `-qq`，不打计数行；补跑 `-v` 让计数可见。

`-v` 证据（`task-3-fix2-green.txt`）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_scan_corpus.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix2
```

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 10 items

tests\test_recon_scan_corpus.py ..........                               [100%]

============================= 10 passed in 2.50s ==============================
EXIT=0
```

（原 4 + Fix round 1 的 5 + 本轮 1 = 10 条；退出码 0。）

### 13.5 回归与自查

真书外部锚复测（`t3_fix_verify.py`，块合计 + 全局「总计」布局，规则 ① 关闭块后 ② 仍生效）：

```
取费表族 兴丰和园5#基础以上建筑.xls：
  blocks=[('土建工程部分',893231.85,2748694.73), ('装饰工程部分',3687.66,9112.59)]
  t04_a=896919.51 | t04_total=2757807.32 | errors=[] | warnings=[]
  ASSERT t04_a==896919.51 : True
  ASSERT blocks[*].a 仍是块级原值 : True
  ASSERT t04_total==2757807.32（全局「总计」，非最后块合计）: True
清单族锚书 建筑工程.xls：t04_total=355564.14（投标报价合计）、t09_rows=67、rows[0]=A1-130 ✓
scan_dir 混合目录：2 本、坏书 errors、好书 priced=1、两跑一致 ✓
```

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py tests/test_recon_read_sheets.py \
    tests/test_recon_scan_corpus.py tests/test_gbq_xls.py -v \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix2-reg
→ collected 36 items；36 passed in 2.62s；EXIT=0

$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --collect-only -q \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3-fix2-collect \
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0（两个 --ignore 仍是本机既有环境缺陷）
```

| 自查项 | 结果 |
|---|---|
| 公开签名 / 只读边界 | `classify`/`scan_book`/`scan_dir` 未变；`read_sheets.py` 未改；无 sqlite 写、无依赖安装、未 commit |
| 硬编码锚数字 | `scan_corpus.py` grep 锚值/评审夹具数字 → **0 匹配**（数字只在测试与报告） |
| 代码风格 | 3 文件：行长 ≤110、无尾随空白、无 UTF-8 BOM（`scan_corpus.py` 467 行 / 测试 231 行 / 夹具 31 行） |
| Fix round 1 的 9 条测试 | 全部仍通过（尤其 `test_two_block_summary_sums_book_a_and_uses_global_total` 的「工程总计」、`test_multi_block_without_global_total_sums_block_totals` 的块求和、`test_multi_block_missing_values_are_none_with_warning` 的 None+warning） |
| 原 4 条简报测试 | 逐字保留、全绿 |

### 13.6 本轮遗留

1. §12.8 第 1 条（「全局工程造价合计写在末块之后」的边缘布局）**已修复**，不再是遗留。
2. 规则 ① 的「不以「工程」开头」按评审字面实现：真书块合计标签（`土建工程造价合计`/
   `装饰工程造价合计`）不以「工程」开头 → 块合计；单个全局「工程造价合计」前缀 → 整本。
   若将来出现「以工程开头的块合计」这类新布局，需另立口径（不在本轮范围）。
3. `compile_date=None`、4 个额外元数据字段、`blocks=[]`（无块标记书）、`price` 偶发科学计数
   表示等上轮遗留不变（§10 第 1/2 条、§12.8 第 3 条）。
