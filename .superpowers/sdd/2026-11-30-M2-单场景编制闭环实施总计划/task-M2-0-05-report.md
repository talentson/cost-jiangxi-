# M2-0.5 任务报告：M2 同类实现与成熟库调研

- 状态：`DONE_WITH_CONCERNS`
- 执行时间：2026-11-30 12:20–12:30 UTC
- 工作目录：`D:/dsh/计价软件`
- Brief：`.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-05-brief.md`
- Survey：`out/qa/m2_0_5_oss_survey.md`
- Survey SHA-256：`54c59576a2ce177428f57654aa7313a16667352787ef3480fedf1dae98e655cb`
- 写域：仅 survey 与本报告；未改产品代码、数据库、Git 配置，未安装依赖，未提交/推送，未派发子代理。

## 1. 执行摘要

本轮现读核验了 9 个同类项目/成熟库，覆盖精确数量、SQLite 迁移、Repository 事务、追加审计、不可变运行、BIM 版本快照、建造成本数据与 IFC 算量。结论是：M2-1 不需要新增运行时依赖，应使用 Python 标准库 `fractions.Fraction` 作为 `ExactQuantity` 内部的精确有理数实现，对外保留严格词法、规范整数对和项目错误码；q2 半入由薄封装显式实现。继续采用 `sqlite3` 事务/约束/触发器、UUIDv5 和显式哈希。

外部项目只借语义，不借机制。Pint、Alembic、SQLAlchemy、django-simple-history、OpenLineage、Speckle 的思路可转为 M2 的测试清单和接口约束；DDC CWICR、OpenConstructionERP、IfcOpenShell 仅作架构/流程参考。

状态为 `DONE_WITH_CONCERNS` 而非 `DONE` 的原因是：本仓库自身许可证未声明；IfcOpenShell 为 LGPL、OpenConstructionERP 为 AGPL、DDC CWICR 数据为 CC BY-NC 4.0；候选依赖均未安装，官方元数据兼容不等于本机运行通过。这些 Concerns 不阻碍“仅借语义 + 标准库实现”的 M2-1 路线，但阻碍任何第三方代码或数据落地。

## 2. 证据基线

### 2.1 计划与仓库

| 项目 | 本轮实测 | 证据 |
|---|---|---|
| 源计划 SHA-256 | `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100` | `sha256sum docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md` |
| Brief 计划哈希 | 同上 | brief 第 4 行 |
| 当前 HEAD | `981bebef2bf6b84d2d876839e02c439c880e92da` | `git log -1` |
| HEAD 时间/主题 | 2026-11-30 18:49:35 +08:00；`feat(ocr线): 队列按业务缺口加权（房建310/市政185/安装19），三线并行（安装/市政/房建）` | `git log -1` |
| Python | 3.12.15 | `.venv/Scripts/python.exe -B` |
| SQLite | 3.53.1 | 同一解释器 `sqlite3.sqlite_version` |
| 目标文件写前状态 | 两路径当时不存在；写后由本任务创建并记录 SHA-256 | 写前 `Test-Path` 语义检查 + 写后 `sha256sum`；空 `git status` 不作为存在性证据，因为路径被忽略 |

注意：总计划 §0 记录的 HEAD 是 `2e8d7d7`，当前 HEAD 已前进到 `981bebe`；计划 SHA-256 仍与 brief 一致。本报告只把当前 HEAD 作为本轮调研基线，不修改计划。

### 2.2 本仓库许可证状态

本轮执行：

```text
git ls-files '*LICENSE*' '*COPYING*'
```

仅返回 4 个第三方/参考目录文件：

```text
docs/reference/costing-master/LICENSE
tools/pylibs/capstone-6.0.0a4.dist-info/licenses/LICENSE.TXT
tools/pylibs/pefile-2024.8.26.dist-info/LICENSE
tools/qa/pylibs/xlrd-2.0.2.dist-info/LICENSE
```

