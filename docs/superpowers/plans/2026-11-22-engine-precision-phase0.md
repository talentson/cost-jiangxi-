# 引擎精度 Phase 0（环境与对账基线）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不改 `pricing.py` 的前提下，产出可复现的环境报告、20 本 NAS 计价书对账语料清单、以及三层对账的基线指标。

**Architecture:** 新增 `tools/qa/recon/` 下 7 个只读模块：环境自检、表格读取适配器、语料扫描、版本选择、清单落盘、基线指标、Phase 0 门禁。`.xls` 用成熟库 `xlrd`，`.xlsx` 用 `openpyxl`；解析写成纯函数，CLI 只做薄封装。所有产物写 `out/qa/recon/`（不入库）。

**Tech Stack:** Python 3.13、openpyxl、xlrd、pytest、sqlite3（`mode=ro`）。

**Spec:** `docs/superpowers/specs/2026-11-22-engine-precision-design.md`（v3）

## Global Constraints

- 不改 `tools/engine/pricing.py`、`tools/cli.py`、`tools/web/*`、`tools/reports/*`；不写 `out/gld.sqlite`、`out/信息价/info_price.sqlite`；不解密 GBQ/GSP。
- sqlite 一律 `file:...?mode=ro` 只读打开。
- 测试命令统一 `PYTHONIOENCODING=utf-8`，`--basetemp` 用 `C:\Users\admin\AppData\Local\Temp\opencode\...`，不得用 `D:\dsh\pytest_tmp`。
- 未获用户逐文件确认不 commit；提交时逐文件 `git add`，禁止 `git add -A`。
- 口径：2017 一律「待核实」；2024 不出审定件；差异码只用 `CALIBER / MISSING / DATA / BUG`。
- 语料池为现有 251 本；**园林缺失如实写**，不假装覆盖。
- 不装依赖、不改环境；`env_check` 只检测与报告。

## Review Focus

1. **老式 `.xls`（OLE/BIFF、多页、合并单元格、字符串金额）**：期望不丢表、不把 `'355564.14'` 这种字符串金额当空。
2. **同工程多副本（最多 9 份、金额差 2–3 倍、日期只到月）**：期望版本规则可复现，不静默挑一份。
3. **一书多专业块（表-04 多个 `〖…工程部分〗`）**：期望按块记账，不把装饰费率套到土建。
4. **清单族表-09 只有综合单价/合价、没有单价拆分**：期望按「数量×单价」反算并标 `DATA`，不猜。
5. **空价/占位书（表-01 有行无价、表-08 全空）**：期望排除并给 `exclude_reason`，不当 0 参与对账。

## File Structure

```
tools/qa/recon/
  __init__.py
  env_check.py        环境与依赖检测；只报告不安装
  read_sheets.py      .xls→xlrd / .xlsx→openpyxl 的统一只读适配器
  scan_corpus.py      单本扫描：报表族、专业块、行数、金额、错误
  select_corpus.py    版本规则 + 专业配比 + 排除；输出 Selection
  write_manifest.py   corpus.tsv 落盘 + sha256 + 列定义
  baseline_metrics.py M1 定额覆盖 / M2 2017 覆盖 / M3 L1 comparable 基线
  phase0_gate.py      两跑一致 + 产物校验；退出码 0/1
tests/test_recon_*.py 对应测试（合成夹具为主，真实书用 skipif）
```

---

### Task 1: 环境自检（只报告，不安装）

**Files:**
- Create: `tools/qa/recon/__init__.py`（空）
- Create: `tools/qa/recon/env_check.py`
- Test: `tests/test_recon_env_check.py`

**Interfaces:**
- Consumes: 无
- Produces:
  - `check(env: dict[str, str] | None = None) -> dict`
    返回 `{"python": str, "utf8": bool, "deps": {name: {"found": bool, "import_ok": bool, "error": str}}, "basetemp": {"path": str, "writable": bool}, "blocking": list[str], "warnings": list[str]}`
  - `main(argv: list[str] | None = None) -> int`：`--json PATH` 写 JSON；有 blocking 返回 1，否则 0。

- [ ] **Step 1: 写失败测试**

