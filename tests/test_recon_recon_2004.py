# -*- coding: utf-8 -*-
"""Phase 1 Task 2 — 2004 L1/L2/L3 块级对账（先红后绿）。

覆盖：
  · build_project 只用源件的 code/qty，不编造 price/amount；
  · compare_book 的 L2 ±0.01 算术与多块书 t04_a（各块之和）不被改写；
  · L3 桶恒等式：价差是「其中」项，不进加项；缺源桶 → 桶不闭合（缺源）；
  · render 四节 + 未取到 / 口径声明；
  · price_project 抛错 → error + L2/L3 留空，不中断；
  · L1 从 phase1_diff.tsv 按 book_id 汇总。
"""
from __future__ import annotations

import copy
from decimal import Decimal

from tools.engine.pricing import PriceResult
from tools.qa.recon import recon_2004 as R


def _fake_result(a, total):
    """最小 PriceResult：只填 L2 的 A 与 L3 的总造价键。"""
    result = PriceResult(profession="建筑工程", system_id="jx-2008-2004")
    result.total_key = "M"
    result.fee["A"] = a
    result.fee["M"] = total
    return result


# ---------------------------------------------------------------- build_project
def test_build_project_uses_only_code_and_qty():
    book = {"rows": [
        {"code": "A1-1", "qty": Decimal("2"),
         "price": Decimal("999"), "amount": Decimal("888")},
        {"code": "B1-2", "qty": Decimal("3")},
    ]}
    project = R.build_project(book, "建筑工程")

    assert len(project.units) == 1
    assert len(project.units[0].sections) == 1
    bills = project.units[0].sections[0].bills
    assert len(bills) == 1
    bill = bills[0]
    assert bill.code == "BOOK"
    assert bill.unit == ""
    assert bill.qty == Decimal("1")
    assert len(bill.quotas) == 2
    assert [(q.no, q.qty) for q in bill.quotas] == [
        ("A1-1", Decimal("2")), ("B1-2", Decimal("3"))]
    # 源件的 price/amount 不进引擎：QuotaItem 上只是惰性占位，不编造金额
    assert all(q.price != Decimal("999") and q.amount != Decimal("888")
               for q in bill.quotas)


def test_build_project_handles_missing_qty_as_zero():
    project = R.build_project({"rows": [{"code": "A1-1", "qty": None}]}, "建筑工程")
    quota = project.units[0].sections[0].bills[0].quotas[0]
    assert quota.qty == Decimal("0")


# ---------------------------------------------------------------- L2
def test_compare_book_l2_diff_zero_when_engine_matches_source(monkeypatch):
    base1, qty1 = Decimal("100.00"), Decimal("2")
    base2, qty2 = Decimal("50.00"), Decimal("3")
    source_a = base1 * qty1 + base2 * qty2          # 350.00（锚：同组两行一次复算）
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(source_a, Decimal("700.00")))
    book = {
        "book_id": "SYNTH-L2", "family": "取费表族", "profession": "建筑",
        "rows": [{"code": "A1-1", "qty": qty1}, {"code": "B1-2", "qty": qty2}],
        "t04_a": source_a, "t04_total": Decimal("700.00"),
    }
    out = R.compare_book(book, "建筑工程", l1_counts={})
    assert out["l2_engine"] == source_a
    assert out["l2_source"] == source_a
    assert out["l2_diff"] == Decimal("0")
    assert out["l2_pass"] is True
    assert out["l3_diff"] == Decimal("0")


def test_multi_block_t04_a_is_sum_and_blocks_unchanged(monkeypatch):
    blocks = [
        {"name": "建筑工程部分", "a": Decimal("100.00"), "total": Decimal("200.00")},
        {"name": "装饰工程部分", "a": Decimal("50.00"), "total": Decimal("80.00")},
    ]
    before = copy.deepcopy(blocks)
    book = {
        "book_id": "SYNTH-BLOCK", "family": "取费表族", "profession": "建筑",
        "rows": [{"code": "A1-1", "qty": Decimal("1")}],
        "blocks": blocks,
        "t04_a": Decimal("150.00"),          # 已是各块 a 之和（scan_corpus 口径）
        "t04_total": Decimal("280.00"),
    }
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(Decimal("150.00"), Decimal("280.00")))
    out = R.compare_book(book, "建筑工程", l1_counts={})
    assert blocks == before
    assert out["l2_source"] == Decimal("150.00")
    assert out["l2_diff"] == Decimal("0")
    assert out["l3_source"] == Decimal("280.00")
    assert out["l3_diff"] == Decimal("0")


