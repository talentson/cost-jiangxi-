# 按体系分库的编制闭环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **取代** `docs/superpowers/plans/2026-11-15-import-and-pricing-closure.md`。原计划目标是「用 2004 定额 + 官方 2017 费率算出综合单价」，把两套体系混成一条默认路径，这条目标作废。原 Tasks 1–6 的处置见下文，不要按原目标继续做。

**Goal:** 软件按「清单体系 + 定额体系 + 费用体系」成套选用，把表-08／表-09（或已套定额组合）编成可复算的综合单价和总造价；先接通已有正文依据的「2013 清单／计量规范 + 江西 2017 消耗量定额及统一基价表 + 2017 费用定额」。

**Architecture:** `import/` 只把源文件解析成 `model.Project`（纯数据，保留一条清单挂多定额，不重算匹配）。每个 `Project` 必须绑定一个 `PricingSystem`（清单标准、定额序列、费用文件的合法三元组）。`engine/` 只在该体系内查定额、取费、出 `PriceResult`；非法组合直接失败，不静默回退到另一套库或费率。报表层按该体系的费用结构出表。2024 只做计价规则层，项目库与江西新配套未就绪前不得用 2008 附录或 2013 项目冒充。

**Tech Stack:** Python 3.12（`D:\工作\audit\.venv\Scripts\python.exe`）、openpyxl、sqlite3、decimal、pytest。并行 CLI 仍是 `tools/pricing_cli.py`；在计算服务彻底停手之前，不改 `tools/cli.py`。

**依据:** `/workspace/norms/understanding.md`（2026-11-17 通读 GB 50500-2008、GB 50500-2013、GB/T 50500-2024 与江西 2017 费用定额）。2013、2024 正文来自扫描 OCR，除已目视校对条款外，不得当逐字法定文本。

## 原计划处置

| 原任务 | 状态 | 本计划中的处理 |
|---|---|---|
| Task 1 工程模型 | 已完成并提交 | 保留。本计划 Task 3 为其增加 `system_id` 等绑定字段，不改「清单挂多定额」和 `BillItem.feature`。 |
| Task 2 表-08／表-09 导入 | 功能已通，六份文件未提交 | 本计划 Task 1：改过期测试后，经确认只提交这六份。加密原生 `.GBQ4` 维持明确失败，不解密。 |
| Task 3 2004 基价法 | 已完成，但与 2017 费率混用 | 降为「2008 清单 + 江西 2004／2006 定额 + 2004 费用」专用引擎（Task 5）。不再作为默认路径。 |
| Task 4 清单→定额 Top1／Top3 匹配率 | 口径已废除 | **从本计划移除。** 匹配率不是产品门槛。按项目特征辅助套定额单独立项，见「本计划不做」。 |
| Task 5 NAS 计价书配对 | 已完成并提交 | 保留为以后辅助套定额的依据库，本计划不再扩展评测指标。 |
| Task 6 正式 CLI 并入 `tools/cli.py` | 仅有并行入口 | 本计划 Task 8 先把 `--system` 做到 `tools/pricing_cli.py`；并入正式 CLI 等到计算服务停手，单独立项。 |

## Global Constraints