```python
def test_utf8_detected_from_env():
    from tools.qa.recon.env_check import check
    assert check({"PYTHONIOENCODING": "utf-8"})["utf8"] is True
    assert check({"PYTHONIOENCODING": "gbk"})["utf8"] is False
    assert check({})["utf8"] is False

def test_deps_report_import_not_just_spec():
    from tools.qa.recon.env_check import check
    deps = check({})["deps"]
    assert deps["openpyxl"]["import_ok"] is True
    assert deps["xlrd"]["import_ok"] is True
    # onnxruntime 可能 find_spec 成功但 import 失败：必须按 import 结果记
    assert "import_ok" in deps["onnxruntime"]

def test_blocking_only_for_utf8_or_basetemp():
    from tools.qa.recon.env_check import check
    assert "PYTHONIOENCODING" in " ".join(check({})["blocking"])
```

- [ ] **Step 2: 跑红**

Run: `python -m pytest tests/test_recon_env_check.py -q --basetemp=<tmp>`
Expected: `ModuleNotFoundError: tools.qa.recon.env_check`

- [ ] **Step 3: 实现**

`env_check.py`：`importlib.import_module` 逐个试依赖（捕获异常记 `error`）；`PYTHONIOENCODING` 归一为小写含 `utf-8`/`utf8` 才算 True；`basetemp` 用 `tempfile.gettempdir()` 做写文件探测；`blocking` 只放 `PYTHONIOENCODING` 与 basetemp 不可写，缺依赖放 `warnings`。

- [ ] **Step 4: 跑绿**

Run: `python -m pytest tests/test_recon_env_check.py -q --basetemp=<tmp>`
Expected: 3 passed

- [ ] **Step 5: 提交点（待用户逐文件确认，未确认不执行）**

```bash
git add tools/qa/recon/__init__.py tools/qa/recon/env_check.py tests/test_recon_env_check.py
git commit -m "test(recon): 环境自检只报告不安装"
```

---

### Task 2: 统一表格读取适配器（用成熟库）

**Files:**
- Create: `tools/qa/recon/read_sheets.py`
- Test: `tests/test_recon_read_sheets.py`

**Interfaces:**
- Consumes: `tools.import_.gbq_xls`（仅用于对照，不替换产品路径）
- Produces:
  - `read_sheets(path: str) -> list[dict]`，每项 `{"name": str, "rows": list[list[object]]}`
  - `cell_text(v) -> str`、`cell_num(v) -> Decimal | None`（字符串金额如 `'355564.14'` 要能转）
  - `.xls` 走 `xlrd.open_workbook(..., on_demand=True)`；`.xlsx` 走 `openpyxl.load_workbook(..., data_only=True, read_only=True)`

- [ ] **Step 1: 写失败测试**

```python
def test_string_amount_is_parsed():
    from tools.qa.recon.read_sheets import cell_num
    assert cell_num("355564.14") == Decimal("355564.14")
    assert cell_num("1,234.50") == Decimal("1234.50")
    assert cell_num("") is None
    assert cell_num("—") is None

def test_anchor_xls_reads_same_sheets_as_gbq_xls():
    from tools.qa.recon.read_sheets import read_sheets
    from tools.import_ import gbq_xls
    p = "samples/nas_工程样本/建筑工程.xls"
    if not os.path.exists(p):
        pytest.skip("缺锚书")
    ours = {s["name"] for s in read_sheets(p)}
    theirs = {s["name"] for s in gbq_xls.read_workbook(p)["sheets"]}
    assert ours == theirs
    # 表-04 投标报价合计必须是 355564.14
    t04 = next(s for s in read_sheets(p) if s["name"].startswith("表-04"))
    nums = [cell_num(v) for row in t04["rows"] for v in row]
    assert Decimal("355564.14") in nums
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：按扩展名分派；xlrd 的 cell 用 `ctype` 判断（文本/数字/日期），日期转 ISO；openpyxl 直接取值。
- [ ] **Step 4: 跑绿** → 2 passed
- [ ] **Step 5: 提交点**（同上，待确认）

---

### Task 3: 语料扫描（报表族、专业块、行数、金额）

**Files:**
- Create: `tools/qa/recon/scan_corpus.py`
- Test: `tests/test_recon_scan_corpus.py`

**Interfaces:**
- Consumes: `read_sheets.read_sheets`、`read_sheets.cell_num`
- Produces:
  - `classify(sheet_names: list[str]) -> str` → `"取费表族" | "清单族" | "其他"`
  - `scan_book(path: str) -> dict`，字段：
    `path, family, blocks, t01_rows, t09_rows, rows, t04_a, t04_total, priced, errors, warnings`
    - `blocks: list[dict]`，每块 `{"name": str, "a": Decimal|None, "total": Decimal|None}`
    - `rows: list[dict]`，每条 `{"code": str, "unit": str, "qty": Decimal|None, "price": Decimal|None, "amount": Decimal|None}`
  - `scan_dir(root: str) -> list[dict]`
- Test fixture helper `tests/_recon_fixtures.py::make_xlsx(tmp_path, name, rows_by_sheet)` 供 Task 3/7 共用，避免复制。

- [ ] **Step 1: 写失败测试**（合成 xlsx，不依赖真实书）

```python
from tests._recon_fixtures import make_xlsx

