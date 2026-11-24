# Task 2 报告：统一表格读取适配器（xlrd / openpyxl）

> 执行者：subagent（Task 2）｜日期：2026-11-22｜仓库：`D:\dsh\计价软件`
> 计划：`docs/superpowers/plans/2026-11-22-engine-precision-phase0.md` Task 2
> 简报：`.superpowers/sdd/2026-11-22-engine-precision-phase0/task-2-brief.md`

## 1. 状态

**DONE_WITH_CONCERNS** — 简报的两条断言全绿；concerns 是**两处必须记录的实测偏差**
（xlrd 对 GBQ 老 `.xls` 不抛异常而是读出 0 行；锚值 `355564.14` 在原表里是**字符串**单元格），
已按「回落 + 字符串金额可转」两条口径落实现，**未改产品解析器、未写 sqlite、未装依赖**。

## 2. 改动文件（工作区，未提交）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tools/qa/recon/read_sheets.py` | 新建 | 统一只读适配器（`.xls`→xlrd / `.xlsx/.xlsm`→openpyxl + GBQ 回落） |
| `tests/test_recon_read_sheets.py` | 新建 | 2 个断言测试（按简报原文） |
| `.superpowers/sdd/.../task-2-red.txt` | 新建 | RED 原始输出 |
| `.superpowers/sdd/.../task-2-green.txt` | 新建 | GREEN 原始输出 |
| `.superpowers/sdd/.../task-2-fullsuite.txt` | 新建 | 全量测试输出 |

未改动：`tools/engine/pricing.py`、`tools/cli.py`、`tools/web/*`、`tools/reports/*`、
`tools/import_/gbq_xls.py`（只读引用）；未写任何 sqlite；未安装任何依赖。

**未提交**（用户 2026-11-22 选择「全部完成再提交」）。`git status` 里其他 M/?? 条目是**别的
Agent 的并行改动**，未抢改、未覆盖。

## 3. 公开接口

| 符号 | 契约 |
|---|---|
| `read_sheets(path: str) -> list[dict]` | `[{ "name": str, "rows": list[list[object]] }]`，`rows` 逐行矩形 |
| `read_sheets_with_reader(path) -> tuple[list[dict], str]` | 同上 + 实际读取器 `xlrd`/`openpyxl`/`gbq_xls`（R7 要扫描结果记 `reader`） |
| `cell_text(v) -> str` | 空→`""`；文本去首尾空白；整数值不带 `.0`；日期→`YYYY-MM-DD` |
| `cell_num(v) -> Decimal \| None` | 字符串金额 `'355564.14'`/`'1,234.50'` 可转；`""`/`—`/`-`/`--`/`/`/`无`→`None`；解析不了→`None`（不猜数） |

只读保证：`xlrd` 只 `open` 读、`openpyxl` 用 `read_only=True`、`gbq_xls.read_workbook` 是 `"rb"`，
三条路都不写文件。

## 4. RED（先失败）

命令：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_read_sheets.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2
```

输出：

```
FF                                                                       [100%]
=================================== FAILURES ===================================
_________________________ test_string_amount_is_parsed __________________________

    def test_string_amount_is_parsed():
>       from tools.qa.recon.read_sheets import cell_num
E       ModuleNotFoundError: No module named 'tools.qa.recon.read_sheets'

tests\test_recon_read_sheets.py:24: ModuleNotFoundError
______________________ test_anchor_xls_reads_same_sheets_as_gbq_xls ______________________

    def test_anchor_xls_reads_same_sheets_as_gbq_xls():
>       from tools.qa.recon.read_sheets import cell_num, read_sheets
E       ModuleNotFoundError: No module named 'tools.qa.recon.read_sheets'

tests\test_recon_read_sheets.py:33: ModuleNotFoundError
=========================== short test summary info ===========================
FAILED tests/test_recon_read_sheets.py::test_string_amount_is_parsed - Module...
FAILED tests/test_recon_read_sheets.py::test_anchor_xls_reads_same_sheets_as_gbq_xls
```

（原文另存 `task-2-red.txt`；与简报预期 `ModuleNotFoundError: tools.qa.recon.read_sheets` 一致。）

## 5. GREEN（跑绿）

命令：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_read_sheets.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2
```

输出：

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 2 items

tests\test_recon_read_sheets.py ..                                       [100%]