- 清单体系、定额体系、费用体系分库分用。合法套别只有：`jx-2008-2004`、`jx-2013-2017`、`jx-2024-pending`。不得把 2008 附录、2013＋2017 赣定额、2024 计算标准混成一套默认库。
- 有表-09 时，必须保留书中已套定额组合再取费组价，禁止拆成一对一匹配后重套。
- 金额一律 `Decimal` + `ROUND_HALF_UP` 两位；禁止 float 累加后四舍五入。
- 数据侧库只读：`out/sjms_quota.sqlite`、`out/gld.sqlite`、`out/信息价/info_price.sqlite` 一律 `mode=ro`。
- 不编造定额、单价、工程量。查不到记入 `PriceResult.missing`，并非 0 退出。
- 2024 口径一律 `status="待核实"`，不得产出审定件。不解密 `清单数据.dat` 或加密 `GBQ.GSP`。
- 2017 费用定额所载增值税税率（文本见 11%）是否已被后续文件替代，本计划实施时若未见现行文件，费率须带 `tax_rate_status="待核实"`，不得静默当现行税率。
- 提交只加本任务点名的文件，禁止 `git add -A`。不碰碰撞黑名单：`tools/cli.py`、`tools/web/app.py`、`tools/make_release.py`、`tools/gbq4/`、`extract_nas_pairs.py`／`scale_nas_pairs.py`／`eval_match_gold.py`、脏的 `01`／`02`／`06` 文档、`_libs/`。每个任务结束先出示 diff，确认后再提交。
- 不再做通用／全套表格导出，不再把定额匹配率写入测试门槛或工单目标。

---

## 文件与职责

| 路径 | 职责 |
|---|---|
| `tools/engine/system_registry.py` | 新建。登记三套 `PricingSystem`，校验合法三元组，拒绝混用。 |
| `tools/model/project.py` | 修改。为 `Project` 增加 `system_id`、`contract_type`、`status`；不改清单挂多定额结构。 |
| `tools/pricing_cli.py` | 修改。JSON 读写带上体系字段；`import`／`price` 增加 `--system`；2024 强制 `待核实`。 |
| `tools/engine/pricing.py` | 修改。`price_project` 必须接收体系；按 `system_id` 选定额库和费用结构，禁止再默认「2004 库 + 2017 费率」。 |
| `tools/engine/fee_program.py` | 新建。2013＋2017 与 2024 的费用程序和恒等式，与 2008／2004 基价法程序分开。 |
| `tools/engine/bill_rules.py` | 新建。清单五项完整性、不可竞争费、特征不符标记、2013／2024 工程量偏差 15% 规则（先做可测试的纯函数，不在本计划做完整合同计量产品）。 |
| `tests/test_system_registry.py` | 新建。非法组合与合法套别。 |
| `tests/test_fee_program.py` | 新建。两套费用结构的恒等式与「不得把 2017 规费打进 2024」。 |
| `tests/test_bill_rules.py` | 新建。规则纯函数。 |
| `tests/test_gbq4_table09.py` | 修改。把两条过期导出测试的样本改到 `samples/nas_工程样本/建筑工程.xls`。 |
| `tests/test_pricing.py`、`tests/test_pricing_cli_gbq_import.py` | 修改。组价必须显式传体系；旧测试不得再默认混用。 |

不在本计划创建或修改：`tools/cli.py`、`tools/gbq4/`、匹配评测脚本、2024 清单库解密工具。

---

### Task 1: 把已打通的表-09 导入入库

**Files:**
- Modify: `tests/test_gbq4_table09.py`（两条仍指向已无合格表-09 的 `*第二教学实践楼002.xls` 的测试）
- Commit only: `tools/import_/gbq4_table09.py`、`tools/gbq4_export.py`、`tests/test_gbq4_table09.py`、`tools/import_/gbq_source.py`、`tests/test_pricing_cli_gbq_import.py`、`tools/pricing_cli.py`

**Interfaces:**
- 已有：`python tools/gbq4_export.py <输入.GBQ4|.xls|.xlsx> --out <表-09.xlsx>`
- 已有：`python tools/pricing_cli.py import <输入> --out <工程.json>`（有表-09 时默认挂定额组合，`--no-attach-quotas` 可关）
- 加密原生 `.GBQ4` 退出码 1，不编造。

- [ ] **Step 1: 把两条过期测试的样本改到 `samples/nas_工程样本/建筑工程.xls`**

`test_silent_export_table09_from_gbq4_xls` 与 `test_cli_exports_and_prints_output_path` 必须断言：命令退出 0、输出 xlsx 存在、表内能读到清单行且至少一行挂了多条定额（或至少挂了定额）。不得再引用已无合格表-09 的旧样本。若 `建筑工程.xls` 路径与仓库不一致，先在仓库内定位真实相对路径，再改测试，不要写死不存在的路径。