def test_classify_two_families():
    from tools.qa.recon.scan_corpus import classify
    assert classify(["表-08 分部分项", "表-09 综合单价分析"]) == "清单族"
    assert classify(["(3)工程预（结）算表", "(1)工程造价取费表"]) == "取费表族"
    assert classify(["Sheet1"]) == "其他"

def test_scan_blocks_and_amounts(tmp_path):
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "a.xlsx", {
        "(3)工程预（结）算表": [["序","定额","项目名称","单位","数量","单价","工资","总价","工资"],
                              ["1","A1-1","人工平整场地","100m2","38.406","238.53","238.53","9160.98","9160.98"]],
        "(1)工程造价取费表": [["一","直接工程费","","","2508038.13"],["六","总造价","","","3000000.00"]],
    })
    b = scan_book(p)
    assert b["family"] == "取费表族"
    assert b["t01_rows"] == 1
    assert b["t04_a"] == Decimal("2508038.13")
    assert b["t04_total"] == Decimal("3000000.00")
    assert b["rows"][0]["code"] == "A1-1"

def test_empty_price_book_is_not_priced(tmp_path):
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "b.xlsx", {"(3)工程预（结）算表": [["1","A1-1","x","m2","1","","","",""]]})
    assert scan_book(p)["priced"] == 0
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：`classify` 按表名前缀；`scan_book` 先读表，找表-01/表-09/表-04。
  **清单族 `rows` 必须来自表-09 定额行**（专用 `_parse_t09`：定额号、定额单位、数量、人材机单价/合价；L1 金额=人工+材料+机械，不含管理费利润），
  取费表族取表-01；`priced` 只数「有数量且有金额」的定额行；异常收进 `errors` 不抛。
  多专业块：`t04_a` 有块时为各块 A 之和，`t04_total` 只认全局标记（总造价/投标报价合计/总计/工程造价合计），
  块内「造价合计」不得冒充全局；无全局时若各块合计齐全则求和，否则 None + warning。
  表-09 的「只有综合单价、没有单价拆分」的反算留 Phase 1；Phase 0 只解析有单价/合价拆分的行。
- [ ] **Step 4: 跑绿** → 3 passed
- [ ] **Step 5: 提交点**（待确认）

---

### Task 4: 版本选择与 20 本筛选

**Files:**
- Create: `tools/qa/recon/select_corpus.py`
- Test: `tests/test_recon_select_corpus.py`

**Interfaces:**
- Consumes: `scan_book` 的 dict（至少 `path, name, family, t01_rows, t09_rows, rows, priced, t04_total, blocks, errors, mtime, size, compile_date`）
- Produces:
  - `version_key(mtime: float, size: int, compile_date: str | None) -> tuple`
    排序键：`(compile_date or "", mtime, size)`，取最大
  - `select(books: list[dict], limit: int = 20) -> list[dict]`，每个选中项追加
    `book_id, sha256, superseded, exclude_reason`
  - 规则：先排除 `priced==0` / `errors` 非空 / 无 t04_total；再按「工程名（去扩展名与副本后缀）」分组取 `version_key` 最大；组内其余进 `superseded`；最后按专业关键字（建筑/装饰/安装/市政）轮转取满 20。

- [ ] **Step 1: 写失败测试**

