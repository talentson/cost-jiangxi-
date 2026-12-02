# Task 0 实现报告（开工前准备）

> 任务：一周可演示交付计划 **Task 0**
> 需求原文：`.superpowers/sdd/2026-12-02-一周可演示交付/task-0-brief.md`
> 计划：`docs/superpowers/plans/2026-12-02-一周可演示交付.md`（Task 0 六步）
> 交付物：`docs/superpowers/plans/prep-2026-12-02.md`（准备记录，已提交）
> 首轮执行：2026-12-02 22:19–22:30；**fix 第 1 轮：22:43–23:00**（Asia/Shanghai）
> **基线解释器：`D:/dsh/计价软件/.venv/Scripts/python.exe`（Python 3.12.15）** —— 评审裁定，替换任务书原写的 `D:/工作/audit/.venv`（详见 §7 修复说明 F1）
> 代码改动：**零**。`app/`、`tools/engine/` 未动（`git status --short app tools` 为空）

**结论一句话**：环境/库/参考/口径四件事盘完——基线环境 `./.venv` 的 51 个包与 `requirements` 逐项一致、doctor 所需 5 库全部原生可 import；Step 3 具名命中 9 个项目全部列名、无一可直接复用；口径清单 **39 条（32 已确认 / 7 条 `TODO_CONFIRM`）**逐条落到文件行号。

---

## Step 1 环境与库盘点（实际命令 + 输出摘要）

### 1.1 解释器版本（两套，都实测）

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe -c "import sys;print(sys.version)"
→ 3.12.15 (main, Oct  3 2026, 01:05:37) [MSC v.1944 64 bit (AMD64)]

PYTHONUTF8=1 D:/工作/audit/.venv/Scripts/python.exe -c "import sys;print(sys.version)"
→ 3.12.15 (main, Oct  3 2026, 01:05:37) [MSC v.1944 64 bit (AMD64)]
```

两个 venv 的 Python 版本相同（3.12.15），**但包完全不同**——这是本轮最重要的发现。

### 1.2 `pip list` 包总数与关键项

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pip list --format=freeze | wc -l          → 51
PYTHONUTF8=1 D:/工作/audit/.venv/Scripts/python.exe -m pip list --format=freeze | wc -l → 146
```

**基线 `./.venv` 关键项（`importlib.metadata.version()` 逐条取值，16/16 命中）**：

| 库 | 版本 | 库 | 版本 |
|---|---|---|---|
| fastapi | 0.165.0 | rapidfuzz | 3.14.6 |
| uvicorn | 0.54.0 | rapidocr-onnxruntime | 1.2.3 |
| starlette | 1.10.0 | onnxruntime | 1.30.0 |
| openpyxl | 3.1.5 | pymupdf | 1.28.2 |
| numpy | 2.3.5 | python-docx | 1.2.0 |
| xlrd | 2.0.2 | lxml | 6.1.3 |
| pillow | 12.3.0 | psutil | 7.2.2 |
| cryptography | 50.0.2 | pytest | 9.2.0 |

`requirements.txt`（16 项）/`requirements.lock`（49 行）与上表**逐项一致**——即声明文件在基线环境下是可信的。

**对照环境 `D:/工作/audit/.venv` 的偏差（17 个关键库 11 个不符）**：fastapi 0.115.14（声明 0.165.0）、uvicorn 0.30.6、numpy 2.5.4（声明 2.3.5）、lxml 5.4.0（6.1.3）、pillow 10.4.0（12.3.0）、python-docx 1.1.2（1.2.0）、psutil 5.9.8（7.2.2）、cryptography 44.0.3（50.0.2）、pytest 8.4.2（9.2.0）、python-multipart 0.0.32（0.0.34）、starlette 0.46.2（1.10.0）；且 `rapidfuzz` / `rapidocr_onnxruntime` / `xlrd` / `onnxruntime` **完全缺失**，只能靠 `_pylibs2` 目录 + 代码内 `sys.path.insert` 补（`tools/` 下 50 个 .py 这么做）。