- [ ] **Step 2: 跑测试**

```bash
D:\工作\audit\.venv\Scripts\python.exe -m pytest tests/test_gbq4_table09.py tests/test_pricing_cli_gbq_import.py -v
```

期望：全部通过。若仍有失败，只修这两份测试或确认导出仍拒绝无表-09 的样本（拒绝是正确行为，应换有表-09 的样本，而不是放宽断言）。

- [ ] **Step 3: 出示 named-file diff，确认后提交**

```bash
git add tools/import_/gbq4_table09.py tools/gbq4_export.py tests/test_gbq4_table09.py tools/import_/gbq_source.py tests/test_pricing_cli_gbq_import.py tools/pricing_cli.py
git commit -m "feat(import): 表-09 静默导出接入 import 并挂定额组合"
```

禁止 `git add -A`。本任务不改组价引擎。

---

### Task 2: 登记三套合法计价体系，拒绝混用

**Files:**
- Create: `tools/engine/system_registry.py`
- Test: `tests/test_system_registry.py`

**Interfaces:**
- Produces:

```python
from dataclasses import dataclass
from typing import Literal

SystemId = Literal["jx-2008-2004", "jx-2013-2017", "jx-2024-pending"]

@dataclass(frozen=True)
class PricingSystem:
    system_id: SystemId
    bill_standard: str          # "GB50500-2008" / "GB50500-2013" / "GBT50500-2024"
    quota_series: str           # "jx-2004" / "jx-2017" / ""
    fee_schedule: str           # "jx-2004-fee" / "jx-2017-fee" / "gbt50500-2024-vat"
    fee_keys: tuple[str, ...]   # PriceResult.fee 允许的键，按汇总顺序
    status: str                 # "可用" / "待核实"

class UnknownSystemError(ValueError):
    """system_id 不在登记表中。"""

class MixedSystemError(ValueError):
    """清单、定额、费用不属于同一套合法组合。"""

def get_system(system_id: str) -> PricingSystem:
    """按 id 取登记项；未知则 raise UnknownSystemError。"""

def require_system(bill_standard: str, quota_series: str, fee_schedule: str) -> PricingSystem:
    """三元组必须整套命中；否则 raise MixedSystemError，消息写明三者各自是什么、哪套才合法。"""
```

三套登记内容（写死在 `SYSTEMS: dict[str, PricingSystem]`，本任务不要读外部配置文件）：

1. `jx-2008-2004`：`GB50500-2008` + `jx-2004` + `jx-2004-fee`；`fee_keys` 暂保持现有基价法键 `("A","B","C","E","F","G","H","J","K")`；`status="可用"`。定额库对应现有 `sjms_quota` 的 tj2005／zs2005／az2005／sz2006／yl2006（2004／2006 序列）。
2. `jx-2013-2017`：`GB50500-2013` + `jx-2017` + `jx-2017-fee`；`fee_keys=("分部分项","措施","其他","规费","税金","总造价")`；`status="可用"`。对应 2017 消耗量定额及统一基价表、2017 费用定额。清单项目按 GB 50854／50856／50857-2013 等计量规范，本任务只登记标准号，不导入计算规范全文。
3. `jx-2024-pending`：`GBT50500-2024` + `quota_series=""` + `gbt50500-2024-vat`；`fee_keys=("分部分项","措施","其他","增值税","总造价")`；`status="待核实"`。`quota_series` 为空表示本套定额与江西新费用正文未见，禁止用 2017 定额或 2017 规费表填空。

- [ ] **Step 1: 写失败测试** `tests/test_system_registry.py`