```python
def test_version_key_prefers_latest_date_then_mtime_then_size():
    from tools.qa.recon.select_corpus import version_key
    assert version_key(1, 10, "2020-05") > version_key(9, 99, "2020-04")
    assert version_key(9, 10, "2020-05") > version_key(1, 99, "2020-05")
    assert version_key(1, 99, "2020-05") > version_key(1, 10, "2020-05")

def test_select_excludes_unpriced_and_keeps_superseded():
    from tools.qa.recon.select_corpus import select
    books = [
        {"path": "a.xlsx", "name": "A", "family": "取费表族", "priced": 5, "t04_total": "100", "mtime": 1, "size": 10, "compile_date": "2020-05", "errors": []},
        {"path": "a2.xlsx", "name": "A", "family": "取费表族", "priced": 5, "t04_total": "200", "mtime": 9, "size": 20, "compile_date": "2020-05", "errors": []},
        {"path": "empty.xlsx", "name": "E", "family": "清单族", "priced": 0, "t04_total": None, "mtime": 1, "size": 1, "compile_date": None, "errors": []},
    ]
    got = select(books, limit=10)
    assert [x["path"] for x in got] == ["a2.xlsx"]
    assert got[0]["superseded"] == ["a.xlsx"]
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：sha256 用 `hashlib` 流式读；工程名去 `_xxxxxxxx` 副本后缀与 `.xlsx`；专业按文件名关键字分组轮转。
- [ ] **Step 4: 跑绿** → 2 passed
- [ ] **Step 5: 提交点**（待确认）

---

### Task 5: 清单落盘 `corpus.tsv`

**Files:**
- Create: `tools/qa/recon/write_manifest.py`
- Test: `tests/test_recon_write_manifest.py`

**Interfaces:**
- Consumes: `select` 的输出
- Produces:
  - `COLUMNS: tuple[str, ...]`（顺序固定，见 spec §4）
  - `write_tsv(rows: list[dict], path: str) -> int`：UTF-8 无 BOM、`\t` 分隔、表头第一行；返回行数
  - `read_tsv(path: str) -> list[dict]`：测试与门禁复用

- [ ] **Step 1: 写失败测试**

```python
def test_roundtrip_keeps_columns_and_utf8(tmp_path):
    from tools.qa.recon.write_manifest import COLUMNS, write_tsv, read_tsv
    rows = [{c: ("值" if c == "family" else "1") for c in COLUMNS}]
    p = tmp_path / "corpus.tsv"
    assert write_tsv(rows, str(p)) == 1
    raw = p.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert read_tsv(str(p))[0]["family"] == "值"
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：`csv.DictWriter(delimiter="\t", lineterminator="\n")`；缺列补空串。
- [ ] **Step 4: 跑绿** → 1 passed
- [ ] **Step 5: 提交点**（待确认）

---

### Task 6: 基线指标 M1/M2/M3（只读库）

**Files:**
- Create: `tools/qa/recon/baseline_metrics.py`
- Test: `tests/test_recon_baseline_metrics.py`

**Interfaces:**
- Consumes: `scan_book` 的 `rows`；`out/sjms_quota.sqlite`、`out/gld_derived.sqlite`（`mode=ro`）
- Produces:
  - `coverage(codes: list[str], quota_db: str) -> dict` → `{"total": int, "hit": int, "miss": int, "by_lib": dict}`
  - `official_2017(derived_db: str) -> dict` → `{"total": int, "parse_ok": int, "verified": int}`
  - `l1_baseline(rows: list[dict], quota_db: str) -> dict` → `{"total": int, "comparable": int, "hit": int, "miss": int, "diff": int, "rate": str}`
  - `run(books: list[dict], quota_db: str, derived_db: str) -> dict` → `{"m1": ..., "m2": ..., "m3": ...}`

- [ ] **Step 1: 写失败测试**（临时 sqlite，不碰真实库）

```python
def test_coverage_counts_hit_and_miss(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import coverage
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?)", [("tj2005","A1-1","238.53","100"),("tj2005","A1-2","10","1")])
    con.commit(); con.close()
    got = coverage(["A1-1", "A1-9"], str(db))
    assert got == {"total": 2, "hit": 1, "miss": 1, "by_lib": {"tj2005": 1}}
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：`mode=ro` 打开；编号除「换」后缀；`l1_baseline` 的 comparable 判定按 spec §5.4（唯一命中、单位一致、数量>0、无换算）。
- [ ] **Step 4: 跑绿** → 1 passed
- [ ] **Step 5: 提交点**（待确认）

---

### Task 7: Phase 0 门禁（两跑一致）

**Files:**
- Create: `tools/qa/recon/phase0_gate.py`
- Test: `tests/test_recon_phase0_gate.py`

**Interfaces:**
- Consumes: `scan_dir`、`select`、`write_tsv`、`run`
- Produces:
  - `run_once(corpus_root: str, out_dir: str, quota_db: str, derived_db: str) -> dict`：扫描→筛选→落盘→指标；写 `corpus.tsv`、`metrics.json`
  - `main(argv=None) -> int`：跑两次到两个临时目录，逐文件比对；`PHASE0_GATE=PASS` 退出 0，否则 FAIL 退出 1
  - `--corpus DIR --out DIR --quota-db PATH --derived-db PATH`

- [ ] **Step 1: 写失败测试**

```python
import sqlite3
from tests._recon_fixtures import make_xlsx