根目录没有已跟踪的 `LICENSE*`/`COPYING*`；`pyproject.toml` 全文无 `license` 字段。`docs/reference/costing-master/LICENSE` 是 MIT，但只覆盖该参考子树，不能推断全仓库许可。

**许可 Gate 结论：** 本仓库许可证明确前，不复制、不 vendored、不 adopting 任何第三方代码、schema 或数据；只记录设计语义和官方来源。

## 3. 调研方法与权威性

1. 用 PyPI JSON 读取 `info.version`、`license_expression`/`license`/classifier、`requires_python`、`requires_dist`。
2. 用 GitHub REST API 读取 `full_name`、`archived`、`pushed_at`、`default_branch`、`license.spdx_id`、stars 和 latest release。
3. 对 GitHub `NOASSERTION` 或数据/代码分许可的项目，直接读取官方 LICENSE 文件。
4. 用项目官方文档核对机制与坑点；搜索只用于发现候选，不作为版本/许可证证据。
5. 本机只做 `importlib.metadata` 盘点，不 import、不安装、不解析 wheel。
6. 所有外部事实标注来源 ID；未读到的保留/不可变语义标 `待查`。

环境限制：`gh` 不在 PATH（`gh: command not found`，退出 127），因此 GitHub 元数据通过 `curl --compressed` 直接访问 REST API。Pint 早期尝试的 `advanced/non_int.html` 返回 404，随后改用 PyPI 官方描述与 Python 官方 `fractions` 文档，未把 404 页面当证据。

## 4. 候选元数据台账

| 项目 | 版本 | 许可证证据 | 活跃性证据 | Python/核心依赖（官方元数据） | 本机 | 采用决定 |
|---|---|---|---|---|---|---|
| Pint | 0.26.2 | PyPI `BSD-3-Clause`；GitHub `NOASSERTION`，LICENSE 原文为 BSD-3-Clause | active；`pushed_at=2026-11-15`；stars 2834 | `>=3.12`；flexcache、flexparser、platformdirs、typing-extensions | 未安装 | 借语义，不依赖 |
| Alembic | 1.20.1 | PyPI/GitHub MIT | active；`pushed_at=2026-11-22`；release 2026-10-22 | `>=3.10`；SQLAlchemy>=2.0、Mako、typing-extensions | 未安装 | 借语义，不依赖 |
| SQLAlchemy | 2.1.9 | PyPI/GitHub MIT | active；`pushed_at=2026-11-29`；release 2026-11-16 | `>=3.11`；typing-extensions>=4.6.0 | 未安装 | 借语义，不依赖 |
| django-simple-history | 3.13.0 | PyPI classifier + 项目说明 BSD 3-Clause；GitHub BSD-3-Clause | active；`pushed_at=2026-11-01`；release 2026-07-22 | `>=3.10`；Django>=5.2 | 未安装；Django 也不存在 | 借语义，不依赖 |
| OpenLineage Python | 1.55.0 | PyPI/GitHub Apache-2.0 | active；`pushed_at=2026-11-30`；release 2026-10-30 | `>=3.10`；attrs、python-dateutil、pyyaml、requests、httpx2、packaging | 未安装 | 借语义，不依赖 |
| Speckle / specklepy | specklepy 2026.9.3 | specklepy Apache-2.0；server 根 Apache-2.0，但 `packages/server/modules/workspaces` 与 `packages/server/modules/gatekeeper` 为 EE 许可 | specklepy active；`pushed_at=2026-11-26`；release 2026-11-16 | `>=3.11,<4`；gql、httpx、pydantic 等；可选 ifcopenshell 为 LGPL | 未安装 | 借语义，不引入 server/SDK |
| DDC CWICR | v0.4.0 | 代码 Apache-2.0；数据 CC BY-NC 4.0 + 商业许可 | active；`pushed_at=2026-08-21`；release 2026-08-21 | README 链路含 Qdrant、n8n、OpenAI 嵌入 | 未安装/未取数据 | 只借成本建模语义 |
| OpenConstructionERP | 20.6.1 | GitHub REST `AGPL-3.0`；PyPI/官方 README `AGPL-3.0-or-later` | active；`pushed_at=2026-11-30`；release 2026-11-30 | `>=3.12`；PostgreSQL 驱动、DuckDB、PyArrow、OpenCV、SQLAlchemy/Alembic 等 | 未安装 | 不采用；架构参考 |
| IfcOpenShell | 0.9.0.post1 | PyPI LGPL-3.0-or-later；LICENSE 原文 LGPLv3 | active；`pushed_at=2026-11-30` | `>=3.10,<3.16`；shapely、numpy、isodate、lark 等 | 未安装 | 不采用；未来算量线再评估 |