============================== 2 passed in 4.14s =============================
```

退出码 0，与简报预期 `2 passed` 一致。

简报原命令（`-q`）的输出（同样退出码 0）：

```
..                                                                       [100%]
EXIT=0
```

> 说明：本仓库 `pyproject.toml` 里 `addopts = "-q"`，命令里再加 `-q` 就是 `-qq`，
> pytest **不打** `2 passed` 摘要行（只打 `..  [100%]`）。故 GREEN 证据用 `-v` 跑，
> 让计数行可见——与 Task 1 报告里的同一现象一致。

## 6. 实测发现与口径裁决（两条偏差，均已落实现）

### 6.1 xlrd 对 GBQ 老 `.xls` **不抛异常**，而是读出「0 行 0 列」

简报原文是「xlrd 抛异常则回落 `gbq_xls`」。实测锚书：

```
xlrd ok, nsheets= 24
'封-3 投标总价' 0 0
'表-01 总说明' 0 0
'表-04 单位工程投标报价汇总表' 0 0
...（24 张表全是 0 0）
```

xlrd 只在 stderr 打 `WARNING *** file size ... not 512 + multiple of sector size`，
**不抛异常**；表名能读对，但每张表 0 行——照简报字面实现（只在抛异常时回落），
`表-04` 的 `355564.14` 永远读不出来。

**裁决（R7 的落地）**：回落条件改为「xlrd 抛异常」**或**「xlrd 打开后读不出任何非空单元格」。
后者正是 `tools/import_/gbq_xls.py` docstring 里记的「GBQ4 导出件不合规，xlrd 会读成 0 行」。
回落后 `reader` 记 `gbq_xls`。

### 6.2 锚值 `355564.14` 在原表里是**字符串**单元格

`gbq_xls` 解析出的表-04 末行：

```
(32, 0) '投标报价合计=一+二+三+四+五'
(32, 3) '355564.14'      <- 字符串，不是 float
```

同表其余金额（258753.27、74185.38…）都是 float，唯独合计是字符串——这正是简报要求
`cell_num` 能转字符串金额的原因。`cell_num('355564.14') -> Decimal('355564.14')`，
`Decimal("355564.14") in nums` 成立。

### 6.3 与简报的其它偏差（都在报告里说明）

| 偏差 | 简报原文 | 实际做法 | 理由 |
|---|---|---|---|
| 回落条件 | 只在 xlrd 抛异常时回落 | 抛异常**或**读出 0 个非空单元格时回落 | 见 6.1，否则测试断言不可能绿 |
| 锚书路径 | `"samples/nas_工程样本/建筑工程.xls"`（相对 CWD） | 按仓库根解析（`WS` + 相对路径） | pytest 的 CWD 不保证是仓库根；相对路径找不到时会静默 `skip`，等于把断言变成空跑 |
| 第二个测试的 import | 片段里 `cell_num` 未 import | 测试内 `from ... import cell_num, read_sheets` | 片段是节选，原样照抄会 `NameError` |

## 7. 实现要点

- **分派**：按扩展名 `.xls` / `.xlsx` / `.xlsm`；其它扩展名 `ValueError`（明确报错，不猜）。
- **xlrd**：`open_workbook(path, on_demand=True)`，按 `ctype` 取值——
  `XL_CELL_EMPTY`→`""`、`XL_CELL_TEXT`→str、`XL_CELL_NUMBER`→float、`XL_CELL_BOOLEAN`→bool、
  `XL_CELL_ERROR`→错误文本；`XL_CELL_DATE` 用 `xldate_as_datetime` 转 `YYYY-MM-DD`
  （**不是**浮点序列号）；读完 `release_resources()`。
- **openpyxl**：`load_workbook(path, data_only=True, read_only=True)`（取公式缓存值），
  `iter_rows(values_only=True)`；`None`→`""`，`datetime/date`→`YYYY-MM-DD`；
  读完 `book.close()`。
- **GBQ 回落**：`gbq_xls.read_workbook` 返回 `{"sheets":[{"name","cells"}]}`，
  用其自带 `gbq_xls.to_rows` 把 `{(r,c): v}` 还原成矩形 `rows`（产品侧代码**只读引用**，
  一行未改）。
- **矩形性**：三条路都保证同一张表内所有行等宽（缺格补 `""`）。
  实测锚书 24 张表宽度一致；`.xlsx` 走 `_rect()` 补齐。
- **依赖懒加载**：`xlrd`/`openpyxl` 在函数内 import，缺库时只影响对应路径，
  且报的是真实 ImportError，不伪装成「读不出来」。

## 8. 自查（不新增功能，只验证口径）

| 检查项 | 结果 |
|---|---|
| 读锚书前后 sha256 与 mtime | **未变**（`哈希未变: True｜mtime 未变: True`）→ 只读，不改写工作簿 |
| 锚书实际读取器 | `gbq_xls`（xlrd 读出 0 行 → 回落），24 张表，表名与 `gbq_xls` 逐一对上 |
| 表-04 合计单元格 | 原值 `'355564.14'`（字符串）→ `cell_num` → `Decimal('355564.14')` |
| `.xlsx` 合成件（openpyxl 建） | `reader = openpyxl`；日期 `datetime.date(2024,5,1)` → `'2024-05-01'`；`None` → `''`；各行等宽 |
| `.xlsm` 扩展名分派 | `reader = openpyxl`，行内容正常 |
| 错误路径 | 文件不存在 → `FileNotFoundError: 表格文件不存在：…`；扩展名不认识 → `ValueError: 不认识的表格扩展名：.csv（只支持 .xls/.xlsx/.xlsm）` |
| **换 CWD 跑**（`cd C:\...\Temp\opencode` 再 pytest 仓库里的测试文件） | `2 passed`（**不是 skipped**）→ 证明锚书路径按仓库根解析是对的；照简报的相对路径跑这里会静默 skip，断言变空跑 |
| `cell_num` 边界 | `'355564.14'`→`Decimal('355564.14')`；`'1,234.50'`→`Decimal('1234.50')`；`' 355564.14 '`→同上；`''`/`—`/`-`/`--`/`/`/`无`/`'abc'`/`'NaN'`/`'Infinity'`/`None`/`True`→`None`；`'355564.14元'`→`None`（不猜数）；`258753.27`→`Decimal('258753.27')`；`0`→`Decimal('0')` |
| `cell_text` 边界 | `None`→`''`；`'  x '`→`'x'`；`1.0`→`'1'`；`1.5`→`'1.5'`；`True`→`'True'`；日期→`'2024-05-01'` |
| **xlrd 分支的 ctype 分派**（用 xlrd 真实常量 + 假 sheet 对象打 `_xlrd_cell`） | `EMPTY`→`''`；`TEXT`→str；`NUMBER`→float；`BOOLEAN`→`True`；`ERROR`→`'#DIV/0!'`；`DATE`(序列号 45000)→`'2023-03-15'`（`YYYY-MM-DD`，**不是**浮点）——6/6 全对 |

> 为什么 xlrd 分支用假对象验证：全仓库 `.xls`（`samples/`、`out/`、`standards/`…）**都是 GBQ 导出件**，
> xlrd 一律读成 0 行，没有一个能被 xlrd 正常读出行的 `.xls`；本机也没有 `xlwt`/LibreOffice 可造真 `.xls`
> （且**不许装依赖**）。故用 xlrd 真实常量验证分派逻辑，用锚书验证回落链路。

自查脚本放在临时目录（`C:\Users\admin\AppData\Local\Temp\opencode\task2_selfcheck.py`），
**未入库**（仓库不留一次性脚本）。

## 9. 全量测试

命令（与 Task 1 基线同一口径：两个文件因**本机既有环境缺陷**被排除）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2-full `
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py -p no:cacheprovider
```

输出：

```
........................................................................ [ 34%]
........................................................................ [ 46%]
........................................................................ [ 57%]
........................................................................ [ 69%]
........................................................................ [ 81%]
........................................................................ [ 92%]
..............................................                           [100%]
620 passed, 2 skipped in 620.21s (0:10:20)
```

退出码 0。Task 1 的基线是 **618 passed, 2 skipped**，本任务新增 2 个测试 → **620**，**无回归**。

两个被排除的文件是**本机既有环境缺陷**，与本任务无关（Task 1 报告已记同一事实）：

- `tests/test_app_api.py`：本机没装 `python-multipart`（`pip list` 里没有），fastapi 装饰器在**收集期**就抛
  `RuntimeError: Form data requires "python-multipart" to be installed`；
- `tests/test_ocr_quota_parser.py`：该测试自己把 `_pylibs2` 插进 `sys.path`（cp312 二进制），
  与本机 Python 3.13 错配 → `ImportError: DLL load failed while importing onnxruntime_pybind11_state`；
  本机 `onnxruntime 1.30.0` 本身 import 正常。

本任务**未安装、未升级、未修改任何依赖**（AGENTS.md §8.4）。

产品解析器未受影响（同目录回归，19 passed）：

```
python -m pytest tests/test_gbq_xls.py tests/test_recon_env_check.py tests/test_recon_read_sheets.py -v
→ 19 passed in 7.03s
```

## 10. 风险与遗留

1. **`read_sheets_with_reader` 是简报之外多出来的一个函数**（R7 要求扫描结果记 `reader`，
   而 Task 3 只被授权消费 `read_sheets` 与 `cell_num`）。若评审要求严格三符号，
   删掉它、把 `reader` 判定挪到 Task 3 也可——但那样 Task 3 要把回落逻辑再写一遍。
2. **回落判定用「非空单元格数为 0」**：读不出内容的 `.xls` 会走一次 `gbq_xls`；
   回落也失败时**抛错**（Fix round 1 Critical 1 已把「静默返回空表」改成「报错」），
   不再把「读不出来的书」混成「没有数据的书」。
3. **xlrd 的 OLE2 警告会打到 stderr**（锚书必现），pytest 默认捕获，不影响输出；如需静音由调用方处理。
4. **`cell_num(True)` 判为 None**（布尔不是数量），口径已写进 docstring。
5. 未装 `ruff`（本机无此包，**不安装**），新增两个文件已手工核对行宽 ≤110、无尾随空白、import 全使用。

## 11. 给下一个任务（Task 3）的接口提示

- `read_sheets(path)` 返回的 `rows` 里，金额可能是 **float、字符串或 `""`**，
  一律用 `cell_num()` 归一；`cell_num` 已经是 `Decimal`，可直接比大小与求和。
- 表名用 `s["name"].startswith("表-04")` 这类前缀匹配——锚书表名形如
  `表-04 单位工程投标报价汇总表`、`表-08 分部分项工程量清单与计价表`。
- 需要区分「哪条路读出来的」就用 `read_sheets_with_reader(path)`（返回 `reader` 字段）。

---

## 12. Fix round 1（评审「Needs fixes」后的修复）

> 评审意见 5 条（Critical 1 / Important 1 / Important 2 / Minor 1 / Minor 2）**全部处置**，
> 未改公开接口（`read_sheets` / `read_sheets_with_reader` / `cell_text` / `cell_num` 签名不变），
> 未加依赖，**未提交**。

### 12.1 意见 → 处置

| 编号 | 评审意见 | 处置 | 位置 |
|---|---|---|---|
| **Critical 1** | 零单元格分支里 `_read_xls_gbq` 的失败被吞掉 → 双读失败会变成「无异常的空数据」，Task 3 会把读不出来的书记成没有数据的书 | 两条路都失败时**抛错**（`ValueError`，`raise ... from` 保留原异常链）；消息里带 xlrd 侧上下文（「读出 0 个非空单元格」/「xlrd 读 .xls 失败」）与回落侧原因 | `tools/qa/recon/read_sheets.py:62-89` |
| **Important 1** | 新增的回落/辅助行为没有常驻测试 | 新增 4 个测试：锚书 `reader == "gbq_xls"`、xlrd 抛异常→回落、零单元格→回落、双失败抛错 | `tests/test_recon_read_sheets.py` |
| **Important 2** | openpyxl 归一与矩形性没有常驻测试 | 新增 `.xlsx` 合成测试（`tmp_path` + openpyxl）：分派 `reader == "openpyxl"`、日期→`YYYY-MM-DD`、`None`→`""`、各行等宽 | 同上 |
| **Minor 1** | 非有限 `Decimal` 绕过有限性判断 | `cell_num` 对 `Decimal` 加 `is_finite()`：`NaN` / `Infinity` / `-Infinity` → `None` | `read_sheets.py`（`cell_num`） |
| **Minor 2** | 锚书被解析两次 | 改成 `read_sheets(p)` 解析一次，下面复用 | `tests/test_recon_read_sheets.py` |

补充说明（Critical 1 的连带口径）：现在**读不出内容的 `.xls` 一律抛错**，不再返回「表名齐全、行全空」。
这是有意为之——「读不出来」与「没有数据」是两种结论，混起来会让 Phase 0 的语料统计失真。
`§10 风险 2` 已同步改写。

### 12.2 修复后的 `_read_xls` 关键分支

```python
    try:
        sheets, n_cells = _read_xls_xlrd(path)
    except Exception as xlrd_exc:
        try:
            return _read_xls_gbq(path), "gbq_xls"
        except Exception as gbq_exc:
            raise ValueError(
                "xlrd 读 .xls 失败（%s: %s），回落 gbq_xls 也失败（%s: %s）" ...
            ) from gbq_exc
    if n_cells:
        return sheets, "xlrd"
    try:
        return _read_xls_gbq(path), "gbq_xls"
    except Exception as gbq_exc:
        raise ValueError(
            "xlrd 读出 0 个非空单元格（文件可能不合规），回落 gbq_xls 失败（%s: %s）" ...
        ) from gbq_exc
