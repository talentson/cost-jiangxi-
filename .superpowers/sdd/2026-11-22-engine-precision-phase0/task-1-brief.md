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
    assert check({"PYTHONIOENCODING": ""})["utf8"] is False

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

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