### 1.3 代码 import 清单（不靠记忆，用 `ast` 静态扫）

脚本（临时，未入仓）：`D:/dsh/_pt/scan_imports.py`、`D:/dsh/_pt/scan_core.py`

```bash
PYTHONUTF8=1 <基线解释器> D:/dsh/_pt/scan_imports.py
→ 顶层名 107 个；其中外部发行包 22 个（按发行包去重，含开发期 pytest）

PYTHONUTF8=1 <基线解释器> D:/dsh/_pt/scan_core.py
→ 演示主链路入口（tools/cli.py、app/main.py、app/service.py + 9 个引擎核心文件）的外部库只有 3 个：
   fastapi ← app/main.py
   openpyxl ← tools/cli.py, cost_report.py, price_diff_table.py
   rapidfuzz ← price_diff_table.py
```

即：**演示主链路的外部依赖只有 3 个库**，其余是 stdlib + 仓内模块（`tools`/`app`/`info_price`/`caliber_profile`/`gbq_xls`/`total_gate`… 共 80+ 个仓内名）。

### 1.4 库文件存在性 + 只读可打开（四个候选）

```bash
PYTHONUTF8=1 TEMP=D:/dsh/_pt TMP=D:/dsh/_pt <python> -c "
import sqlite3, os
for p in [r'out\sjms_quota.sqlite', r'out\信息价\info_price.sqlite', r'out\gld.sqlite', r'out\gld_derived.sqlite']:
    ap = os.path.abspath(p).replace('\\','/')
    con = sqlite3.connect('file:%s?mode=ro' % ap, uri=True)
    print('RO-OK', p, os.path.getsize(ap), con.execute(\"select count(*) from sqlite_master where type='table'\").fetchone()[0]); con.close()"
```

输出（原文）：

```
RO-OK  out\sjms_quota.sqlite              size=415985664  tables=50
RO-OK  out\信息价\info_price.sqlite          size=123334656  tables=4
RO-OK  out\gld.sqlite                     size=88068096   tables=15
RO-OK  out\gld_derived.sqlite             size=32321536   tables=35
```

四个库**全部存在、`mode=ro` 可打开**。「四个库文件」是计划原文点名的数量但未枚举，本组按引用频次推定，已标 `TODO_CONFIRM`（见 prep §2.3、本报告 §5-T6）。

### 1.5 临时目录可写

```bash
PYTHONUTF8=1 TEMP=D:/dsh/_pt TMP=D:/dsh/_pt <python> -c "import os,tempfile; fd,p=tempfile.mkstemp(dir='D:/dsh/_pt'); os.close(fd); print('write ok:',p); os.remove(p)"
→ TEMP= D:/dsh/_pt TMP= D:/dsh/_pt / exists: True / write ok: D:\dsh\_pt\tmp1wafk_jq
```

### 1.6 测试基线（口径纠正）

```bash
PYTHONUTF8=1 TEMP=D:/dsh/_pt TMP=D:/dsh/_pt ./.venv/Scripts/python.exe -m pytest tests -o addopts="" -q --collect-only
→ 1004 tests collected in 1.59s
```

全量执行读数（评审实测，2026-12-02）：`./.venv` = **1004 用例：1000 passed / 1 failed / 3 skipped**。
那条 failed 属并行 M2 任务的 `test_a0_3_precheck_probes`，与本计划无关。
**960 是 `D:/工作/audit/.venv` 的读数**，本计划不采用（本任务不改代码，未复跑全量；收集数已由我方复核）。

---

## Step 2 库完整性判定（摘要）

必需（→ Task 1 doctor 检查清单）：`rapidfuzz` 3.14.6、`openpyxl` 3.1.5、`pymupdf` 1.28.2、`python-docx` 1.2.0、`rapidocr_onnxruntime` 1.2.3、`fastapi` 0.165.0，以及四个库文件。
**这 5 个库在基线环境全部原生可 import，不需要 `_pylibs2`、不需要 `sys.path.insert`**（实测见 prep §1.3-A0）。