```

异常链实测（两侧原因都没丢）：

```
type: ValueError
msg : xlrd 读 .xls 失败（RuntimeError: xlrd 打不开），回落 gbq_xls 也失败（ValueError: 不是 OLE2 文件）
cause: ValueError 不是 OLE2 文件
cause.context: RuntimeError xlrd 打不开
```

### 12.3 RED（先失败）

命令：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_read_sheets.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2-fix
```

输出（3 条真实缺口失败；`.xlsx` 那条首轮是**测试自身写错**——表头第 4 列本来就有「备注」，
已改成断言 `rows[0][3] == "备注"`，不是实现问题）：

```
        message = str(excinfo.value)
>       assert "xlrd 打不开" in message
E       AssertionError: assert 'xlrd 打不开' in '不是 OLE2 文件'

tests\test_recon_read_sheets.py:175: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_recon_read_sheets.py::test_cell_num_rejects_non_finite_decimal
FAILED tests/test_recon_read_sheets.py::test_zero_cell_xlrd_plus_failing_gbq_raises
FAILED tests/test_recon_read_sheets.py::test_xlrd_and_gbq_both_failing_raises
```

（原文另存 `task-2-fix1-red.txt`。）

### 12.4 GREEN（跑绿）

命令：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_read_sheets.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2-fix
```

输出：

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 9 items

tests\test_recon_read_sheets.py .........                                [100%]

============================== 9 passed in 2.48s =============================
```

