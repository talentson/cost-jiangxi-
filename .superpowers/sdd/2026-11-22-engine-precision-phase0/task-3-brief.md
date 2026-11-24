### Task 3: 语料扫描（报表族、专业块、行数、金额）

**Files:**
- Create: `tools/qa/recon/scan_corpus.py`
- Create: `tests/_recon_fixtures.py`（`make_xlsx`，Task 7 复用）
- Test: `tests/test_recon_scan_corpus.py`

**Interfaces:**
- Consumes: `read_sheets.read_sheets_with_reader`（返回 `(sheets, reader)`，用于记录 R7 的 `reader`）、`read_sheets.cell_num`
- Produces:
  - `classify(sheet_names: list[str]) -> str` → `"取费表族" | "清单族" | "其他"`
  - `scan_book(path: str) -> dict`，字段：
    `path, family, blocks, t01_rows, t09_rows, rows, t04_a, t04_total, priced, errors, warnings, reader`
    - `blocks: list[dict]`，每块 `{"name": str, "a": Decimal|None, "total": Decimal|None}`
    - `rows: list[dict]`，每条 `{"code": str, "unit": str, "qty": Decimal|None, "price": Decimal|None, "amount": Decimal|None}`
  - `scan_dir(root: str) -> list[dict]`

- [ ] **Step 1: 写失败测试**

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

def test_unreadable_book_records_error_and_does_not_raise(tmp_path, monkeypatch):
    import tools.qa.recon.scan_corpus as sc
    monkeypatch.setattr(sc, "read_sheets_with_reader",
                        lambda p: (_ for _ in ()).throw(ValueError("boom")))
    b = sc.scan_book(str(tmp_path / "missing.xlsx"))
    assert b["rows"] == []
    assert b["family"] == "其他"
    assert b["errors"]
```

`tests/_recon_fixtures.py` 的 `make_xlsx(tmp_path, name, rows_by_sheet)`：用 openpyxl 建工作簿，逐表 append 行，返回 `str(path)`；不写任何业务逻辑。

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3`
Expected: `ModuleNotFoundError: tools.qa.recon.scan_corpus`

- [ ] **Step 3: 实现**

`classify` 按表名前缀：含 `表-08` 且含 `表-09` → 清单族；含 `(3)` 或 `工程预（结）算表` → 取费表族；否则其他。
`scan_book`：读表；找表-01（取费表族）、表-09（清单族）、表-04；金额取每行最后一个可转数值；`priced` 只数「有数量且有金额」的定额行；异常收进 `errors` 不抛；记录 `reader`（`xlrd`/`openpyxl`/`gbq_xls`）。
**必须**用 `try/except Exception` 包住 `read_sheets_with_reader`：文件不可读时返回 `errors=[...]`、`rows=[]`、`family="其他"`，不得让 `scan_dir` 崩（Task 2 已改为双读器失败即抛）。
多专业块：表-04 里 `〖…工程部分〗` 开一块，块内「直接工程费/分部分项」→ `a`，「造价合计/总造价/投标报价合计」→ `total`。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_scan_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t3`
Expected: 3 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
