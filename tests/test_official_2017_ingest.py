# -*- coding: utf-8 -*-
from pathlib import Path

import pytest

from tools.import_.official_2017_ingest import (
    STATUS_UNVERIFIED,
    assert_writable_derived_db,
    init_schema,
)


def test_refuses_readonly_gld_sqlite(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="gld.sqlite"):
        assert_writable_derived_db(tmp_path / "gld.sqlite")


def test_init_schema_defaults_unverified(tmp_path: Path) -> None:
    db = tmp_path / "gld_derived.sqlite"
    init_schema(db)
    import sqlite3

    con = sqlite3.connect(str(db))
    try:
        tables = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "official_quota_2017" in tables
        assert "official_consumption_2017" in tables
        assert "official_source_2017" in tables
        assert "official_norm_match_2017" in tables
        # Insert without status and expect the official default.
        con.execute(
            "INSERT INTO official_quota_2017(book_key, code, name) VALUES (?, ?, ?)",
            ("jx-2017-fangjian", "1-1-1", "example-not-official-price"),
        )
        con.commit()
        status = con.execute(
            "SELECT status, parse_ok FROM official_quota_2017 WHERE code=?",
            ("1-1-1",),
        ).fetchone()
        assert status == (STATUS_UNVERIFIED, 0)
    finally:
        con.close()


def test_load_refuses_readonly_gld_sqlite(tmp_path: Path) -> None:
    from tools.import_.official_2017_ingest import ParseResult, load_parse_result

    with pytest.raises(ValueError, match="gld.sqlite"):
        load_parse_result(ParseResult(), tmp_path / "gld.sqlite")


def test_load_keeps_unverified_and_failed_figures(tmp_path: Path) -> None:
    import sqlite3

    from tools.import_.official_2017_ingest import (
        MATCH_MISSING,
        MATCH_NAME,
        MATCH_OK,
        STATUS_UNVERIFIED,
        load_parse_result,
        parse_ocr_text,
    )

    fixtures = Path(__file__).parent / "fixtures" / "official_2017"
    ok = parse_ocr_text(
        (fixtures / "fangjian_p039.txt").read_text(encoding="utf-8"),
        src_page=40,
    )
    failed = parse_ocr_text(
        (fixtures / "fangjian_1_135.txt").read_text(encoding="utf-8"),
        src_page=42,
    )
    ok.quotas.extend(failed.quotas)
    ok.consumptions.extend(failed.consumptions)

    derived = tmp_path / "gld_derived.sqlite"
    index = tmp_path / "index.sqlite"
    con = sqlite3.connect(str(index))
    try:
        con.execute(
            "CREATE TABLE norm_item(series TEXT, book TEXT, rec_id INTEGER, "
            "code TEXT, name TEXT, chapter_hex TEXT, guid TEXT, byte_off INTEGER)"
        )
        book = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
        con.execute(
            "INSERT INTO norm_item(book, code, name) VALUES (?, ?, ?)",
            (book, "1-125", "机械打眼爆破沟槽石方 软岩"),
        )
        con.execute(
            "INSERT INTO norm_item(book, code, name) VALUES (?, ?, ?)",
            (book, "1-126", "名称应不一致"),
        )
        con.commit()
    finally:
        con.close()

    report = load_parse_result(
        ok,
        derived,
        src_pdf="fangjian.pdf",
        page_count=2,
        note="unit-test",
        gld_path=index,
    )
    assert report.quota_count == 7  # 1-125..128 + 1-135..137
    assert report.parse_ok == 6
    assert report.parse_fail == 1
    assert report.matched == 1
    assert report.name_mismatch == 1
    assert report.missing_code == 5  # 1-127, 1-128, 1-135..137
    assert report.consumption_count >= 1

    con = sqlite3.connect(str(derived))
    try:
        statuses = {
            r[0]
            for r in con.execute("SELECT DISTINCT status FROM official_quota_2017")
        }
        assert statuses == {STATUS_UNVERIFIED}
        src_status = con.execute(
            "SELECT status FROM official_source_2017"
        ).fetchone()[0]
        assert src_status == STATUS_UNVERIFIED
        row = con.execute(
            "SELECT base_price, labor, material, machine, parse_ok, status "
            "FROM official_quota_2017 WHERE code=?",
            ("1-135",),
        ).fetchone()
        # Keep printed figures; do not rewrite to close the identity.
        assert row[0] == "515.58"
        assert row[1] == "303.45"
        assert row[2] == "60.32"
        assert row[3] == "151.84"
        assert row[4] == 0
        assert row[5] == STATUS_UNVERIFIED
        q125 = con.execute(
            "SELECT base_price, parse_ok FROM official_quota_2017 WHERE code=?",
            ("1-125",),
        ).fetchone()
        assert q125 == ("3966.00", 1)
        matches = {
            code: (ms, st)
            for code, ms, st in con.execute(
                "SELECT code, match_status, status FROM official_norm_match_2017"
            )
        }
        assert matches["1-125"][0] == MATCH_OK
        assert matches["1-126"][0] == MATCH_NAME
        assert matches["1-127"][0] == MATCH_MISSING
        assert {st for _, st in matches.values()} == {STATUS_UNVERIFIED}
        # work_content must not have been added to the quota table
        cols = {
            r[1] for r in con.execute("PRAGMA table_info(official_quota_2017)")
        }
        assert "work_content" not in cols
    finally:
        con.close()

    # Replacing the same book_key must not duplicate rows.
    report2 = load_parse_result(ok, derived, gld_path=index)
    assert report2.quota_count == report.quota_count
    con = sqlite3.connect(str(derived))
    try:
        n = con.execute("SELECT COUNT(*) FROM official_quota_2017").fetchone()[0]
        sources = con.execute(
            "SELECT COUNT(*) FROM official_source_2017"
        ).fetchone()[0]
        assert n == report.quota_count
        assert sources == 1
    finally:
        con.close()




def test_garbage_amount_does_not_crash_and_stays_failed() -> None:
    from tools.import_.official_2017_ingest import (
        STATUS_UNVERIFIED,
        OfficialQuota,
        _finalize,
    )

    q = OfficialQuota(
        code="9-999",
        name="示例",
        unit="100m3",
        base_price="100.00",
        labor="abc12",
        material=None,
        machine=None,
    )
    q = _finalize(q)
    assert q.labor == "abc12"
    assert q.base_price == "100.00"
    assert q.parse_ok == 0
    assert q.status == STATUS_UNVERIFIED