def test_two_runs_are_byte_identical(tmp_path):
    from tools.qa.recon.phase0_gate import run_once
    root = tmp_path / "corpus"; root.mkdir()
    make_xlsx(root, "a.xlsx", {
        "(3)工程预（结）算表": [["1","A1-1","x","m2","1","238.53","","238.53",""]],
        "(1)工程造价取费表": [["一","直接工程费","","","238.53"],["六","总造价","","","300.00"]],
    })
    qdb = tmp_path / "q.sqlite"
    con = sqlite3.connect(qdb)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values('tj2005','A1-1','238.53','1')")
    con.commit(); con.close()
    a = run_once(str(root), str(tmp_path / "a"), str(qdb), str(qdb))
    b = run_once(str(root), str(tmp_path / "b"), str(qdb), str(qdb))
    assert (tmp_path / "a" / "corpus.tsv").read_bytes() == (tmp_path / "b" / "corpus.tsv").read_bytes()
    assert a == b
```

> 派生库缺 `official_quota_2017` 表时，`official_2017` 必须返回 0/0/0，不得抛错（测试用同一临时库覆盖此情况）。

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：输出中不得含时间戳/绝对临时路径；`run_once` 返回的 dict 只放排序后的计数与 sha256。
- [ ] **Step 4: 跑绿** → 1 passed
- [ ] **Step 5: 提交点**（待确认）

---

### Task 8: 基线报告与缺口台账

**Files:**
- Create: `tools/qa/recon/report.py`
- Test: `tests/test_recon_report.py`
- Output: `out/qa/recon/baseline_20261122.md`

**Interfaces:**
- Consumes: `metrics.json`、`corpus.tsv`
- Produces:
  - `render(metrics: dict, manifest: list[dict]) -> str`：必须含五节
    `## 环境`、`## 语料`、`## M1 定额覆盖`、`## M2 2017 覆盖`、`## M3 L1 基线`
    以及 `## 缺口与下一步`（每条含责任方）
  - `main(argv=None) -> int`

- [ ] **Step 1: 写失败测试**

```python
def test_report_has_required_sections():
    from tools.qa.recon.report import render
    txt = render({"env": {}, "m1": {}, "m2": {}, "m3": {}}, [])
    for h in ("## 环境", "## 语料", "## M1 定额覆盖", "## M2 2017 覆盖", "## M3 L1 基线", "## 缺口与下一步"):
        assert h in txt
```

- [ ] **Step 2: 跑红** → `ModuleNotFoundError`
- [ ] **Step 3: 实现**：纯字符串拼装；数字为空写「未取到」，不写 0。
- [ ] **Step 4: 跑绿** → 1 passed
- [ ] **Step 5: 跑真实 Phase 0**

Run: `PYTHONIOENCODING=utf-8 python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon`
Expected: `PHASE0_GATE=PASS`；`out/qa/recon/corpus.tsv` 20 行；`baseline_20261122.md` 六节齐全。

- [ ] **Step 6: 提交点**（待确认）

---

## Self-Review

- **Spec coverage**：Phase 0 覆盖 spec §4（语料/版本/体系字段）、§5.4（comparable 定义的口径）、
  §7 M1/M2/M3/M4（M4 由 Task 1）、§12 事实校正（两族、多块、字符串金额）。
  Phase 1–3 的 L1/L2/L3 对账器、2017 带价书搜寻、2024 口径、报告与门禁**不在本计划**，
  按用户要求「分阶段复盘后更新计划」另立计划。
- **Step scan**：每步一个动作；测试给断言不给实现；代码步给签名与关键值。
- **Type consistency**：`scan_book` 的 dict 字段与 `select`/`write_manifest`/`baseline_metrics`
  一致使用 `path/family/priced/t04_total/errors/mtime/size/compile_date`。
- **Review Focus**：5 类输入分别由 Task 2（字符串金额/老 xls）、Task 3（空价/多块）、
  Task 4（多副本）、Task 6（表-09 反算留到 Phase 1，本阶段只解析有单价拆分的定额行并数 comparable）覆盖；
  表-09「只有综合单价、没有单价拆分」的反算测试放在 Phase 1 计划。
- **Proportion**：本计划只描述接口与断言，未写实现体；长度约为 spec 的一半。
