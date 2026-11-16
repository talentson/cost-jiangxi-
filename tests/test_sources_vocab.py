# -*- coding: utf-8 -*-
"""sources 值域判据（C5）：语义字段不许被当成数值通道。

派工依据（Chief 2026-11-16）：加一条值域判据——`sources` 的 value 只许 ∈ {有源, 无源}，
出现数字或其它字符串即红。这条专治「语义字段被当数值通道」，常量扫描和总量门禁都抓不到它。

现场（比前七个编造点更隐蔽）：

```
tools/cli.py:549   "单价措施人工额": "0"                         ← 硬编码，从不读工程
calc_boq_poc.py:415 B1 = money((sources or {}).get("单价措施人工额", 0))
calc_boq_poc.py:411 缺源 = [k for k, v in (sources or {}).items() if v == "无源"]
```

后果链：B1 恒为 0 → 永不从 project_summary 读 → 缺源检测查 `v == "无源"` 而 B1 是字符串 `"0"`，
**永远命中不了** → `C=(A1+B1)×费率`、`I=(A1+A2+B1)×费率` 基数少一个真实存在的量
→ 夹具 total 58,919.68 是低估，不是「已验金额」。

它写的是 0，看起来最干净——所以必须有专门判据。
"""
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import total_gate as TG  # noqa: E402


def _payload(sources, **kw):
    p = {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "100.00", "source": "computed"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "100.00", "source": "computed"},
        ],
        "total": "100.00",
        "sources": sources,
        "缺证清单": [],
    }
    p.update(kw)
    return p


# ── 红：数值混入 sources ───────────────────────────────────
def test_numeric_value_in_sources_fails():
    """现场原形：`"单价措施人工额": "0"` 必须红。"""
    r = TG.check(_payload({"其他项目": "有源", "单价措施人工额": "0"}))
    assert r["verdict"] == "FAIL"
    c5 = [f for f in r["findings"] if f["code"].startswith("C5")]
    assert c5, r["findings"]
    assert "单价措施人工额" in c5[0]["msg"]


@pytest.mark.parametrize("bad", ["0", "12345.67", 0, 12345.67, "", "有源/无源", "部分有源"])
def test_any_non_vocab_value_fails(bad):
    r = TG.check(_payload({"其他项目": bad}))
    assert r["verdict"] == "FAIL", "%r 未被判红" % (bad,)
    assert any(f["code"] == "C5_SOURCES_VALUE_OUT_OF_VOCAB" for f in r["findings"])


def test_sources_not_dict_fails():
    r = TG.check(_payload(["有源", "无源"]))
    assert r["verdict"] == "FAIL"
    assert any(f["code"] == "C5_SOURCES_NOT_DICT" for f in r["findings"])


# ── 绿：合法值域 ──────────────────────────────────────────
def test_legal_vocab_passes():
    r = TG.check(_payload({"其他项目": "有源", "单价措施": "无源", "单价措施人工额": "无源"}))
    assert r["verdict"] == "PASS", r["findings"]


def test_no_sources_key_is_skipped():
    """没有 sources 字段的旧 payload 不判 C5（不能因为缺字段就红）。"""
    p = _payload({"其他项目": "有源"})
    del p["sources"]
    r = TG.check(p)
    assert r["verdict"] == "PASS", r["findings"]
    assert not [f for f in r["findings"] if f["code"].startswith("C5")]


def test_c5_reports_all_offenders_not_just_first():
    """一次列全，别让人改一个跑一次。"""
    r = TG.check(_payload({"a": "0", "b": "1", "c": "有源"}))
    off = [f for f in r["findings"] if f["code"] == "C5_SOURCES_VALUE_OUT_OF_VOCAB"]
    assert len(off) == 2
