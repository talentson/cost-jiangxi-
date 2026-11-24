# Task 4 报告：版本选择与 20 本筛选

> 执行者：subagent（Task 4）｜日期：2026-11-22｜仓库：`D:\dsh\计价软件`
> 计划：`docs/superpowers/plans/2026-11-22-engine-precision-phase0.md` Task 4
> 简报：`.superpowers/sdd/2026-11-22-engine-precision-phase0/task-4-brief.md`

## 1. 状态

**DONE**（含两轮 TDD）——简报 Step 1 的两条测试**逐字**先红后绿；简报正文写了、但 Step 1
片段没锁的规则另起 Round B 补 8 条覆盖测试，同样先红后绿。
最终 `tests/test_recon_select_corpus.py`：**10 passed**，退出码 0。
真实 NAS 池（251 本）外部锚通过：专业分布**复现 spec §4 实测**（安装 27 / 市政 13 / 装饰 89）、
取满 20 本、两跑逐字段一致、**0 本被排除的书缺 `exclude_reason`**。
**未提交**（用户 2026-11-22 选择「全部完成再提交」）。

偏差与口径裁决见 §8（5 条，均可追溯到 spec / 简报原文 / 既有代码）。

## 2. 改动文件（工作区，未提交）

| 文件 | 状态 | 说明 |
|---|---|---|
| `tools/qa/recon/select_corpus.py` | 新建 | `version_key` / `project_name` / `profession_of` / `file_sha256` / `evaluate` / `select`；只读 |
| `tests/test_recon_select_corpus.py` | 新建 | 10 条（2 条简报原文 + 8 条 Round B 覆盖） |
| `.superpowers/sdd/.../task-4-red.txt` | 新建 | Round A RED 原始输出（`ModuleNotFoundError`） |
| `.superpowers/sdd/.../task-4-red2.txt` | 新建 | Round B RED 原始输出（5 failed / 5 passed） |
| `.superpowers/sdd/.../task-4-green.txt` | 新建 | GREEN `-v` 原始输出（`10 passed`） |
| `.superpowers/sdd/.../task-4-reg.txt` | 新建 | 同目录回归输出（46 passed） |
| `.superpowers/sdd/.../task-4-pool-probe.txt` | 新建 | 真实 NAS 池外部锚原始输出 |

未改动：`tools/qa/recon/scan_corpus.py`、`read_sheets.py`、`tools/engine/pricing.py`、
`tools/cli.py`、`tools/web/*`、`tools/reports/*`；未写任何 sqlite；未安装任何依赖；
未解密任何 GBQ/GSP 容器；**未 commit**。
`git status` 里其他 M/?? 条目是**别的 Agent 的并行改动**，未抢改、未覆盖、未 `git add`。

## 3. 公开接口

| 符号 | 契约 |
|---|---|
| `version_key(mtime: float, size: int, compile_date: str \| None) -> tuple` | `(compile_date or "", mtime, size)`；**取最大**即最新版本（spec §4.2 ①②③） |
| `project_name(book: dict) -> str` | 工程名：去 `.xlsx/.xls/.xlsm/.xlsb` 与 `_xxxxxxxx` 副本后缀；`name` 优先，否则 `path` 的 basename |
| `profession_of(book: dict) -> str` | 专业组：`建筑` / `装饰` / `安装` / `市政` / `其他` |
| `file_sha256(path, chunk_size=1MB) -> str` | 流式 sha256；**读不到返回空串**（不伪造哈希） |
| `evaluate(books: list[dict]) -> list[dict]` | 给**每本**书打标（与输入同序的副本）：`usable` / `exclude_reason` / `project` / `profession` / `sha256` / `book_id` / `superseded` |
| `select(books: list[dict], limit: int = 20) -> list[dict]` | 挑书；每个选中项追加 `book_id, sha256, superseded, exclude_reason`（+ `usable/project/profession`）；**可用书不足 `limit` 返回实际数量，不抛错** |

## 4. 规则落法（简报 §4 逐条对照）