退出码 0（简报原命令 `-q` 同样 0；`-q` 不打计数行是本仓库 `addopts = "-q"` 所致，见 §5）。

### 12.5 测试清单（9 条）

| 测试 | 锁什么 |
|---|---|
| `test_string_amount_is_parsed` | 简报原断言：字符串金额可转、`''`/`—`→`None` |
| `test_cell_num_rejects_non_finite_decimal` | **Minor 1**：`Decimal("NaN"/"Infinity"/"-Infinity")` → `None` |
| `test_anchor_xls_reads_same_sheets_as_gbq_xls` | 简报原断言；**Minor 2**：锚书只解析一次 |
| `test_anchor_falls_back_to_gbq_reader` | **Important 1**：锚书 `reader == "gbq_xls"`（真文件） |
| `test_xlrd_exception_triggers_gbq_fallback` | **Important 1**：monkeypatch `_read_xls_xlrd` 抛异常 → 回落 `gbq_xls` 且内容对 |
| `test_zero_cell_xlrd_triggers_gbq_fallback` | **Important 1**：monkeypatch xlrd 返回 0 单元格 → 回落 `gbq_xls` |
| `test_zero_cell_xlrd_plus_failing_gbq_raises` | **Critical 1**：零单元格 + 回落失败 → **抛错**，不再静默空表 |
| `test_xlrd_and_gbq_both_failing_raises` | **Critical 1**：两侧都失败 → 抛错，两边原因都在消息里 |
| `test_xlsx_dispatch_normalizes_and_rectifies` | **Important 2**：`.xlsx` 分派、日期→ISO、`None`→`""`、行宽一致 |