非必需（记替代方案）：`pywin32`/`pywinauto`/`uiautomation`（只服务 GBQ4 界面导出，基线环境没有；真要跑需另装或手工接线 `_pylibs2` + `os.add_dll_directory(pywin32_system32)`）、`uno`（改 `soffice --headless --convert-to`）、`capstone`/`pefile`（`tools/pylibs` 自带副本）、`Crypto`/`cv2`/`shapely`/`websocket-client`（历史探针）。

doctor 的版本断言纪律：只报运行时读数 + 主版本下限，**不写等值断言**（两套环境并存，等值必红）。

---

## Step 3 参考同类项目（关键词 / 命中 / 是否引入）

检索时点：2026-12-02 22:20–22:28。手段：`web_search` + `web_fetch`（本机 PowerShell schannel 不通，不用 curl）。
检索前先读仓内既有登记 `docs/技术选型_开源借用登记.md`（2026-11-18，已登记 9 项，其中 costing-master 已 vendored）。

**关键词（8 条，两轮）**：
1. `工程量清单 计价` / `github 工程量清单 计价 开源项目 python`
2. `GBQ 解析` / `广联达 GBQ4 文件格式 解析 开源 github python`
3. `定额 组价` / `github 定额 组价 工程造价 开源`
4. `cost estimation bill of quantities` / `github bill of quantities cost estimation open source python`
5. `GCCP 广联达 清单 导出 Excel 解析 库 python github`
6. `gitee 工程量清单 计价 开源`
7. `定额库 组价 python 开源 工程造价 软件 github star`
8. `广联达 工程量 抓取 聚合 清单 填表 python`

**具名命中 9 个（逐条列名，与 prep §3.1 一致）**：

| # | 名称 | 地址 | 语言 | 许可 | 核实程度 | 是否引入 |
|---|---|---|---|---|---|---|
| 1 | aicost | github.com/BruceLee1024/aicost | Python 3.12 + FastAPI + SQLAlchemy + SQLite / React+TS | 非商用（禁止商业用途） | 原文 README | **不引入** |
| 2 | cad-boq-pipeline | github.com/xixiaohe/cad-boq-pipeline | Python | **GPL-3.0** | 原文 LICENSE | **不引入** |
| 3 | OpenConstructionERP | github.com/datadrivenconstruction/OpenConstructionERP | TypeScript | AGPL-3.0 | 摘要（二手源已标注） | **不引入** |
| 4 | cost-data | github.com/BruceLee1024/cost-data | Python 3.13 + FastAPI + React | 未标注 | 摘要 | **不引入** |
| 5 | costing-master | github.com/jayden-lg/costing-master | Markdown / Skill | MIT | **本仓实证**（commit `39444a4`，61 文件） | **已引入**（2026-11-18，文档级） |
| 6 | gaeb-parser | github.com/meindonut/gaeb-parser | Python | MIT | 摘要 | **不引入** |
| 7 | Project_cost_list | github.com/nainai23012/Project_cost_list | Python + PyQt5 | 未标注 | 摘要（最后提交 2022-01） | **不引入** |
| 8 | AIBidForge5.0 | gitcode.com/qzp001/AIBidForge5.0 | Python monorepo | 未确认 | 摘要 | **不引入** |
| 9 | DDC_Skills_for_AI_Agents_in_Construction | github.com/datadrivenconstruction/DDC_Skills_... | Python（221 skills） | 未标注 | 摘要 | **不引入** |

**不计入的命中（6 类，避免数字虚增）**：ClawHub「造价文件诊断器」（skill 页非仓库）、广联达清标（商业产品）、GBQ4 下载站（商业软件）、OpenConstructionERP 的文档镜像/PyPI/owner 聚合页（同项目重复来源）、proginn 外包需求帖、pconline 问答。

