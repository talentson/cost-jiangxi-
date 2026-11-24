### Task 5: 清单落盘 `corpus.tsv`

**Files:**
- Create: `tools/qa/recon/write_manifest.py`
- Test: `tests/test_recon_write_manifest.py`

**Interfaces:**
- Consumes: `select` 的输出
- Produces:
  - `COLUMNS: tuple[str, ...]`（顺序固定，见 spec §4）：
    `book_id, path, sha256, family, profession_block, system_id, system_source, system_confidence, rows, t01_rows, t09_rows, t04_a, t04_total, priced, usable, exclude_reason`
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

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_write_manifest.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t5`
Expected: `ModuleNotFoundError: tools.qa.recon.write_manifest`

- [ ] **Step 3: 实现**

`csv.DictWriter(delimiter="\t", lineterminator="\n")`；缺列补空串；`Decimal` 用 `str()`；写入前不排序（排序由调用方负责，保证门禁可复现）。
注意 `rows` 列写 `len(book["rows"])`（scan_book 的 `rows` 是明细行 list，不是计数）；`t01_rows`/`t09_rows` 写整数。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_write_manifest.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t5`
Expected: 1 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
