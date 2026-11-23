# -*- coding: utf-8 -*-
"""生产表门禁：脏名/碎片必须被挡，真实条目必须通过。"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bq", str(ROOT / "tools" / "engine" / "build_quota_book.py"))
bq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bq)


def test_rejects_noise_and_fragments():
    assert not bq.ok(("市政", "一、二类土 ≤2m", "100m3", "", "33"))      # 无领域主体
    assert not bq.ok(("市政", "呺Q胳園", "m3", "", "12"))                 # 乱码
    assert not bq.ok(("市政", "定额编", "", "", "12"))                    # 太短
    assert not bq.ok(("", "人工挖一般土方 一、二类土", "m3", "", ""))          # 来源全缺


def test_accepts_real_items():
    assert bq.ok(("市政", "人工挖一般土方 一、二类土", "100m3", "一", "33"))
    assert bq.ok(("房建2004", "砖基础 M10水泥砂浆", "10m3", "", "12"))
    assert bq.ok(("安装2004", "配电箱安装 落地式", "台", "", "5"))


def test_daily_check_metrics_shape(tmp_path):
    """巡检脚本能取到口径字段（库存在时）。"""
    import importlib.util as iu
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    if not (root / "out" / "sjms_quota.sqlite").is_file():
        import pytest
        pytest.skip("缺库")
    spec = iu.spec_from_file_location("dc", str(root / "tools" / "engine" / "daily_check.py"))
    dc = iu.module_from_spec(spec)
    spec.loader.exec_module(dc)
    m = dc.metrics()
    for k in ("production", "priced", "price_ratio", "consum_full", "priceable"):
        assert k in m
    assert 0 < m["price_ratio"] <= 1