**结论**：**未检索到可直接复用的完整项目。** 9 个具名项目没有一个是「中国省级定额 + GBQ/表-09 解析 + 取费引擎 + 送审审定对账出件」的完整实现；
唯一已引入的是 2026-11-18 的 costing-master（MIT，规则文档 + 落地 `tools/engine/boq_check.py`），本轮已用 `git log` + LICENSE 原文复核属实。
顺手核实出登记表一处不准：**cad-boq-pipeline 登记写「未标注」，实测 LICENSE 是 GPL-3.0** → 建议更正（本轮不改那份文件，属 deferred）。

---

## Step 4 成熟库优先核查（摘要）

| 能力 | 选用 | 版本 | 结论 |
|---|---|---|---|
| 表达式求值 | 标准库 `ast` + 白名单 | 内置 3.12.15 | `tools/engine/quantity_expr.py`（96 行）只允许 `Constant/BinOp/UnaryOp` 与 `+ - * /`，禁属性访问与函数调用；不引入 `simpleeval`/`asteval`（它们默认放行函数调用，比现状更宽） |
| Excel | `openpyxl` | 3.1.5 | 不写 xlsx 解析器；`.xls`（BIFF）openpyxl 不支持 → 用 `xlrd` 2.0.2（基线已有） |
| 模糊匹配 | `rapidfuzz` | 3.14.6 | 用 `fuzz.token_set_ratio`（`price_diff_table.py:271`），不手写编辑距离 |
| PDF | `pymupdf` | 1.28.2 | 新代码用 `import pymupdf`（`fitz` 1.28 起打 deprecation 警告） |
| Web | `fastapi` + `uvicorn` | 0.165.0 / 0.54.0 | 不写 HTTP 框架 |
| 定额口径 / 单位系数 / 取费规则 | **自研** | — | 无现成库（Step 3 已证；`pint` 只做物理量纲，不懂「定额单位 10m³/100m 系数」）；自研边界与计划原文一致 |

---

## Step 5 口径清单（**39 条**；见 prep §Step 5 全文）

状态判定规则（我定的）：「已确认」= 有仓内文档或源件明文写死，或已由夹具 pin 住具体数值；「TODO_CONFIRM」= 只有代码、无书面依据，或文档自己写「未决」。材料综合税率按要求取 `docs/reference/各年度数据完整性评估.md` §四十五/四十六。

| 类别 | 条数 | 已确认 | TODO_CONFIRM | 代表条目 |
|---|---|---|---|---|
| A 单位系数 | 7（A1–A7） | 6 | 1（A7 换算矩阵书面来源） | A1 `定额量=清单量÷单位系数`，只在输入是清单量时用一次；A2 表-09「数量」已是定额量不得再除 |
| B 税率 | 8（B1–B8） | 6 | 2（B6 商品混凝土 2024 切换时点、B8 2024 取费税率） | B1 赣建价〔2019〕1号平均税率 3.01/8.86/12.89/12.75/11.47；B3 `除税价=含税价÷(1+平均税率)` |
| C 计费基数 | 7（C1–C7） | 6 | 1（C6 2024 取费） | C1 2017：措施/管理费/利润以定额人工费，规费以人工+机械，税金以税前造价；C2 基数必须含措施人工（1,864.61 vs 74,434.94） |
| D 匹配规则 | 11（D1、D1b、D2–D10） | 9 | 2（D2 主词 0.6、D3 阈值 72/55） | D4 倍数守卫 3×；D5 守卫须在最终采用前统一执行（代码已核对在 `price_diff_table.py:434-441` 公共路径）；D8 空编号必拒；D9 跨册按(册,编号) |
| E 合计舍入 | 6（E1–E6） | 5 | 1（E4 2017 三费舍入位置） | E1 Decimal + ROUND_HALF_UP；E2 分项先舍入再合计（140,772.48 非 140,772.49）；E3 资源级先求和再 q2；E5 恒等式不闭合即拒出 |
| **合计** | **39** | **32** | **7** | — |