```python
import pytest
from tools.engine.system_registry import (
    get_system,
    require_system,
    UnknownSystemError,
    MixedSystemError,
)

def test_get_2013_system_pairs_jiangxi_2017():
    s = get_system("jx-2013-2017")
    assert s.bill_standard == "GB50500-2013"
    assert s.quota_series == "jx-2017"
    assert s.fee_schedule == "jx-2017-fee"
    assert s.fee_keys == ("分部分项", "措施", "其他", "规费", "税金", "总造价")
    assert s.status == "可用"

def test_2024_has_no_fee_guifei_and_is_pending():
    s = get_system("jx-2024-pending")
    assert "规费" not in s.fee_keys
    assert s.quota_series == ""
    assert s.status == "待核实"

def test_unknown_system_raises():
    with pytest.raises(UnknownSystemError):
        get_system("jx-2008-2017")

def test_mix_2008_bill_with_2017_fee_raises():
    with pytest.raises(MixedSystemError):
        require_system("GB50500-2008", "jx-2004", "jx-2017-fee")
```

- [ ] **Step 2: 跑红**

```bash
D:\工作\audit\.venv\Scripts\python.exe -m pytest tests/test_system_registry.py -v
```

期望：`ModuleNotFoundError: tools.engine.system_registry` 或导入失败。

- [ ] **Step 3: 实现** `tools/engine/system_registry.py`，按上面的接口写死三套登记。`require_system` 用精确字符串匹配三元组，不要做「最接近的一套」模糊回退。

- [ ] **Step 4: 跑绿**，同 Step 2 命令，期望 4 passed。

- [ ] **Step 5: 出示 diff，确认后提交**

```bash
git add tools/engine/system_registry.py tests/test_system_registry.py
git commit -m "feat(engine): 登记 2008/2013/2024 三套计价体系并拒绝混用"
```

---

### Task 3: 工程模型与 JSON 绑定体系

**Files:**
- Modify: `tools/model/project.py`
- Modify: `tools/pricing_cli.py` 中 `project_to_dict` / `project_from_dict` / `cmd_import` / `cmd_price`
- Test: `tests/test_model_project.py`（追加，不删原有清单挂多定额测试）、`tests/test_pricing_cli_gbq_import.py`（追加体系字段断言）

**Interfaces:**
- `Project` 增加字段（均有默认值，以免旧测试一次性全碎，但组价入口必须再校验）：

```python
system_id: str | None = None
contract_type: str | None = None   # "单价合同" / "总价合同" / "成本加酬金" / None
status: str | None = None          # 2024 必须是 "待核实"
```

- `project_to_dict` / `project_from_dict` 读写上述字段。现有的文件名 `caliber` 若仍出现，只作为检测线索，真正组价以 `system_id` 为准；不要同时维持两套互相打架的口径字段。若保留 `caliber`，须能单向映射到 `system_id`，映射表写在 `system_registry.py` 的 `system_id_from_caliber(caliber: str) -> str`。
- `pricing_cli import` 增加可选 `--system {jx-2008-2004,jx-2013-2017,jx-2024-pending}`。未传时：仅当检测结果唯一时写入 `system_id`；无法唯一判定则 JSON 里 `system_id` 为空，退出码仍可以是 0（导入成功），但打印明确提示「未绑定体系，price 前必须指定 --system」。
- `pricing_cli price`：JSON 已有 `system_id` 时以它为准；命令行 `--system` 若与 JSON 不一致，退出 1，不覆盖、不混算。JSON 无 `system_id` 且未传 `--system`，退出 1，提示合法三套 id。
- 绑定 `jx-2024-pending` 时，`status` 强制写成 `"待核实"`，不得写成审定。

- [ ] **Step 1: 写失败测试**（追加到 `tests/test_model_project.py`）

```python
from tools.model.project import Project

def test_project_keeps_system_binding():
    p = Project(name="demo", units=[], system_id="jx-2013-2017", contract_type="单价合同", status=None)
    assert p.system_id == "jx-2013-2017"
    assert p.contract_type == "单价合同"
```

