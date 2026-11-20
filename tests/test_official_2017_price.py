# -*- coding: utf-8 -*-
"""正式 jx-2013-2017 路径：只采用官方统一基价中 parse_ok=1 的数字，状态保持待核实。

qty 已是定额单位量，不再除单位系数（与 2008 正式路径同一纪律）。
parse_ok=0 的印出数字一律不采用。不得写入 gld.sqlite，不得标可用或审定。
"""
from __future__ import annotations

import sqlite3
import time
from decimal import Decimal
from pathlib import Path

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

DDL = """
CREATE TABLE official_quota_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL,
    chapter TEXT,
    code TEXT NOT NULL,
    name TEXT,
    unit TEXT,
    unit_factor TEXT,
    base_price TEXT,
    labor TEXT,
    material TEXT,
    machine TEXT,
    other TEXT,
    src_page INTEGER,
    raw_line TEXT,
    parse_ok INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT '待核实'
);
"""


def _official_db(path: Path, rows: list[tuple]) -> Path:
    con = sqlite3.connect(path)
    con.execute(DDL)
    con.executemany(
        "INSERT INTO official_quota_2017("
        "book_key, code, name, unit, unit_factor, base_price, labor, material, machine, parse_ok, status"
        ") VALUES ('jx-2017-fangjian',?,?,?,?,?,?,?,?,?, '待核实')",
        rows,
    )
    con.commit()
    con.close()
    return path


def _empty_gld(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE norm_item (code TEXT, series TEXT, name TEXT)")
    con.execute(
        "INSERT INTO norm_item(code, series, name) VALUES (?, ?, ?)",
        ("2-54", "江西2017消耗量定额及统一基价表", "深层水泥搅拌桩"),
    )
    con.commit()
    con.close()
    return path


def _project(no: str, qty: str = "1") -> Project:
    bill = BillItem(
        code="010101001001", name="算例", feature="", unit="m3",
        qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"),
    )
    bill.quotas.append(
        QuotaItem(no=no, name="", unit="", qty=Decimal(qty),
                  price=Decimal("0"), amount=Decimal("0"))
    )
    return Project(
        name="官方2017组价算例",
        units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])],
        system_id="jx-2013-2017",
    )


def _price(tmp_path: Path, official_rows: list[tuple], no: str, qty: str = "1"):
    official = _official_db(tmp_path / "gld_derived.sqlite", official_rows)
    gld = _empty_gld(tmp_path / "gld.sqlite")
    return price_project(
        _project(no, qty),
        system_id="jx-2013-2017",
        profession="建筑工程",
        db_path=str(gld),
        official_db_path=str(official),
    ), gld


ROW_OK_254 = ("2-54", "深层水泥搅拌桩 水泥掺量每增加1%", "10m³", "10",
              "58.61", None, "58.61", None, 1)
ROW_FAIL_1135 = ("1-135", "基底钎探", "100m2", "100",
                 "515.58", "303.45", "60.32", "151.84", 0)
ROW_OK_11 = ("1-1", "人工挖一般土方", "10m³", "10",
             "178.16", "178.16", None, None, 1)


def test_parse_ok_price_used_and_stays_unverified(tmp_path):
    res, gld = _price(tmp_path, [ROW_OK_254], "2-54", "2")
    # qty 已是定额单位量：2 × 58.61，不再除系数 10
    assert res.status == "待核实", res.status
    assert res.status not in ("可用", "审定")
    assert res.trust_level() != "可用"
    assert not res.missing, res.missing
    assert res.material == Decimal("117.22")
    assert res.labor == Decimal("0.00")
    assert res.machine == Decimal("0.00")
    assert res.fee["分部分项"] == Decimal("117.22"), res.fee
    assert res.check() == Decimal("0.00"), res.check()
    assert res.total() > Decimal("0")
    mtime = gld.stat().st_mtime
    time.sleep(0.05)
    # 再次只读组价不得改写只读库
    price_project(
        _project("2-54", "2"),
        system_id="jx-2013-2017",
        profession="建筑工程",
        db_path=str(gld),
        official_db_path=str(tmp_path / "gld_derived.sqlite"),
    )
    assert gld.stat().st_mtime == mtime
    assert gld.name == "gld.sqlite"