`TODO_CONFIRM` 7 条：T1 混凝土税制切换时点、T2 2024 取费费率、T3 模糊匹配阈值、T4 折算含量区间 (0.01,10]、T5 2017 三费舍入位置、T6 doctor 的「四个库文件」、T7 单位换算矩阵来源。**不给猜测值**，代码里一律标 `TODO_CONFIRM` 并在出件披露。

---

## Step 6 提交

首轮：`a6a0ba3` `docs(prep): 开工前准备记录（环境/库/参考/口径）`（1 file changed, 404 insertions）
fix 第 1 轮：见文末 §7（追加 prep 修订 + 本报告）

---

## 6 我做的判断及理由

**J1｜静态 `ast` 扫描而不是拿 `requirements.txt` 当 import 清单**：declared vs actually-imported 是两个问题。初版的「requirements 不可信」判断已在 fix 轮改判（只对对照环境成立）。
**J2｜「已装」以基线解释器 `import` 成功为准**，`_pylibs2` 单列一类——否则 doctor 会误判全绿。
**J3｜原「doctor 顶层 import rapidfuzz 必失败」的结论已失效**：那是对照环境的现象；基线环境 `rapidfuzz 3.14.6` 常规安装，直接 import 即可。保留为历史记录，避免后人重踩。
**J4｜`_pylibs2` 的 numpy/pillow 双份**：判为对照环境风险，基线无此问题，只记录不改环境。
**J5｜pywin32 在 `_pylibs2` 里「装了但默认不可用」**：`.pth` 只在 site 处理时生效，`sys.path.insert` 不处理；补三目录 + `add_dll_directory` 才通。不写清楚，后人碰 GBQ4 导出会重踩。
**J6｜「四个库文件」我做了推定并标 TODO**：留空会让 Task 1 无法开工，推定 + 显式标注比让下游猜更安全。
**J7｜Step 3 检索不到就如实写，不编项目名**：9 个具名项目全列名 + 6 类排除项给理由 + 关键词与时点可复核。
**J8｜「已确认」标准是我定的并对用户规则做了延伸**：严格只认 §45/46 会把「仓内文档已写死、且有 bug 现场验证」的口径（单位系数、计费基数、倍数守卫）错标成 TODO，反而误导实现者；凡文档自己写「未决」的一律 TODO（E4 没被放过）。
**J9｜E2 与 E3 看似矛盾判为不同层级**：E2 管「取费项之间」，E3 管「同一类别资源内部」，两层同时成立；按用户裁定「分项先舍入再合计」为现行做法，未改。
**J10｜E4 不让用户裁定落空**：`engine-precision-design.md:224` 与 v2 计划都写「由用户本人裁决」，只标 TODO。
**J11｜范围纪律**：起手 `git status` 就有 8 个已改文件 + 大量未跟踪目录，一律不 add、不 commit、不碰，只提交具名文件。
**J12｜先读仓内既有登记再上网**：第一版草稿把已 vendored 的 costing-master 写成「建议借鉴」，读了 `git log 39444a4` 才改对。教训：参考项目环节先 grep 仓内登记，再上网。

---

## 7 修复说明（评审 fix 循环 第 1 轮）

本轮修 4 条 Important，均只改文档、未动代码。

### F1 — 基线解释器与数据自相矛盾（Important 1）

**改法**：在 prep 里显式区分两套环境，并把**基线钉在 `./.venv/Scripts/python.exe`**；凡「本计划要用的版本号」一律取它的读数。

