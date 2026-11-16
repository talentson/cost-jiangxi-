# -*- coding: utf-8 -*-
"""impact 判据 + 「编辑差额与送审−审定不可互校」的验收用例。

派工依据（Chief 2026-11-16 W3）：
  ① `impact` 进 W3 矩阵：新增日志必须带 `impact` 或显式 `unrecorded`；旧日志标 `legacy` 放行但计清单。
  ② 把「编辑差额与送审−审定不可互校」写成一条用例——今天同一个口径坑出现两次，值得一条专门的反例。

判据实现：tools/qa/impact_gate.py
"""
import json
import os
import sqlite3
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))

import impact_gate as IG  # noqa: E402
import total_gate as TG   # noqa: E402


# ── impact 字段规格 ───────────────────────────────────────
def _imp(**kw):
    base = {
        "scope": "boq_item", "code": "040203006001",
        "before": {"unit_price": "100.00", "amount": "1000.00"},
        "after": {"unit_price": "110.00", "amount": "1100.00"},
        "delta_amount": "100.00",
        "basis": "ref_price/ref_amount（现值列，未重算）",
        "source": "recorded",
    }
    base.update(kw)
    return base


def test_complete_impact_passes():
    assert IG.check_impact(_imp()) == []


@pytest.mark.parametrize("bad,code", [
    ({"source": "estimated"}, "I1_BAD_SOURCE"),
    ({"basis": ""}, "I2_NO_BASIS"),
    ({"delta_amount": None}, "I5_RECORDED_NO_DELTA"),
    ({"delta_amount": "99.00"}, "I6_DELTA_MISMATCH"),
    ({"scope": ""}, "I3_MISSING_FIELD"),
])
def test_field_errors_are_caught(bad, code):
    out = IG.check_impact(_imp(**bad))
    assert any(f["code"] == code for f in out), out


def test_delta_must_equal_after_minus_before():
    """不读自报：delta_amount 必须等于 after−before（±0.01）。"""
    ok = IG.check_impact(_imp(delta_amount="100.00"))
    assert ok == []
    # 自报写对、但两侧金额与该 delta 不符 → 抓
    bad = IG.check_impact(_imp(after={"unit_price": "110.00", "amount": "1200.00"}))
    assert any(f["code"] == "I6_DELTA_MISMATCH" for f in bad), bad


def test_unrecorded_must_not_carry_delta():
    """unrecorded 表示「记不到」，给数字就是推定值冒充记录值。"""
    assert IG.check_impact(_imp(source="unrecorded", delta_amount=None)) == []
    out = IG.check_impact(_imp(source="unrecorded", delta_amount="100.00"))
    assert any(f["code"] == "I8_UNRECORDED_HAS_DELTA" for f in out), out


def test_impact_not_dict_is_caught():
    assert any(f["code"] == "I0_NOT_DICT" for f in IG.check_impact(["x"]))


# ── 新日志必须有 impact，旧日志 legacy 放行 ─────────────────
def _mkdb(path, logs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("create table operation_log("
                "id integer primary key, ts text, action text, target text, "
                "payload text, result text, operator text)")
    for i, (ts, action, payload) in enumerate(logs, 1):
        con.execute("insert into operation_log values(?,?,?,?,?,?,?)",
                    (i, ts, action, "t", json.dumps(payload, ensure_ascii=False), "ok", "admin"))
    con.commit()
    con.close()


def test_new_log_without_impact_fails_against_baseline(tmp_path, monkeypatch):
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"baseline_ts": "2026-11-16 08:00:00"}), encoding="utf-8")
    monkeypatch.setattr(IG, "BASELINE", str(base))
    db = str(tmp_path / "proj" / "project.db")
    _mkdb(db, [("2026-11-16 09:00:00", "set-composition", {"composition": []})])
    r = IG.scan([str(tmp_path)])
    assert r["fails"], "基线之后缺 impact 未被抓"
    assert r["fails"][0]["code"] == "I9_NO_IMPACT"


def test_old_log_without_impact_is_legacy_not_fail(tmp_path, monkeypatch):
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"baseline_ts": "2026-11-16 08:00:00"}), encoding="utf-8")
    monkeypatch.setattr(IG, "BASELINE", str(base))
    db = str(tmp_path / "proj" / "project.db")
    _mkdb(db, [("2026-11-16 07:00:00", "apply-conv", {"rule_uid": "x"})])
    r = IG.scan([str(tmp_path)])
    assert not r["fails"], r["fails"]
    assert len(r["legacy"]) == 1, "旧日志应计入 legacy 清单（放行但计数）"


