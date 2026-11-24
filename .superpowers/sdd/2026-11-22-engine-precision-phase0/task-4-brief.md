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
  - 规则：先排除 `priced==0` / `errors` 非空 / 无 `t04_total`；再按「工程名（去扩展名与副本后缀）」分组取 `version_key` 最大；组内其余进 `superseded`；最后按专业关键字（建筑/装饰/安装/市政）轮转取满 `limit`。
  - **可用书不足 `limit` 时返回实际数量，不抛错**；每本被排除的书必须有 `exclude_reason`。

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

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_select_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4`
Expected: `ModuleNotFoundError: tools.qa.recon.select_corpus`

- [ ] **Step 3: 实现**

`sha256` 用 `hashlib` 流式读；工程名去掉 `_xxxxxxxx` 副本后缀与 `.xlsx/.xls`；专业按文件名关键字（建筑/装饰/安装/市政）分组，按组轮转取，组内按 `version_key` 降序；没有专业关键字的归「其他」，最后补足。
`book_id` = 工程名 + 短 sha（8 位），保证稳定可复现。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_select_corpus.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t4`
Expected: 2 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