## 5. 分问题调研结论

### 5.1 精确数量与单位

**Pint 0.26.2** 官方说明支持 `float`、`fractions.Fraction`、`decimal.Decimal`、NumPy 等数值类型，适合表达“数值 + 单位”的分离。但 M2-1 的关键不是通用单位库，而是严格的数量语义：`content` 是权威含量，`quota_qty = content × bill.qty`，金额前不截断、不再次除 `unit_factor`。

Python 3.12 官方 `Fraction` 文档给出直接可用的成熟语义：不可变、分子分母约分、字符串/Decimal 精确构造、round 为 half-even；同时明确 `Fraction(1.1)` 不是 `11/10`。因此 M2-1 应禁止 float 直接进入权威数量，采用严格字符串或整数分子/分母。

**决定：** 借 Pint 的“数值与单位分离”语义，不引入 Pint；`ExactQuantity` 薄封装标准库 `fractions.Fraction`，禁止 float 直接进入权威数量。

**为何不直接暴露 `Fraction`：** `Fraction` 是成熟的精确有理数实现，负责约分和乘除，M2 不复写这些算法；但直接作为公共 API 会接受 float、缺少 `QTY_*` 项目错误码、允许非规范 JSON 词法，且默认 `round` 为 half-even。M2 需要的是“Fraction 内部实现 + 严格领域 API + 显式 q2 half-up”，因此采用薄封装而不是自研运算，也不是直接暴露 Fraction。

### 5.2 SQLite schema 迁移

**Alembic 1.20.1** 官方 batch 文档指出 SQLite 几乎不支持 ALTER，需要“新表 → INSERT SELECT → 删旧表 → 重命名”。这与 M2-2 的两个旧 UNIQUE 重建直接相关。必须吸收的坑点：

- 外键强制时，batch 删除目标表会失败；`PRAGMA foreign_keys` 不能在事务内切换。
- 未命名 CHECK 在 batch reflection 中不会自动保留；1.20 起会发警告，但不会自动修复。
- offline batch 需要显式 `copy_from`，autogenerate 不支持 offline。
- 迁移脚本的 downgrade 不能替代“源备份 + staging + 原子切换 + 失败恢复”。

**决定：** 借 Alembic 的版本化、可复跑、批量重建和显式降级语义；不引入 Alembic/SQLAlchemy。M2-2 写专用迁移器，并把外键、CHECK、目标已存在、序列高水位和失败回滚列为必测。

### 5.3 Repository 与事务边界

**SQLAlchemy 2.1.9** 的 Session/Unit of Work 提供了成熟事务边界语义：事务内 flush，commit 才持久化，异常 rollback。官方文档同时提醒 identity map 可能看不到其他连接已提交的变化，commit 默认过期对象，Session 不能跨线程共享。

M2 的需求比 ORM 更严格：所有写操作必须经唯一 Repository，`expected_revision` 不匹配要拒绝，实体变更、revision 和 operation_log 必须同事务提交。ORM 不是必需，反而会增加依赖和隐式行为。

**决定：** 借“一个业务写操作一个事务”的语义，不借 ORM；用 `sqlite3` 显式事务、条件 UPDATE 和唯一写入口实现。