| 位置 | 改动 |
|---|---|
| prep L6–L10（头部） | 删掉「解释器：audit venv」，改为**加粗声明基线 = `./.venv`（3.12.15）** + 「另一套只作对照环境」+ 修订时点 |
| prep L16–L71（新 §1.1） | 标题改「两套解释器与各自实测读数」；补基线（51 包）与对照（146 包）两组读数；新增**16 行两套版本差异表**；新增「基线为什么定 `./.venv`」三条硬理由（test.ps1 只认它 / 与 requirements 逐项一致 / doctor 5 库原生可 import） |
| prep L86–L119（新 A0 表） | 新增「**A0. 基线环境 `./.venv` 的已装读数（本计划采用）**」17 行版本表，并把 doctor 取版本实测命令写进去 |
| prep L121 / L137 / L159 / L180 | 原 A/B/C/D 四节全部重标为「**对照环境**」；D 节标题改「两套解释器并存的事实与裁定」，附裁定理由 |
| prep L159–L178（C 表） | 版本不符表加一列「**基线 `./.venv`**」逐项打勾，并**改判**：`requirements.txt`/`lock` 与基线逐项一致，「两份文件都不可信」只对对照环境成立 |
| prep L199–L216（§2.1） | doctor 期望版本全部换成基线读数（fastapi 0.165.0、python-docx 1.2.0、rapidocr 1.2.3…）；新增「**doctor 的版本断言纪律**」：只报读数 + 主版本下限，**不写等值断言**（防本轮问题复发） |
| prep L529–L536（交接） | 第 1、2 条硬结论重写：基线解释器 + 5 库原生可 import |
| prep L488–L536（复现命令） | `PY` 改为 `./.venv`，新增 `PYA` 作对照；包总数改双读数（51 / 146）；新增测试收集数与基线 pip 读数两条命令 |

**核验（本轮实跑，16 项全对）**：

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe -c "
import sys, importlib.metadata as md
print('解释器', sys.version.split()[0], '@', sys.executable)
for n in ['fastapi','numpy','openpyxl','rapidfuzz','pymupdf','python-docx','rapidocr_onnxruntime','uvicorn','starlette','xlrd','lxml','pillow','psutil','cryptography','onnxruntime','pytest']:
    print('%-24s' % n, md.version(n))"

→ 解释器 3.12.15 @ D:\dsh\计价软件\.\.venv\Scripts\python.exe
  fastapi 0.165.0 / numpy 2.3.5 / openpyxl 3.1.5 / rapidfuzz 3.14.6 / pymupdf 1.28.2
  python-docx 1.2.0 / rapidocr_onnxruntime 1.2.3 / uvicorn 0.54.0 / starlette 1.10.0
  xlrd 2.0.2 / lxml 6.1.3 / pillow 12.3.0 / psutil 7.2.2 / cryptography 50.0.2
  onnxruntime 1.30.0 / pytest 9.2.0