# ---------------------------------------------------------------- L3 桶
def test_bucket_sum_excludes_price_diff_and_closure_equals_l3_diff():
    buckets = {
        "价差": Decimal("999.99"),          # 「其中」项：不得进加项
        "未计价材": Decimal("10"),
        "措施": Decimal("20"),
        "规费税率": Decimal("30"),
        "DATA": Decimal("5"),
        "BUG": Decimal("-5"),
    }
    assert R.bucket_sum(buckets) == Decimal("60")
    ok, note = R.bucket_closure(buckets, Decimal("60"))
    assert ok is True and note == "闭合"

    # 价差任意变化都不影响闭合判定
    other = dict(buckets, **{"价差": Decimal("-1234.56")})
    assert R.bucket_sum(other) == Decimal("60")
    assert R.bucket_closure(other, Decimal("60"))[0] is True

    # 桶和必须等于 l3_engine - l3_source，否则不闭合
    assert R.bucket_closure(buckets, Decimal("60.01"))[0] is False


def test_bucket_closure_missing_source_reports_que_src():
    buckets = R.empty_buckets()
    assert all(v is None for v in buckets.values())
    assert R.bucket_sum(buckets) is None
    ok, note = R.bucket_closure(buckets, Decimal("123.45"))
    assert ok is False
    assert "缺源" in note

    partial = R.empty_buckets()
    partial["措施"] = None
    partial["价差"] = Decimal("1")
    assert R.bucket_sum(partial) is None
    assert "缺源" in R.bucket_closure(partial, Decimal("1"))[1]


# ---------------------------------------------------------------- render
def test_render_has_four_sections_and_disclaims():
    rows = [{
        "book_id": "B1", "family": "取费表族", "profession": "建筑",
        "l1_total": 4, "l1_comparable": 3, "l1_hit": 2, "l1_rounding": 1,
        "l1_data": 0, "l1_caliber": 0, "l1_huan": 1, "l1_bug": 0,
        "l2_engine": Decimal("100.00"), "l2_source": None, "l2_diff": None,
        "l2_pass": None,
        "l3_engine": Decimal("200.00"), "l3_source": None, "l3_diff": None,
        "buckets": R.empty_buckets(), "bucket_note": "桶不闭合（缺源）",
        "error": "",
    }]
    text = R.render(rows)
    for header in ("## L1", "## L2", "## L3", "## 差异桶"):
        assert header in text
    assert "未取到" in text
    assert "±0.01" in text
    assert "基线" in text
    assert "价差未取到" in text


# ---------------------------------------------------------------- 异常与 L1
def test_compare_book_records_error_and_leaves_l2_l3_none(monkeypatch):
    def boom(*args, **kwargs):
        raise ValueError("unmapped profession: 其他")

    monkeypatch.setattr(R, "price_project", boom)
    out = R.compare_book(
        {"book_id": "ERR", "rows": [], "t04_a": Decimal("1"),
         "t04_total": Decimal("2")},
        "其他", l1_counts={})
    assert "unmapped profession" in out["error"]
    assert out["l2_engine"] is None and out["l2_source"] is None and out["l2_diff"] is None
    assert out["l3_engine"] is None and out["l3_source"] is None and out["l3_diff"] is None
    assert out["l2_pass"] is None
    assert out["l2_verdict"] == "未取到"
    assert all(v is None for v in out["buckets"].values())


def test_l1_counts_from_diff_tsv(tmp_path, monkeypatch):
    path = tmp_path / "phase1_diff.tsv"
    path.write_text(
        "book_id\tbucket\tnote\n"
        "B1\tHIT\tdiff\n"
        "B1\tHIT\tdiff\n"
        "B1\tBUG\tdiff\n"
        "B1\tCALIBER\t换：未拆换算，Phase 2 按换算规则重算\n"
        "B2\tROUNDING\tdiff\n",
        encoding="utf-8")
    counts = R.load_l1(str(path))
    assert counts["B1"]["l1_total"] == 4
    assert counts["B1"]["l1_comparable"] == 3
    assert counts["B1"]["l1_hit"] == 2
    assert counts["B1"]["l1_bug"] == 1
    assert counts["B1"]["l1_huan"] == 1
    assert counts["B2"]["l1_rounding"] == 1

    monkeypatch.setattr(R, "_L1_PATH", str(path))
    R.clear_l1_cache()
    out = R.compare_book(
        {"book_id": "B1", "rows": [], "t04_a": Decimal("1"),
         "t04_total": Decimal("2")}, "建筑工程")
    assert out["l1_total"] == 4 and out["l1_hit"] == 2 and out["l1_huan"] == 1


# ---------------------------------------------------------------- L2 覆盖门禁（假红修复）
def _coverage_book(count: int, source_a: Decimal) -> dict:
    """count 条有 code+amount 的源行，每行金额 10.00（同组锚，source_a = count×10）。"""
    return {
        "book_id": "COV", "family": "取费表族", "profession": "建筑",
        "rows": [{"code": "A1-%d" % (i + 1), "qty": Decimal("1"),
                  "amount": Decimal("10.00")} for i in range(count)],
        "t04_a": source_a, "t04_total": source_a * 2,
    }


def _codes(count: int) -> set[str]:
    return {"A1-%d" % (i + 1) for i in range(count)}