| 简报/规格规则 | 实现 |
|---|---|
| 排除 `priced == 0` | `priced` 假值（0/None）→ `exclude_reason` 含 `priced=0` |
| 排除 `errors` 非空 | → `exclude_reason` 含 `errors:<原文>`（多错误 `; ` 连接） |
| 排除 `t04_total is None` | → `exclude_reason` 含 `t04_total=None` |
| 排除优先级 | 先排除、再分组（被排除的书不进版本分组，也不进 `superseded`） |
| 按工程名分组 | `project_name`（去扩展名 + 去 `_xxxxxxxx` 副本后缀） |
| 取 `version_key` 最大 | 组内 `version_key` **降序**；版本键相同则 `path` **升序**（tie-break，两跑可复现） |
| 组内其余进 `superseded` | 胜者的 `superseded` = 落选副本的 **path 列表**（版本键降序） |
| 专业轮转取满 `limit` | 建筑 → 装饰 → 安装 → 市政 轮流各取一本，循环到 `limit`；四组取完仍不足时用「其他」补足 |
| 可用书不足 `limit` | 返回实际数量，**不抛错**（有测试覆盖） |
| 每本被排除的书有 `exclude_reason` | `evaluate()` 给**全部**书打标（`usable=False` 必带非空理由）；`select` 的选中项 `exclude_reason == ""` |
| `sha256` 用 hashlib 流式读 | `file_sha256`：1MB 分块 `hashlib.sha256()` |
| `book_id` = 工程名 + 短 sha（8 位） | `f"{project}_{sha256[:8]}"`；文件读不到时 sha 为空串，`book_id` 末位为空（**不造哈希**） |
| spec §4.2 ④ 版本并列 | 版本键完全相同 → **整组排除**并记 `version_ambiguous:组内版本并列`（用户 2026-11-22 确认的 Q6「…→整组排除」） |

排除理由取值域：`errors:…` / `priced=0` / `t04_total=None` / `version_ambiguous:…` /
`superseded:被 <path> 取代`（多项用 `; ` 连接，顺序固定）。

## 5. RED（先失败）

### Round A —— 简报 Step 1 原文两条测试

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_select_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4
```

```
FF                                                                       [100%]
================================== FAILURES ===================================
__________ test_version_key_prefers_latest_date_then_mtime_then_size __________
>       from tools.qa.recon.select_corpus import version_key
E       ModuleNotFoundError: No module named 'tools.qa.recon.select_corpus'
_________ test_select_excludes_unpriced_and_keeps_superseded ______________
>       from tools.qa.recon.select_corpus import select
E       ModuleNotFoundError: No module named 'tools.qa.recon.select_corpus'
=========================== short test summary info ===========================
FAILED tests/test_recon_select_corpus.py::test_version_key_prefers_latest_date_then_mtime_then_size
FAILED tests/test_recon_select_corpus.py::test_select_excludes_unpriced_and_keeps_superseded
EXIT=1
```

与简报预期 `ModuleNotFoundError: tools.qa.recon.select_corpus` 一致。

### Round B —— 补 8 条覆盖（专业轮转 / 副本后缀 / exclude_reason / sha256 / 版本并列 / 确定性）

Round A 绿后新写 8 条（覆盖简报正文与 spec §4.2 ④ 里 Step 1 片段没锁的规则），
在**只实现到 Round A 口径**的模块上跑红（模块已临时回退到 Round A 版本后复跑，
RED 输出用**最终测试文件**采集，保证证据与终态测试一致）：

```
collected 10 items
tests\test_recon_select_corpus.py ..F.F.FFF.                             [100%]
FAILED test_project_name_strips_extension_and_copy_suffix   - ImportError: cannot import name 'project_name'
FAILED test_select_round_robins_by_profession_and_fills_other_last
        - AssertionError: assert ['安装A','市政A'...] == ['建筑A','装饰A'...]
FAILED test_every_excluded_book_has_exclude_reason        - ImportError: cannot import name 'evaluate'
FAILED test_sha256_and_book_id_are_reproducible            - KeyError: 'sha256'
FAILED test_version_tie_excludes_whole_group              - ImportError: cannot import name 'evaluate'
5 failed, 5 passed in 0.56s
EXIT=1
```

失败是**行为缺口**（缺符号 / 缺轮转 / 缺 sha256），不是导入噪声 → 绑定成立。

## 6. GREEN（跑绿）

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_select_corpus.py -v --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4
```

```
============================= test session starts =============================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\dsh\计价软件
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 10 items

tests\test_recon_select_corpus.py ..........                             [100%]

============================= 10 passed in 0.37s =============================
EXIT=0
```

> 本仓库 `pyproject.toml` 里 `addopts = "-q"`，命令再加 `-q` 变 `-qq`，pytest 不打计数行
> （与 Task 1/2/3 同一现象），故 GREEN 用 `-v` 采集计数证据。

## 7. 外部锚（真实 NAS 池 251 本）

一次性脚本 `C:\Users\admin\AppData\Local\Temp\opencode\t4_pool_probe.py`（**未入库**）：
只取 `_tmp/nas_xlsx` 的**文件名 + `os.stat`**（不解析表格，Task 3/7 的活）喂 `select`。