# ── 编辑差额 与 送审−审定 不可互校 ─────────────────────────
def edit_audit_comparable(edit_delta_sum, send_total, checked_total):
    """判定两个口径的数字能不能直接相等比较。

    「结算汇总的差」是 送审−审定，里面含 0.945 下浮与措施/规费/税金的差；
    编辑差额之和对应的是「编辑后总造价 − 编辑前总造价」。
    测试在 D4 上已栽过同一个坑：Σ五项 5,992,251.43 ≠ 总造价 5,662,677.60，
    差 329,573.83 正好是下浮额。所以这里**永远返回不可互校**，只给出差与原因。
    """
    d1 = TG.D(edit_delta_sum)
    d2 = TG.D(send_total) - TG.D(checked_total)
    return {
        "comparable": False,
        "编辑差额之和": str(d1),
        "送审−审定": str(d2),
        "差": str(d1 - d2),
        "原因": "两个口径不同：编辑差额＝后−前总造价；送审−审定含 0.945 下浮与措施/规费/税金",
    }


def test_edit_delta_and_audit_diff_are_not_comparable():
    v = edit_audit_comparable("1000.00", "10021.00", "7184.97")
    assert v["comparable"] is False
    assert v["送审−审定"] == "2836.03"
    # 即使两个数「碰巧相等」也不许据此判通过
    same = edit_audit_comparable("1000.00", "2000.00", "1000.00")
    assert same["comparable"] is False, "碰巧相等也不能当可比"


def test_correct_counterpart_is_edit_before_after():
    """可互校的是同一对象的「编辑后总造价 − 编辑前总造价」，这里只固定语义并给出算式。"""
    before, after = TG.D("1000.00"), TG.D("1100.00")
    parts = [TG.D("60.00"), TG.D("40.00")]      # 两条 impact 的 delta_amount
    assert abs(sum(parts, TG.Decimal("0")) - (after - before)) <= TG.Decimal("0.01")


# ── Z0：Δ=0 但没理由 → 可疑（Chief 采纳文书提议，replay-* 开口子）────
def test_zero_delta_without_reason_is_suspicious():
    """历史行 #4 的形状：撤销换算后 before == after == 11,827.06，Δ=0。

    `delta == after − before` 在两边相等时**恒成立**，所以只验自洽的判据会放行它。
    这条要求：Δ=0 且不是 replay-* 时，必须有 reason_code 说明为什么没变。
    """
    imp = _imp(before={"unit_price": "5552.61", "amount": "11827.06"},
               after={"unit_price": "5552.61", "amount": "11827.06"},
               delta_amount="0.00")
    out = IG.check_impact(imp, action="revoke-conv")
    assert any(f["code"] == "Z0_ZERO_DELTA_NO_REASON" for f in out), out


def test_zero_delta_replay_is_exempt():
    """replay-* 的 Δ=0 是正确语义（同参数重放），不判可疑。"""
    imp = _imp(before={"amount": "100.00"}, after={"amount": "100.00"}, delta_amount="0.00")
    out = IG.check_impact(imp, action="replay-conv")
    assert not any(f["code"] == "Z0_ZERO_DELTA_NO_REASON" for f in out), out


def test_zero_delta_with_reason_code_is_accepted():
    imp = _imp(before={"amount": "100.00"}, after={"amount": "100.00"},
               delta_amount="0.00", reason_code="NO_AFTER")
    out = IG.check_impact(imp, action="revoke-conv")
    assert not any(f["code"] == "Z0_ZERO_DELTA_NO_REASON" for f in out), out


def test_unknown_reason_code_is_not_a_reason():
    """reason_code=unknown 等于没写，不能拿它抵消 Z0。"""
    imp = _imp(before={"amount": "100.00"}, after={"amount": "100.00"},
               delta_amount="0.00", reason_code="UNKNOWN")
    out = IG.check_impact(imp, action="revoke-conv")
    assert any(f["code"] == "Z0_ZERO_DELTA_NO_REASON" for f in out), out


def test_bad_reason_code_enum_is_caught():
    imp = _imp(reason_code="WHATEVER")
    out = IG.check_impact(imp, action="revoke-conv")
    assert any(f["code"] == "I10_BAD_REASON_CODE" for f in out), out
