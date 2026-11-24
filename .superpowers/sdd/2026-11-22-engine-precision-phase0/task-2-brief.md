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

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_read_sheets.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2`
Expected: `ModuleNotFoundError: tools.qa.recon.read_sheets`

- [ ] **Step 3: 实现**

按扩展名分派：`.xls` 用 xlrd（`ctype` 判断文本/数字/日期，日期转 ISO），`.xlsx/.xlsm` 用 openpyxl（`data_only=True, read_only=True`）。若 xlrd 抛异常且文件是 GBQ 老格式，回落到 `tools.import_.gbq_xls.read_workbook`，并把返回结构适配成同一个 `list[dict]`。
`cell_num` 先 `str` 去空白/逗号，`""`、`—`、`-`、`--`、`/`、`无` 返回 None，`Decimal` 解析失败返回 None。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_read_sheets.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t2`
Expected: 2 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