### 5.4 追加审计与不可变运行

**django-simple-history 3.13.0** 官方文档展示了每次 create/update/delete 写历史行，并记录 `history_user`、`history_date`、`history_change_reason`、`history_type`。这是有价值的审计语义。但历史表不是天然不可变：官方提供 `cascade_delete_history=True` 和清理命令，不能直接满足 `pricing_run` 的不可变要求。

**OpenLineage 1.55.0** 官方 Object Model 定义 Run UUID、START/COMPLETE/FAIL/ABORT、输入输出 dataset facets 和版本化 facet schema URL。它适合借鉴“运行身份 + 输入/数据/引擎/产物元数据”的结构；但规范把事件描述为可追加的观测，没有定义数据库级不可变和保留策略，后端不可变/保留语义为 `待查`。同名 custom facet 会整体替换前值，不能当作追加审计。

**Speckle 2026.9** 官方文档明确：发布版本的对象快照不可变，但版本可删除、移动、改 message；可见历史受 plan 限制；Automate 多次状态调用只记录最后一次；2026.9 后单位按对象存储，`Model.units` 只是首个非空默认值。这些说明“快照不可变”和“运行记录不可变”是不同层次，M2 必须分别实现。

**决定：** 借审计字段、运行 UUID、facets、快照元数据语义；不借 Django app、OpenLineage 传输或 Speckle server。`operation_log` 与 `pricing_run` 在 SQLite 层用约束/触发器保证不可变，并用哈希复算证明完整性。

### 5.5 建造成本工作流

**DDC CWICR v0.4.0** 的代码为 Apache-2.0，数据为 CC BY-NC 4.0，商业使用需另行许可；旧 CC BY 4.0 副本不可撤销但当前/未来版本为 CC BY-NC。其资源分解、技术定额与区域价格分离、来源/版本留痕值得借鉴；Qdrant、n8n、OpenAI 嵌入链路不符合 M2-1 的无新增依赖目标。

**OpenConstructionERP 20.6.1** 提供分层 BOQ、资源装配、规则校验、BIM 算量关联和场景复制等完整流程，但为 AGPL-3.0-or-later，且依赖 PostgreSQL、DuckDB、PyArrow、OpenCV、SQLAlchemy/Alembic 等大型栈。其国外分类、费率和税务不能替代中国 `jx-2013-2004 + 建筑工程` 口径。

**IfcOpenShell 0.9.0.post1** 可作 IFC 属性、单位、几何和模型差异参考，但为 LGPL-3.0-or-later，必须单独裁决；几何数量何时可作为审核工程量的规则本轮未验证（`待查`），且不属于 M2-1。

**决定：** 只借分层 BOQ、资源分解、来源留痕和数量 provenance 语义；不采用上述项目代码、数据或运行栈。

### 5.6 标准库路线复核

| 能力 | 官方语义 | M2 用法 |
|---|---|---|
| `fractions.Fraction` | 精确有理数、不可变、约分、half-even | 作为 `ExactQuantity` 的内部实现；对外增加严格词法、项目错误码和 q2 half-up |
| SQLite Transaction | 所有读写在事务内；BEGIN 不嵌套；SAVEPOINT 嵌套；读事务隔离 | Repository 显式事务；revision/日志同事务 |
| SQLite Trigger | BEFORE/AFTER；RAISE ABORT/FAIL/IGNORE/ROLLBACK；BEFORE 修改目标行有未定义行为 | `pricing_run` 六类写防护；operation_log 追加式 |
| SQLite AUTOINCREMENT | 普通 INTEGER PRIMARY KEY 可能复用；AUTOINCREMENT 防止已提交 ID 复用 | 稳定实体 ID；迁移 sqlite_sequence 高水位 |
| SQLite foreign_keys | 事务内切换是 no-op；默认可能 OFF | 每连接事务前启用；迁移重建单独处理 |