def test_l2_verdict_pass_when_all_rows_priced(monkeypatch):
    source_a = Decimal("100.00")                       # 10 行 × 10.00
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(source_a, source_a * 2))
    out = R.compare_book(_coverage_book(10, source_a), "建筑工程",
                         l1_counts={}, quota_codes=_codes(10))
    assert out["l2_rows_total"] == 10
    assert out["l2_rows_priced"] == 10
    assert out["l2_row_coverage"] == Decimal("1")
    assert out["l2_amount_coverage"] == Decimal("1")
    assert out["l2_verdict"] == "通过"
    assert out["l2_diff"] == Decimal("0")


def test_l2_verdict_low_coverage_is_not_a_failure(monkeypatch):
    source_a = Decimal("100.00")
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(Decimal("50.00"), source_a * 2))
    out = R.compare_book(_coverage_book(10, source_a), "建筑工程",
                         l1_counts={}, quota_codes=_codes(5))
    assert out["l2_rows_priced"] == 5
    assert out["l2_row_coverage"] == Decimal("0.5")
    assert out["l2_amount_coverage"] == Decimal("0.5")
    assert out["l2_diff"] == Decimal("-50.00")
    assert out["l2_verdict"] == "覆盖不足，不判"


def test_l2_verdict_fail_when_coverage_ok_but_diff_large(monkeypatch):
    source_a = Decimal("200.00")                       # 20 行 × 10.00
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(source_a + Decimal("1.00"),
                                                     source_a * 2))
    out = R.compare_book(_coverage_book(20, source_a), "建筑工程",
                         l1_counts={}, quota_codes=_codes(20))
    assert out["l2_row_coverage"] == Decimal("1")
    assert out["l2_amount_coverage"] >= Decimal("0.95")
    assert out["l2_diff"] == Decimal("1.00")
    assert out["l2_verdict"] == "不通过"


def test_render_shows_coverage_columns_and_separated_counts(monkeypatch):
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(Decimal("100.00"), Decimal("200.00")))
    passed = R.compare_book(_coverage_book(10, Decimal("100.00")), "建筑工程",
                            l1_counts={}, quota_codes=_codes(10))
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(Decimal("50.00"), Decimal("200.00")))
    low = R.compare_book(_coverage_book(10, Decimal("100.00")), "建筑工程",
                         l1_counts={}, quota_codes=_codes(5))
    monkeypatch.setattr(R, "price_project",
                        lambda *a, **k: _fake_result(Decimal("201.00"), Decimal("400.00")))
    failed = R.compare_book(_coverage_book(20, Decimal("200.00")), "建筑工程",
                            l1_counts={}, quota_codes=_codes(20))

    text = R.render([passed, low, failed])
    for column in ("已价行/总行", "行覆盖", "金额覆盖", "判定"):
        assert column in text
    assert "可判 2 本：通过 1 / 不通过 1；覆盖不足 1 本（不计入分母）" in text
    assert "L3 **不是 pass/fail 门禁**" in text


# ---------------------------------------------------------------- Phase 2 Task 1：L2 只比分部分项
def test_build_project_default_drops_tech_measures_all_sections_keeps_them():
    book = {"rows": [
        {"code": "A1-1", "qty": Decimal("2"), "section": "分部分项"},
        {"code": "B10-43", "qty": Decimal("3"), "section": "技术措施"},
        {"code": "A1-2", "qty": Decimal("4")},          # 缺 section → 按分部分项
    ]}
    quotas = R.build_project(book, "建筑工程").units[0].sections[0].bills[0].quotas
    assert [q.no for q in quotas] == ["A1-1", "A1-2"]

    full = R.build_project(book, "建筑工程", sections=None)
    assert [q.no for q in full.units[0].sections[0].bills[0].quotas] == [
        "A1-1", "B10-43", "A1-2"]


def test_compare_book_l2_excludes_tech_measure_amount(monkeypatch):
    """引擎收到的 project 不含 B10-43（8821.83）；L2 行/金额只在分部分项上算。"""
    captured = {}

    def fake(*args, **kwargs):
        captured["project"] = args[0]
        return _fake_result(Decimal("100.00"), Decimal("200.00"))

    monkeypatch.setattr(R, "price_project", fake)
    book = {
        "book_id": "SEC", "family": "取费表族", "profession": "建筑",
        "rows": [
            {"code": "A1-1", "qty": Decimal("2"), "amount": Decimal("100.00"),
             "section": "分部分项"},
            {"code": "B10-43", "qty": Decimal("16.593"), "amount": Decimal("8821.83"),
             "section": "技术措施"},
        ],
        "t04_a": Decimal("100.00"), "t04_total": Decimal("200.00"),
    }
    out = R.compare_book(book, "建筑工程", l1_counts={}, quota_codes={"A1-1"})
    quotas = captured["project"].units[0].sections[0].bills[0].quotas
    assert [q.no for q in quotas] == ["A1-1"]     # B10 的 8821.83 不进引擎 A
    assert out["l2_rows_total"] == 1
    assert out["l2_rows_priced"] == 1
    assert out["l2_engine"] == Decimal("100.00")
    assert out["l2_diff"] == Decimal("0")
    assert out["l2_verdict"] == "通过"
