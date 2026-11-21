# -*- coding: utf-8 -*-
from __future__ import annotations

import pytest

from tools.engine.system_registry import (
    MixedSystemError,
    UnknownSystemError,
    get_system,
    require_system,
    system_id_from_caliber,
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


def test_caliber_maps_uniquely_or_stays_empty():
    assert system_id_from_caliber("GB50500-2013") == "jx-2013-2017"
    assert system_id_from_caliber("GBT50500-2024") == "jx-2024-pending"
    assert system_id_from_caliber("GB50500-2008") == "jx-2008-2004"
    assert system_id_from_caliber(None) is None
    assert system_id_from_caliber("2013/2024 混用") is None