## 6. 许可证 Gate

| 候选许可 | 对本仓库的裁决 |
|---|---|
| MIT / BSD-3-Clause / Apache-2.0 | 作为依赖使用不要求本仓库采用兼容许可证；若复制、修改或再分发代码，须保留相应声明并遵守许可证条款。本轮不复制、不引入依赖。 |
| LGPL-3.0-or-later（IfcOpenShell） | 停止并升级用户/负责人裁决；不得自行判断“只链接所以没问题”。 |
| AGPL-3.0-or-later（OpenConstructionERP） | 停止并升级用户/负责人裁决；网络服务使用也涉及 copyleft。 |
| CC BY-NC 4.0（DDC CWICR 数据） | 不得用于商业产品，除非取得单独商业许可；旧副本按具体许可判断。 |
| Speckle Server EE 目录 | 不采用 server；specklepy 的 Apache-2.0 不等于 server 全部目录可自由使用。 |
| 本仓库未声明 | 当前最高优先级阻塞：只借语义，不采用任何第三方代码/数据。 |

## 7. 依赖 Gate

本轮 `.venv` 盘点结果：

```text
DIST pint NOT_INSTALLED
DIST alembic NOT_INSTALLED
DIST sqlalchemy NOT_INSTALLED
DIST django-simple-history NOT_INSTALLED
DIST django NOT_INSTALLED
DIST specklepy NOT_INSTALLED
DIST openlineage-python NOT_INSTALLED
DIST mako NOT_INSTALLED
DIST typing-extensions 4.16.0
DIST ifcopenshell NOT_INSTALLED
DIST openconstructionerp NOT_INSTALLED
```

因此：

- 官方元数据兼容 Python 3.12 只说明版本声明，不说明本机安装、wheel、DLL 或运行通过。
- 本轮没有安装任何包，也没有做依赖解析或导入测试。
- M2-1 的标准库路线避免新增依赖，符合总计划“不引入新运行时依赖”的约束。

## 8. 对 M2-1 的决策记录

### 8.1 采用

1. 标准库 `fractions.Fraction` 实现精确有理数；`ExactQuantity` 薄封装负责严格解析、拒绝 float 隐式输入和项目错误码。
2. `sqlite3` 显式事务、约束、部分唯一索引、触发器和 AUTOINCREMENT。
3. Repository 唯一写入口；`expected_revision` 条件写；实体/revision/operation_log 同事务。
4. `pricing_run` 不可变；普通 INSERT、重复 INSERT、UPDATE、DELETE、两种 REPLACE、NULL 键全部有反向测试。
5. 结果哈希、输入/数据哈希、引擎制品哈希分层校验；缺制品显式失败。
6. 任何未来借用语义落地时，在代码旁记录项目、版本、许可证、commit 和“借语义/借机制”。

### 8.2 不采用

1. 不引入 Pint、Alembic、SQLAlchemy、Django/django-simple-history、OpenLineage、Speckle、IfcOpenShell、OpenConstructionERP。
2. 不引入 Qdrant、n8n、OpenAI 嵌入、PostgreSQL、DuckDB、PyArrow、OpenCV 等链路。
3. 不复制任何外部代码、schema、测试夹具或数据。
4. 不把 IFC 几何量、BIM 版本差异或国外成本库直接当 M2 审核/计价依据。

### 8.3 建议纳入 M2-1/M2-2 的测试项

- `ExactQuantity`：`1/3`、大工程量、严格词法、拒绝 `+1/01`、拒绝 float、q2 half-even、跨运算不截断。
- Schema：重复同号定额按 `line_no` 保序；两个旧 UNIQUE 重建；未知量 NULL + 状态；ID 不复用。
- Repository：revision 冲突、整事务回滚、operation_log 与实体同事务、全量替换顺序、来源双向唯一。
- 迁移：外键开/关、未命名 CHECK 保留、目标已存在 no-op、staging 失败恢复、sqlite_sequence 高水位。
- 不可变运行：INSERT/UPDATE/DELETE/同 ID REPLACE/不同 ID 同 run_seq REPLACE/NULL 键；结果篡改；缺引擎制品。
- 审计：operation_log 不允许 UPDATE/DELETE/REPLACE，不级联删除。