```
books: 251
专业分布(全池): {'建筑': 121, '装饰': 89, '安装': 27, '其他': 1, '市政': 13}
usable(工程组): 43 excluded: 208
排除理由分布: {'superseded': 208}
无排除理由的书（应为 0）: 0
selected: 20
两跑一致: True 逐字段一致: True
选中专业配比: {'建筑': 6, '装饰': 6, '安装': 6, '市政': 2}
selected 里 sha256 非空: True
selected 里 exclude_reason 全为空: True
book_id 唯一: True
```

锚点核对：

| 锚 | 结果 |
|---|---|
| spec §4 实测专业分布（安装 27 / 市政 13 / 装饰 89） | **逐个复现** ✓（建筑 121 = 建筑工程 114 + 土建工程 7；其他 1 = `test_one.xlsx`） |
| 取满 20 本、轮转配比 | 建筑 6 / 装饰 6 / 安装 6 / 市政 2（市政只有 2 个工程组：市政工程、市政工程 (2)）✓ |
| 每本被排除的书都有 `exclude_reason` | 208 本排除书，缺理由 **0** ✓ |
| 两跑一致 | 正序/倒序入参 **逐字段**相等 ✓ |
| `sha256` / `book_id` | 选中 20 本 sha256 全非空、book_id 全唯一 ✓ |
| `version_ambiguous` 触发数 | **0**（真实池里没有版本键完全并列的副本）✓ |

## 8. 实现要点 / 口径裁决（偏差）

| # | 偏差 | 依据 | 实际做法 |
|---|---|---|---|
| 1 | **测试数 2 → 10** | 简报 Step 4 写「Expected: 2 passed」，但简报正文 + 上级任务书还要求「专业轮转」「可用书不足返回实际数量」「每本被排除的书必须有 exclude_reason」——Step 1 片段没锁这些 | Round A 保留简报 2 条**逐字**；Round B 另补 8 条（先红后绿）。终态 `10 passed` |
| 2 | **新增 `evaluate()`** | 简报要求「每本被排除的书必须有 exclude_reason」，但 `select` 只返回选中书 → 排除书的理由无处可取 | `evaluate(books)` 返回**全部**书的打标副本；`select` 内部即用它。被排除书的理由在 `evaluate` 里可查（Task 5/7 可用） |
| 3 | **「其他」补足 vs 轮转** | 简报 Step 3「没有专业关键字的归「其他」，最后补足」 | 四组轮转先取；**四组取完仍不足 `limit`** 才用「其他」补。真实池里「其他」只有 1 本 `test_one.xlsx`，未进 20 本（专业分布不虚增） |
| 4 | **版本并列整组排除** | 简报要点没写，但 spec §4.2 ④ 与项目记忆 Q6（用户 2026-11-22 确认）写明「… → 整组排除」 | 版本键完全相同 → 整组 `usable=False`，理由 `version_ambiguous:组内版本并列`。真实池触发 0 次 |
| 5 | **「土建工程」归建筑组** | 仓库既有分类器 `tools/engine/scale_nas_pairs.py::NAME_HINT = ("建筑工程","装饰工程","安装工程","市政工程","土建工程")`（spec §4 的分布数据正是它统计出来的） | 复合关键字优先（与 NAME_HINT 同源、同顺序），单字关键字兜底；土建→建筑组。该口径**逐个复现** spec §4 实测分布（§7） |

另：**`sha256` 为空串**（文件不存在/读不到）时 `book_id` 末位为空——**不伪造哈希**；
真实语料池文件都在，不影响。

## 9. 自查

| 检查项 | 结果 |
|---|---|
| 确定性排序 | 组内版本键降序 + path 升序 tie-break；组间按 `sorted(groups)`；轮转按固定 `_PROFESSION_ORDER`；两跑/倒序入参逐字段相等 ✓（§7 + 单测） |
| 无不确定的集合迭代 | 模块内**无 `set`**；唯一的推导式 `{p: [] for p in _PROFESSION_ORDER}` 走固定元组 ✓ |
| 无硬编码书名 | 代码里只有专业关键字与文件扩展名；**没有任何真实书名/书号/金额** ✓（`grep 建筑\|装饰\|安装\|市政\|土建 select_corpus.py` → 16 处命中全部是 §4/§8 的关键字常量与文档行；无书名） |
| 排除必带理由 | `evaluate` 里 `usable=False` 必带非空 `exclude_reason`（单测 + 真实池 208 本实测） |
| 不改入参 | `evaluate` 用 `dict(book)` 拷贝；单测断言入参 dict 未被改 ✓ |
| 只读边界 | 只 `os.stat` + 读文件字节算 sha256；无 sqlite 写、无依赖安装、未解密容器、未 commit ✓ |
| 代码风格 | 无 BOM、无 CRLF、无 tab、无尾随空白；模块无 >110 列行（测试文件 3 行为**简报逐字夹具**的 152–157 字符长行，ruff 配置 `ignore = ["E501"]`） |
| ruff | 本机未装 ruff（`No module named ruff`），**未安装**（约束禁止装）；改为人工静态检查 |