再在 CLI 测试中断言：`project_to_dict` 往返后 `system_id` 不丢失；`price` 在无 `system_id` 且无 `--system` 时退出 1。

- [ ] **Step 2: 跑红**，确认是字段缺失或 CLI 未拒绝，而不是测试写错。
- [ ] **Step 3: 实现字段与 CLI 绑定逻辑。** 不在本任务改 `price_project` 的取费公式。
- [ ] **Step 4: 跑绿**，并回归 `tests/test_model_project.py tests/test_pricing_cli_gbq_import.py`。
- [ ] **Step 5: 出示 diff，确认后提交** `fix(model): Project 绑定计价体系并在 price 前拒绝未选体系`。

---

### Task 4: 只读核查 2017 定额在 gld.sqlite 中的表结构

**Files:**
- Create: `docs/superpowers/plans/2017-quota-schema.md`（只写核查结果，不改正文库）
- Test: 无代码测试。本任务的验收是这份对照表，供 Task 5 使用。

**要求：**

用 `sqlite3` 以 `mode=ro` 打开 `out/gld.sqlite`（以及如有需要的 `out/sjms_quota.sqlite`），查清：

1. 江西 2017 消耗量定额／统一基价表落在哪些表、如何用专业或 `standard_registry` 过滤；记录数是否仍约为房屋建筑、安装、市政等合计约 36945 条。
2. 定额编号、名称、计量单位、单位系数（若有）、人工／材料／机械基价或综合基价的实际列名。不要臆造列名。
3. 现有 `price_project` 对 `sjms_quota` 的查找键（库名 `tj2005` 等、编号列）与 2017 表的对应关系：能一一映射就写映射，不能映射就写「不能直接用 2004 查找函数查 2017」。
4. 2017 费用定额的官方费率数据现在落在哪个只读文件（如 `out/rates_2017.json` 或 gld 中的费用 XML）。列出专业键。若只有 2017 费率、没有单独的 2004 费率文件，必须在对照表里写明，Task 5 不得继续拿 2017 费率去配 `jx-2008-2004`。

不允许写入这两个 sqlite。核查命令示例：

```bash
D:\工作\audit\.venv\Scripts\python.exe -c "import sqlite3; con=sqlite3.connect('file:out/gld.sqlite?mode=ro', uri=True); print(con.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall())"
```

- [ ] **Step 1: 只读列出 gld／sjms 的表与 standard_registry 行。**
- [ ] **Step 2: 对 2017 定额抽样 3 条，记下真实列名和一条完整样例（编号、名称、单位、基价）。**
- [ ] **Step 3: 写出 `docs/superpowers/plans/2017-quota-schema.md`，明确 Task 5 该用哪张表、哪几列。若 2017 定额细目不可用（缺表、缺基价、加密），对照表结论必须是「jx-2013-2017 组价阻塞，不得回退到 tj2005」，而不是改用 2004 库顶上。**
- [ ] **Step 4: 出示该文档后提交** `docs(engine): 记录 2017 定额库只读表结构`。

---

### Task 5: 按体系选库组价，拆开 2004 定额与 2017 费率的默认混用

**Files:**
- Modify: `tools/engine/pricing.py`（`price_project` 签名与分支）
- Create: `tools/engine/fee_program.py`
- Modify: `tests/test_pricing.py`
- Test: `tests/test_fee_program.py`

**Interfaces:**
- 新签名（打破旧的默认混用；旧测试必须改成显式传体系，不允许再靠默认专业去搭 2017 费率）：

```python
def price_project(
    project: Project,
    *,
    system_id: str,
    profession: str,
    db_path: str | None = None,
) -> PriceResult:
    ...
```