## 9. 验证命令与输出

### 9.1 计划哈希与 HEAD

```text
$ sha256sum docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md
f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100 *D:/dsh/计价软件/docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md

$ git log -1 --format='HEAD=%H%nDATE=%aI%nSUBJECT=%s'
HEAD=981bebef2bf6b84d2d876839e02c439c880e92da
DATE=2026-11-30T18:49:35+08:00
SUBJECT=feat(ocr线): 队列按业务缺口加权（房建310/市政185/安装19），三线并行（安装/市政/房建）
```

### 9.2 运行时与依赖盘点

```text
$ PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe -B -c '...'
PYTHON 3.12.15 (main, Oct  3 2026, 01:05:37) [MSC v.1944 64 bit (AMD64)]
SQLITE 3.53.1
DIST typing-extensions 4.16.0
其余候选分布 NOT_INSTALLED
```

### 9.3 权威元数据

PyPI/GitHub 包装脚本关键输出：

```text
pypi Pint 0.26.2 BSD-3-Clause via=license_expression
pypi alembic 1.20.1 MIT via=license_expression
pypi SQLAlchemy 2.1.9 MIT via=license_expression
pypi django-simple-history 3.13.0 BSD License via=classifier
pypi specklepy 2026.9.3 Apache-2.0 via=license
pypi openlineage-python 1.55.0 Apache-2.0 via=license_expression
pypi ifcopenshell 0.9.0.post1 LGPL-3.0-or-later via=license_expression
pypi openconstructionerp 20.6.1 AGPL-3.0-or-later via=license_expression
```

GitHub 活跃性关键输出：

```text
hgrecco/pint active pushed=2026-11-15
sqlalchemy/alembic active pushed=2026-11-22
sqlalchemy/sqlalchemy active pushed=2026-11-29
django-commons/django-simple-history active pushed=2026-11-01
specklesystems/specklepy active pushed=2026-11-26
OpenLineage/OpenLineage active pushed=2026-11-30
datadrivenconstruction/OpenConstructionEstimate-DDC-CWICR active pushed=2026-08-21
datadrivenconstruction/openconstructionerp active pushed=2026-11-30
IfcOpenShell/IfcOpenShell active pushed=2026-11-30
```

### 9.4 Survey 机械检查

```text
SURVEY_EXISTS True
SURVEY_BYTES 18408
SURVEY_LINES 102
REQUIRED_COLUMNS True
PLACEHOLDERS []
TRAILING_WHITESPACE_LINES 0
ENDS_NEWLINE True
```

未运行产品测试：本任务无产品代码改动，basetemp 不适用。

## 10. 修复轮 1：独立复审问题处置

- OpenConstructionERP 许可证来源已拆分为 GitHub REST `AGPL-3.0` 与 PyPI/官方 README `AGPL-3.0-or-later`，不再把同一标识归给两个来源。
- 增加 `Fraction` 直接暴露与 `ExactQuantity` 薄封装的比较：复用 Fraction 的约分/乘除，对外增加严格词法、float/bool 拒绝、项目错误码和 q2 half-up；M2-1 计划已同步改为该路线。
- 写前证据改为“两路径当时不存在，写后由本任务创建并记录 SHA-256”；不再用被忽略路径的空 `git status` 证明不存在。
- `.superpowers/sdd/.gitignore` 增加仅针对 `2026-11-30-M2-单场景编制闭环实施总计划/` 的否定规则；`git status` 已显示该目录为未跟踪，`check-ignore` 显示否定规则，M2 台账可纳入版本控制。
- Speckle EE 路径补全为 `packages/server/modules/workspaces` 与 `packages/server/modules/gatekeeper`；许可证措辞区分“依赖使用”和“复制/再分发/vendoring”。