def test_parse_fail_printed_numbers_are_not_used(tmp_path):
    res, _ = _price(tmp_path, [ROW_FAIL_1135], "1-135", "1")
    assert res.missing, res.missing
    assert res.missing[0][1] == "1-135"
    assert "身份" in res.missing[0][2] or "parse_ok" in res.missing[0][2]
    assert res.labor == Decimal("0.00")
    assert res.material == Decimal("0.00")
    assert res.machine == Decimal("0.00")
    assert res.fee["分部分项"] == Decimal("0.00")
    assert res.status == "缺定额价", res.status
    assert res.total() == Decimal("0.00")


def test_mixed_ok_and_fail_uses_only_ok(tmp_path):
    official = _official_db(tmp_path / "gld_derived.sqlite", [ROW_OK_254, ROW_FAIL_1135])
    gld = _empty_gld(tmp_path / "gld.sqlite")
    bill = BillItem(code="010101001001", name="算例", feature="", unit="m3",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="2-54", name="", unit="", qty=Decimal("1"),
                                 price=Decimal("0"), amount=Decimal("0")))
    bill.quotas.append(QuotaItem(no="1-135", name="", unit="", qty=Decimal("1"),
                                 price=Decimal("0"), amount=Decimal("0")))
    project = Project(
        name="混合",
        units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])],
        system_id="jx-2013-2017",
    )
    res = price_project(
        project, system_id="jx-2013-2017", profession="建筑工程",
        db_path=str(gld), official_db_path=str(official),
    )
    assert res.status == "待核实", res.status
    assert res.material == Decimal("58.61")
    assert any(m[1] == "1-135" for m in res.missing)
    assert not any(m[1] == "2-54" for m in res.missing)
    assert res.fee["分部分项"] == Decimal("58.61")


def test_labor_item_includes_management_and_profit(tmp_path):
    res, _ = _price(tmp_path, [ROW_OK_11], "1-1", "1")
    assert res.status == "待核实"
    assert res.labor == Decimal("178.16")
    # 管理费、利润以定额人工费为基数，分部分项应大于纯基价
    assert res.fee["分部分项"] > Decimal("178.16"), res.fee
    assert res.check() == Decimal("0.00")


def test_missing_official_code_does_not_borrow_2004(tmp_path):
    official = _official_db(tmp_path / "gld_derived.sqlite", [ROW_OK_254])
    gld = _empty_gld(tmp_path / "gld.sqlite")
    res = price_project(
        _project("A1-1", "1"),
        system_id="jx-2013-2017",
        profession="建筑工程",
        db_path=str(gld),
        official_db_path=str(official),
    )
    assert res.missing
    assert res.missing[0][1] == "A1-1"
    assert res.status == "缺定额价"
    assert res.labor == Decimal("0.00")
    assert res.total() == Decimal("0.00")


def test_program_2017_material_optional_and_included():
    """三参数旧调用仍可用；显式传入材料费时计入分部分项。"""
    from tools.engine.fee_program import load_rates_2017, program_2017

    rates = load_rates_2017("建筑工程")
    three = program_2017(rates, Decimal("0"), Decimal("0"))
    four_zero = program_2017(rates, Decimal("0"), Decimal("0"), Decimal("0"))
    assert three.fee["分部分项"] == four_zero.fee["分部分项"] == Decimal("0.00")
    with_mat = program_2017(rates, Decimal("0"), Decimal("0"), Decimal("117.22"))
    assert with_mat.fee["分部分项"] == Decimal("117.22"), with_mat.fee