- `PriceResult` 增加 `system_id: str`、`status: str`。`fee` 的键必须是该体系 `fee_keys` 的子集或全集，不得多出对方体系的键（尤其是 2024 的 `fee` 不得出现 `"规费"`）。
- `check()`：`fee[总键] - Σ其余键`，总键在 2008 体系是 `"K"`，在后两套是 `"总造价"`。结果必须能等于 `Decimal("0.00")`。
- `jx-2008-2004`：沿用现有 2004 基价法与 `sjms_quota` 跨专业查阅；**费率必须用 2004 费用文件**。若 Task 4 证实没有独立的 2004 费率，本分支在缺费率时失败并说明原因，禁止继续调用 `load_rates()` 里的 2017 表把双体系差额藏进 K。
- `jx-2013-2017`：只查 Task 4 记录的 2017 定额表；含量关系仍是 `清单工程量 × 表-09含量`（`Decimal`），不编造含量。综合单价覆盖该清单项目已挂的全部定额行，不含规费、税金。再按 2017 费用定额程序汇总措施、其他、规费、税金（增值税）。安全文明施工费等不可竞争费不得纳入竞争性下浮（若本任务暂不下浮，也要在结果里能区分这些费项，避免以后被一把减掉）。
- `jx-2024-pending`：本任务只要求费用结构走 `分部分项／措施／其他／增值税／总造价`，`status="待核实"`，且 `fee` 无 `"规费"`。定额序列为空时：若项目已有表-09 定额行，不得用 2017 库重新解释这些编号；若无法在本套中取价，记 missing 并退出 1，不要用 2017 费率去补。完整的 2024 计算标准组价不在本任务范围。

- [ ] **Step 1: 写失败测试** `tests/test_fee_program.py`

```python
from decimal import Decimal
import pytest
from tools.model.project import BillItem, QuotaItem, Section, Unit, Project
from tools.engine.pricing import price_project
from tools.engine.system_registry import MixedSystemError

def _one_bill_project(system_id: str) -> Project:
    q = QuotaItem(no="1-1", name="示例", unit="m2", qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    b = BillItem(code="010101001001", name="平整场地", feature="土壤类别: 一、二类土", unit="m2", qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    b.quotas.append(q)
    return Project(name="t", units=[Unit(name="u", sections=[Section(name="s", bills=[b])])], system_id=system_id)

def test_2013_system_fee_keys_include_guifei_and_identity_closes():
    # 若 2017 库中无 "1-1"，本测试应改用 Task 4 记下的真实抽样编号，不得因此改用 tj2005。
    res = price_project(_one_bill_project("jx-2013-2017"), system_id="jx-2013-2017", profession="建筑工程")
    assert set(res.fee) >= {"分部分项", "措施", "其他", "规费", "税金", "总造价"}
    assert res.check() == Decimal("0.00")

def test_2024_fee_has_vat_and_no_guifei():
    res = price_project(_one_bill_project("jx-2024-pending"), system_id="jx-2024-pending", profession="建筑工程")
    assert "增值税" in res.fee
    assert "规费" not in res.fee
    assert res.status == "待核实"

def test_price_rejects_when_project_system_disagrees():
    p = _one_bill_project("jx-2008-2004")
    with pytest.raises((ValueError, MixedSystemError)):
        price_project(p, system_id="jx-2013-2017", profession="建筑工程")
```

同步修改 `tests/test_pricing.py`：所有 `price_project(...)` 改为关键字参数并显式 `system_id="jx-2008-2004"`；断言不再假设 2017 费率被 2004 引擎使用。

- [ ] **Step 2: 跑红。** 期望是签名不兼容或仍把 2017 费率打进 2008 路径，而不是测试本身断言错误。
- [ ] **Step 3: 实现分支。** `load_rates` 按 `fee_schedule` 分文件加载。查找定额按 `quota_series` 分库。费用程序放到 `fee_program.py`，避免在 `pricing.py` 里用一串 if 把三套公式缠在一起。
- [ ] **Step 4: 跑绿** `tests/test_fee_program.py tests/test_pricing.py`。再用 `建筑工程.xls` 分别以 `--system jx-2008-2004` 和 `--system jx-2013-2017` 各跑一次（若该样本的定额编号只属于其中一套，另一套应 missing／非 0 退出，这是正确行为，把现象写进提交说明，不要为了对上书面 K 而混库）。
- [ ] **Step 5: 出示 diff，确认后提交** `feat(engine): 按体系选定额库和费用程序，禁止 2004 定额搭 2017 费率`。