## 10. 来源

完整 URL、访问时间和证据用途见 survey §6。核心权威来源：

- PyPI JSON：https://pypi.org/pypi/Pint/json ；https://pypi.org/pypi/alembic/json ；https://pypi.org/pypi/SQLAlchemy/json ；https://pypi.org/pypi/django-simple-history/json ；https://pypi.org/pypi/openlineage-python/json ；https://pypi.org/pypi/specklepy/json ；https://pypi.org/pypi/ifcopenshell/json ；https://pypi.org/pypi/openconstructionerp/json
- GitHub REST：https://api.github.com/repos/hgrecco/pint ；https://api.github.com/repos/sqlalchemy/alembic ；https://api.github.com/repos/sqlalchemy/sqlalchemy ；https://api.github.com/repos/django-commons/django-simple-history ；https://api.github.com/repos/OpenLineage/OpenLineage ；https://api.github.com/repos/specklesystems/specklepy ；https://api.github.com/repos/datadrivenconstruction/OpenConstructionEstimate-DDC-CWICR ；https://api.github.com/repos/datadrivenconstruction/openconstructionerp ；https://api.github.com/repos/IfcOpenShell/IfcOpenShell
- 官方文档：https://docs.python.org/3.12/library/fractions.html ；https://docs.python.org/3.12/library/sqlite3.html ；https://alembic.sqlalchemy.org/en/latest/batch.html ；https://docs.sqlalchemy.org/21/orm/session_basics.html ；https://django-simple-history.readthedocs.io/en/stable/quick_start.html ；https://openlineage.io/docs/spec/object-model/ ；https://docs.speckle.systems/workspaces/versions.md ；https://www.sqlite.org/lang_transaction.html ；https://www.sqlite.org/lang_createtrigger.html ；https://www.sqlite.org/autoinc.html
- 许可证：https://github.com/datadrivenconstruction/OpenConstructionEstimate-DDC-CWICR/blob/main/LICENSE-CODE.txt ；https://github.com/datadrivenconstruction/OpenConstructionEstimate-DDC-CWICR/blob/main/LICENSE-DATA.txt ；https://github.com/specklesystems/speckle-server/blob/main/LICENSE ；https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/COPYING.LESSER

## 11. 阶段复盘

- **目标**：在 M2-1 前完成同类实现与成熟库调研，核验版本、许可证、活跃性、依赖兼容性和已知坑点，并给出借用边界。
- **实际**：现读核验 9 个项目、8 个 PyPI 发行版、9 个 GitHub 仓库、31 项来源登记；完成 7 列必需对照表、许可证 Gate、依赖 Gate 和 M2-1 决策记录。
- **未完成**：未做候选包安装/运行实测；未裁决本仓库许可证；未验证 IFC 几何量作为审核工程量的规则；未更新 `progress.md`（本任务允许写域仅两份产物）。
- **指标前→后**：调研前只有历史初筛和记忆摘要；调研后形成 9 项目权威元数据台账、31 项可定位来源、7/7 必需列、0 个第三方代码/数据采用项。
- **证据**：survey 与本报告 §2–§10；PyPI/GitHub 现读输出；本地解释器/依赖盘点；survey SHA-256。
- **阻塞**：本仓库许可证未声明；LGPL/AGPL/CC BY-NC 采用需用户裁决；候选依赖未安装。
- **口径变化**：无。未修改 M2 数量、税、费、审计或迁移口径。
- **是否放行**：放行“仅借语义 + 标准库实现”的 M2-1 技术路线；不放行任何第三方代码/数据采用，也不代表 M2-0 或 M2-1 产品门禁通过。
- **下一动作**：将本报告与 survey 作为 M2-1 详细计划的附件；由用户/负责人另行裁决仓库许可证。M2-1 实施时按 §8.3 先写失败测试。