## 10. 回归与收集

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/test_recon_env_check.py tests/test_recon_read_sheets.py \
    tests/test_recon_scan_corpus.py tests/test_recon_select_corpus.py tests/test_gbq_xls.py -v \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4-reg
→ collected 46 items；46 passed in 5.15s
```

```
$env:PYTHONIOENCODING='utf-8'
python -m pytest tests/ --collect-only -q \
    --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4-collect \
    --ignore=tests/test_app_api.py --ignore=tests/test_ocr_quota_parser.py
→ EXIT=0（无收集错误）
```

> 不带两个 `--ignore` 的 `--collect-only` 会在 `test_app_api.py`（缺 `python-multipart`）与
> `test_ocr_quota_parser.py`（`onnxruntime_pybind11_state` DLL 错配）处报 2 个收集错误——
> 这是 Task 1/2/3 报告已记的**本机既有环境缺陷**，与本任务无关，本任务未安装/升级任何依赖。
>
> **未跑全量执行套件**：本任务只**新增** 2 个文件、未改任何既有文件（新增模块不被既有代码
> import），回归风险≈0；已用「同目录 46 passed + 全量收集 EXIT=0 + 真实池外部锚」作证据。

## 11. 风险与遗留

1. **`rows` 字段是 list，不是行数**：`scan_book` 的 `rows` 是明细行列表，而 spec §4 的清单列
   `rows` 应当是**行数**。`select` **原样保留** `rows`（不丢数据、也不改语义），Task 5 落盘时
   需自行写 `len(book["rows"])`，否则 `corpus.tsv` 的该列会变成整个列表的 repr。**请 Task 5 留意**。
2. **`compile_date` 恒 `None`**（Task 3 未取得可信来源），版本规则实际回落到 `mtime → size`；
   版本并列（`version_ambiguous`）在真实池触发 0 次，但**若将来 `compile_date` 到位且多本同月同
   mtime 同 size**，会出现整组排除——这是 spec §4.2 ④ 的既定行为，不是缺陷。
3. **「其他」组不参与专业配比**：真实池「其他」只有 `test_one.xlsx`（测试残留），不入选；
   spec §4 说「园林缺失如实写」，园林本就不在池里（`NAME_HINT` 不含园林），Phase 0 报告会照实披露。
4. **副本后缀只认 8 位十六进制**（`_xxxxxxxx`，实测 NAS 池 251 本全部符合）。别的后缀形态
   （如 `_副本1`）不会被剥掉 → 同工程会拆成多组、产生多本入选；真实池无此形态。
5. **`book_id` 在文件不可读时末位为空**（sha 为空）。真实语料池文件都在，不影响；纯合成夹具里
   会看到 `A_` 这种 `book_id`。
6. **专业关键字优先级是「复合词优先」**：`建筑安装工程` → 安装（不是建筑），这正是 spec §4
   实测「安装 27」的口径；单字兜底顺序为 建筑→装饰→安装→市政→土建。

## 12. 给下游（Task 5/7）的接口提示

- `select(books, limit=20)` → 选中书列表；每个 dict = **原 `scan_book` 字段的拷贝** +
  `book_id / sha256 / superseded / exclude_reason / usable / project / profession`。
  Task 5 直接按 spec §4 的 COLUMNS 取值即可，缺列由 Task 5 补空串。
- `superseded` 是 **path 字符串列表**（不是 dict）；落盘若要全量候选清单，用 `evaluate(books)`
  拿**全部**书的 `usable/exclude_reason`（spec §4.2「所有候选与选择理由写入清单」）。
- `exclude_reason` 取值域见 §4，**永不为空串**（除选中书）。
- `sha256` 对真实文件恒为 64 位十六进制；`book_id` = `工程名_短 sha`。
- `profession` 取值：`建筑` / `装饰` / `安装` / `市政` / `其他`（可直接落 `profession_block` 列）。
- **不抛错**：可用书不足 `limit` 时返回实际数量；`select([])` 返回 `[]`；`limit<=0` 返回 `[]`。
- Task 7 的两跑一致门禁：`select` 无时间戳、无绝对路径依赖（`sha256`/`mtime`/`size` 均来自
  被扫描文件本身），同一目录两跑逐字节相同（已实测）。