---

### Task 6: 清单规则纯函数（完整性、不可竞争费、15% 偏差、特征不符）

**Files:**
- Create: `tools/engine/bill_rules.py`
- Test: `tests/test_bill_rules.py`

**Interfaces:**

```python
from decimal import Decimal
from tools.model.project import BillItem, Project

REQUIRED_BILL_FIELDS = ("code", "name", "feature", "unit", "qty")

def missing_bill_fields(bill: BillItem) -> list[str]:
    """分部分项清单缺项目编码、名称、项目特征、计量单位、工程量之一即记下缺项。空字符串视为缺。"""

def non_competitive_fee_names(system_id: str) -> tuple[str, ...]:
    """
    jx-2008-2004 / jx-2013-2017: 含安全文明施工费（或安全生产措施费，名称以该套费用文件为准）、规费、税金。
    jx-2024-pending: 本 OCR 未见「规费」；含安全生产措施费（若费用文件尚未送达，先返回已见名称，并在文档注明未见项）。
    这些名称不得当作竞争性费用进入下浮。
    """

def qty_deviation_ratio(bill_qty: Decimal, actual_qty: Decimal) -> Decimal:
    """(实际量 - 清单量) / 清单量；清单量为 0 时 raise ValueError，不除零。"""

def should_adjust_unit_price(system_id: str, bill_qty: Decimal, actual_qty: Decimal) -> bool:
    """
    jx-2013-2017 / jx-2024-pending: 绝对偏差超过 15% 为 True（2024 将工程量偏差归入清单缺陷）。
    jx-2008-2004: 规范只写「合同约定幅度」，本函数在没有合同幅度参数时返回 False，不冒用 15%。
    """

def feature_mismatch(bill: BillItem, actual_feature: str) -> bool:
    """实际项目特征与清单特征去空白后不一致则为 True，表示须重定综合单价。不做模糊匹配。"""
```

本任务只提交纯函数和测试，不改组价公式，不做完整的过程计量产品。15% 的比较用 `Decimal`，阈值为 `Decimal("0.15")`。

- [ ] **Step 1: 写失败测试**，至少覆盖：缺「项目特征」被检出；2013 下偏差 16% 要调价、15% 整好不调；2008 同样 16% 在无合同幅度时不调；2024 的不可竞争费名称不含「规费」；特征多一个字即 mismatch。
- [ ] **Step 2: 跑红。**
- [ ] **Step 3: 实现上述纯函数。**
- [ ] **Step 4: 跑绿** `pytest tests/test_bill_rules.py -v`。
- [ ] **Step 5: 出示 diff，确认后提交** `feat(engine): 清单完整性与 15% 偏差等规则纯函数`。

---

### Task 7: 在正确体系内补单位系数，再核对书面合价

**Files:**
- Modify: `tools/engine/pricing.py`（或单独 `tools/engine/unit_factor.py`，若系数逻辑超过一个函数）
- Test: `tests/test_unit_factor.py`
- 只读样本：`samples/nas_工程样本/建筑工程.xls`（或仓库中对应的 xlsx）

**说明：** 现有对账差距（例如建筑工程样本引擎 K=182128.45，书面分部分项 258753.27）不能再先当成单纯计算错误。其中一部分来自 2004 引擎搭了 2017 取费，须在 Task 5 拆开之后，用**该样本实际所属体系**再对一次。单位为 `100m²`／`10m³` 这类，含量或工程量必须乘单位系数。附表-11 不得重复乘。

