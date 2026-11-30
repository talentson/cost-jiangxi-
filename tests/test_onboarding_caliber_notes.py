# -*- coding: utf-8 -*-
"""T-20261130-007：首屏 onboarding 四行口径全部锁死。

2013/2017 一律「待核实」，不得写成「可用 / 审定」；2024 标注「不出审定件」；
2017 单价标注未复算（SRC_COPIED）；无价材料「待询价，不进合计」。
"""
from fastapi.testclient import TestClient

from tools.web.app import app


def _notes():
    r = TestClient(app).get("/api/onboarding")
    assert r.status_code == 200, r.text
    notes = r.json()["caliber_notes"]
    assert isinstance(notes, list), notes
    return notes


def test_onboarding_caliber_notes_has_four_distinct_lines():
    notes = _notes()
    assert len(notes) == 4, notes
    assert len(set(notes)) == 4, notes


def test_onboarding_2013_2017_caliber_is_pending_verification():
    note = next(n for n in _notes() if "2013" in n and "2017" in n)
    assert "待核实" in note, note
    assert "可用" not in note, note
    assert "审定" not in note, note


def test_onboarding_2024_caliber_is_pending_and_not_audited():
    note = next(n for n in _notes() if "2024" in n)
    assert "待核实" in note, note
    assert "不出审定件" in note, note
    assert "可用" not in note, note


def test_onboarding_2017_unit_price_line_is_src_copied():
    note = next(n for n in _notes() if "2017" in n and "2013" not in n)
    assert "未复算" in note, note
    assert "SRC_COPIED" in note, note
    assert "已复算" not in note, note


def test_onboarding_no_price_material_line_stays_pending_inquiry():
    note = next(n for n in _notes() if "无价" in n)
    assert "待询价" in note, note
    assert "不进合计" in note, note