```

三项必核（评审要求）：**解释器 3.12.15 ✅、fastapi 0.165.0 ✅、numpy 2.3.5 ✅**，与 prep A0 表逐字一致。

### F2 — 测试数错标（Important 2）

**改法**：prep L60–L71 新增「测试基线（基线解释器实测）」块：`--collect-only` → **1004 tests collected in 1.59s**（我方实跑复核）；
全量读数写 **1004 = 1000 passed / 1 failed / 3 skipped**，并注明「**那条 failed 属并行 M2 任务 `test_a0_3_precheck_probes`，与本计划无关**；960 是 audit venv 的读数，本计划不采用」。
prep L185（D 表）把 960 归到对照环境那一行，基线行改写 1004。
复现命令段（L488+）补了 `pytest --collect-only` 与全量读数注释。

### F3 — Step 3 命中数不可复核（Important 3）

**改法**：把 9 个具名命中**逐条列名**成表（prep L265–L290），列名/地址/语言/许可/**核实程度**（原文 / 摘要 / 本仓）/可复用点/是否引入；
两处矛盾数字（11 与 7）统一为 **9**，并声明「数字与本表行数一致」；
新增「**明确排除、不计入**」子表（6 类：ClawHub skill 页、广联达清标、GBQ4 下载站、OpenConstructionERP 4 个重复来源、proginn 需求帖、pconline 问答）并给理由；
§3.3（L299–L311）与 J7（L462）同步改为 9 个并点出「4 个取到原文/仓内实证，5 个仅摘要级」。

### F4 — 实现报告文件缺失（Important 4）

**改法**：本文件即补写产物，落在 brief 要求的路径。四块内容按 brief：
① 四项盘查的命令与输出摘要（§Step 1）；② 参考项目关键词/命中/是否引入（§Step 3）；③ 口径清单表格（§Step 5，全文在 prep）；
④ 判断及理由（§6）。修复说明在 §7。
**留存如实说明**：本轮所有读数都是本次会话实跑得到（原始输出已摘录在文中，含 `RO-OK` 四行、`1004 tests collected`、16 项版本表）；
**唯一非我方实跑的是全量结果 1000 passed / 1 failed / 3 skipped**（评审实测），已标明来源，我方只复核了收集数 1004。

### 未处理（评审已记为 deferred）

`test.ps1` 行号引用、`913 行`口径、`GPL-3.0` 的 follow-up owner —— 按评审指示本轮不动。

---

## 8 本轮提交与纪律记录

| 项 | 值 |
|---|---|
| 首轮提交（Task 0 原始交付） | `a6a0ba3` `docs(prep): 开工前准备记录（环境/库/参考/口径）` —— 1 file, +404 |
| **fix 第 1 轮提交** | **`7a41fd4`** `docs(prep): Task0 fix1——基线解释器改 ./.venv、测试数改 1004、Step3 逐条列名、补 task-0-report` —— **2 files, +492 / −82** |
| 改动文件 | ① `docs/superpowers/plans/prep-2026-12-02.md`（修改，+217/−82）② `.superpowers/sdd/2026-12-02-一周可演示交付/task-0-report.md`（新建，本文件） |
| 代码改动 | **零**（`git status --short app tools` 为空） |

**两条必须交代的操作事实**：

1. **提交用 pathspec 而不是 `git commit`（裸）**。本轮操作时，共享索引里已经有**并行 M2 agent 暂存的 22 个文件**
   （`.superpowers/memory/*.md`、`.superpowers/sdd/.gitignore`、M2 的 brief/report/review-package、`progress.md` 等）。
   若裸跑 `git commit`，会把别人的 WIP 卷进我的提交。因此用
   `git commit -m "..." -- <两个具名文件>`，提交前后对「他人暂存清单」做了 `diff` 比对：**IDENTICAL，未动他人内容**。

2. **`.superpowers/sdd/` 在本机被 `.superpowers/sdd/.gitignore`（内容 `*`，仅放行 `.gitignore` 与 2026-11-30-M2 目录）忽略**，
   所以本文件是用 `git add -f` **单文件强加**的，**没有改那份 `.gitignore`**。
   若评审希望本文件只留本地、不入库，一条命令即可回退：`git rm --cached ".superpowers/sdd/2026-12-02-一周可演示交付/task-0-report.md"`。

**本轮核验记录（全部实跑）**：

| 核验项 | 命令 | 结果 |
|---|---|---|
| 基线解释器版本 | `./.venv/Scripts/python.exe -c "import sys;print(sys.version)"` | 3.12.15 ✅ |
| 基线 fastapi | `importlib.metadata.version("fastapi")` | 0.165.0 ✅ |
| 基线 numpy | `importlib.metadata.version("numpy")` | 2.3.5 ✅ |
| 其余 13 项版本 | 同上循环 | rapidfuzz 3.14.6 / rapidocr 1.2.3 / openpyxl 3.1.5 / pymupdf 1.28.2 / python-docx 1.2.0 / uvicorn 0.54.0 / starlette 1.10.0 / xlrd 2.0.2 / lxml 6.1.3 / pillow 12.3.0 / psutil 7.2.2 / cryptography 50.0.2 / onnxruntime 1.30.0 / pytest 9.2.0 —— 与 prep A0 表逐项一致 ✅ |
| 测试收集数 | `pytest tests -o addopts="" -q --collect-only` | 1004 ✅ |
| 口径清单条数 | 脚本统计 `### [A-E].` 段内 `| X\d` 行 | 39 条 = 32 已确认 + 7 TODO ✅ |
| prep 表格结构 | 列数一致性检查 | 不一致行 0 ✅ |