- [ ] **Step 1: 写测试：** 单位 `100m2`、清单量 `100`、含量 `1` 时，进入基价的工程量为 `1.00`（100÷100），不是 `100`。另写一条：同一系数不得在含量和单位两处各乘一次。
- [ ] **Step 2: 跑红。**
- [ ] **Step 3: 实现单位系数；对账时打印体系 id、分部分项、措施、其他、规费／税金或增值税、总造价、missing 清单。差距仍在则记录原因（缺措施、缺价差、缺定额），不得为了对平而改用另一套库。**
- [ ] **Step 4: 跑绿，并把对账数字写进提交说明。**
- [ ] **Step 5: 出示 diff，确认后提交** `fix(engine): 按定额单位系数计量并在所属体系内对账`。

---

### Task 8: CLI 按体系组价，并给出人能读懂的失败原因

**Files:**
- Modify: `tools/pricing_cli.py`
- Test: `tests/test_pricing_cli_gbq_import.py`（追加 price 用例）

**行为：**

```bash
python tools/pricing_cli.py import <输入> --out <工程.json> --system jx-2013-2017
python tools/pricing_cli.py price <工程.json> --system jx-2013-2017 --profession 建筑工程 --out <表-04.xlsx>
```

- 表-04 表头写明体系 id、清单标准、定额序列、费用文件、`status`。2024 必须出现「待核实」。
- 混用、缺体系、缺定额、恒等式不闭合：退出 1，标准错误输出写明原因，不写半套假报表冒充成功。
- 本任务仍只改 `tools/pricing_cli.py`，不并入 `tools/cli.py`。

- [ ] **Step 1: 写失败测试：** 对同一 JSON，`--system` 与 JSON 内 `system_id` 不一致时退出 1；2024 输出表含「待核实」。
- [ ] **Step 2: 跑红。**
- [ ] **Step 3: 实现。**
- [ ] **Step 4: 跑相关 CLI 测试及 `tests/test_fee_program.py`。**
- [ ] **Step 5: 出示 diff，确认后提交** `feat(cli): price 按 --system 组价并在混用时失败`。

---

## 本计划不做（单独立项）

- 按项目特征描述做 AI 辅助套定额（原 Task 4 改写后的位置）。可继续使用已提交的 NAS 配对作为知识库，但没有 Top1／Top3 门槛。
- 将 `pricing_cli.py` 并入 `tools/cli.py`（等计算服务彻底停手）。
- 2024 国家及行业工程量计算标准入库、江西新费用／消耗量定额接入、解密 2024 清单库。
- 完整的合同计量、过程结算、索赔与支付申请产品（Task 6 只落规则纯函数）。
- 预算结算报表套打、审核 13 路扩展。
- 通用／全套表格导出、加密 GBQ／GSP 解密。

## 推荐实施顺序

先 Task 1（入库已通的导入），再 Task 2–3（体系登记与绑定），再 Task 4（把 2017 库结构看清楚），再 Task 5（拆开混用并接通 2013＋2017，这是本计划的主攻），然后 Task 6–8（规则、单位系数、CLI）。不要在 Task 4 完成前用 tj2005 去顶 2013 组价。

## Self-Review

- 覆盖：分库分用、表-09 组合优先、2013＋2017 作为先接通的一套、2008 不再搭 2017 费率、2024 规则层且无规费、不可竞争费与 15% 偏差、单位系数在正确体系内对账、CLI 拒绝混用。
- 未覆盖且已显式移出：AI 套定额、正式 CLI 合并、2024 项目库、完整计量支付。
- 类型一致：`PricingSystem.system_id`、`Project.system_id`、`price_project(..., system_id=...)`、`PriceResult.system_id` 四处同名；2013 费用总键与 2024 费用总键都叫 `"总造价"`；2008 仍用 `"K"`。
- 原 Review Focus 中仍有效的：跳过分部小计、一条清单挂多定额、多编号块不可当单条、单位系数、空金额记 0。匹配率不再是 Review Focus。