异常类测试按评审要求 **monkeypatch 模块级 `_read_xls_xlrd` / `_read_xls_gbq`**，
不造假二进制文件。

### 12.6 回归与自查

同目录回归（产品解析器未受影响）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_gbq_xls.py tests/test_recon_env_check.py tests/test_recon_read_sheets.py -v
→ 26 passed in 6.73s
```

锚书复测（改动后重跑）：

```
reader = gbq_xls | sheets = 24
哈希未变: True | mtime 未变: True
355564.14 in nums: True
cell_num(Decimal NaN): None
```

全量测试（与 §9 同一口径）：

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2-fix-full `
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py -p no:cacheprovider

........................................................................ [ 80%]
........................................................................ [ 91%]
.....................................................                    [100%]
627 passed, 2 skipped in 588.53s (0:09:48)
```

退出码 0。Task 2 首轮为 620，本轮新增 7 条测试 → **627**，**无回归**。
（两个 `--ignore` 仍是 §9 记的本机既有环境缺陷，与本任务无关。）

### 12.7 本轮遗留

1. 公开接口未变；`read_sheets_with_reader` 仍在（§10 风险 1 的取舍仍待终审拍板）。
2. 「读不出内容的 `.xls` 一律抛错」是本轮引入的**行为变化**：Task 3 的 `scan_book` 必须
   把这类异常收进 `errors`（简报已要求「异常收进 `errors` 不抛」），否则会在 `scan_dir` 里中断。
   **给 Task 3 的提示**：用 `try/except Exception` 包住 `read_sheets`，把异常文本记进 `errors`，
   不要让异常冒到 `scan_dir` 循环外。
3. 本轮仍未装 `ruff`；两个新增/修改文件已手工核对行宽 ≤110、无尾随空白。
