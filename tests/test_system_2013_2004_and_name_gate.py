# -*- coding: utf-8 -*-
"""① 第四套体系 jx-2013-2004（2013 清单 + 2004 定额）；② 2017 官方库的「名称+单位双校验」。

① 来由（2026-11-20 数据侧 + 测试独立复核）：19#楼室外钢梯的归档注释外层写着
   `BQAccordingAs=工程量清单项目计量规范(2013-江西)`、
   `AccordingAs=江西省建筑装饰装修工程消耗量定额及统一基价表(2004)`，
   六条定额在 2004 序列里逐字同名命中 → 这是「2013 清单 + 2004 定额」，登记表缺这套。

② 来由（计价测试 G7 活证据）：清单「011503001001 镀锌钢管 (m)」挂「6-29 钢天窗架 (t)」，
   名称、单位、量纲三样全不对，却照常出数（total 7,088.29）。跨版本同号同名率 0.00%，
   所以编号命中必须过名称+单位校验，不符一律不出数。

判定口径（可比就比，比不过就否；缺字段不否但记披露）：
   名称相似度 < 0.50（两侧都有名称）        → 不出数
   单位两侧都有且不等                        → 不出数
   任一侧名称/单位为空                        → 不否（避免误伤历史夹具），单列披露
"""
from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from tools.engine.errors import PricingError
from tools.engine.pricing import price_project
from tools.engine.system_registry import SYSTEMS, MixedSystemError, UnknownSystemError, get_system
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

DDL = """
CREATE TABLE official_quota_2017 (
    id INTEGER PRIMARY KEY, book_key TEXT NOT NULL, chapter TEXT, code TEXT NOT NULL,
    name TEXT, unit TEXT, unit_factor TEXT, base_price TEXT, labor TEXT,
    material TEXT, machine TEXT, other TEXT, src_page INTEGER, raw_line TEXT,
    parse_ok INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT '待核实');
"""


def _official(path: Path, rows: list[tuple]) -> Path:
    con = sqlite3.connect(path)
    con.execute(DDL)
    con.executemany(
        "INSERT INTO official_quota_2017(book_key, code, name, unit, unit_factor,"
        " base_price, labor, material, machine, parse_ok)"
        " VALUES ('jx-2017-fangjian',?,?,?,?,?,?,?,?,1)", rows)
    con.commit()
    con.close()
    return path


def _gld(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE norm_item (code TEXT, series TEXT, name TEXT)")
    con.commit()
    con.close()
    return path


def _proj(pairs: list[tuple[str, str, str]], system_id: str | None = None) -> Project:
    bill = BillItem(code="011503001001", name="镀锌钢管", feature="", unit="m",
                    qty=Decimal("12.065"), price=Decimal("0"), amount=Decimal("0"))
    for no, name, unit in pairs:
        bill.quotas.append(QuotaItem(no=no, name=name, unit=unit, qty=Decimal("1"),
                                     price=Decimal("0"), amount=Decimal("0")))
    return Project(name="双校验算例",
                   units=[Unit(name="u", sections=[Section(name="s", bills=[bill])])],
                   **({"system_id": system_id} if system_id else {}))


# ---------------------------------------------------------------- ① 第四套体系
def test_jx_2013_2004_is_registered():
    s = get_system("jx-2013-2004")
    assert s.bill_standard == "GB50500-2013"
    assert s.quota_series == "jx-2004"
    assert s.fee_schedule == "jx-2004-fee"
    assert s.total_key == "M"
    assert "A" in s.fee_keys and "M" in s.fee_keys


def test_unknown_system_message_lists_all_four():
    with pytest.raises(UnknownSystemError) as ei:
        get_system("jx-9999")
    msg = str(ei.value)
    for sid in SYSTEMS:
        assert sid in msg, msg


def test_2013_2004_prices_through_2004_path():
    """2013 清单 + 2004 定额：走 _price_2008 那条路，M 为总键，2004 行名。"""
    r = price_project(_proj([("A6-29", "钢梯子制作 踏步式", "t")]),
                      system_id="jx-2013-2004", profession="建筑工程")
    assert r.system_id == "jx-2013-2004"
    assert r.total_key == "M"
    assert r.material > Decimal("0")
    assert r.status in ("可用", "费率部分缺源")
    assert "A" in r.fee or "人工费" in "".join(r.fee_labels.values())


def test_2013_2004_binding_mismatch_is_rejected():
    with pytest.raises(MixedSystemError):
        price_project(_proj([("A6-29", "钢梯子制作 踏步式", "t")],
                            system_id="jx-2008-2004"),
                      system_id="jx-2013-2004", profession="建筑工程")


# ---------------------------------------------------------------- ② 名称+单位双校验
def _price2017(tmp: Path, pairs: list[tuple[str, str, str]], rows: list[tuple]):
    official = _official(tmp / "gld_derived.sqlite", rows)
    gld = _gld(tmp / "gld.sqlite")
    return price_project(_proj(pairs), system_id="jx-2013-2017", profession="建筑工程",
                         db_path=str(gld), official_db_path=str(official))


ROW_629 = ("6-29", "钢天窗架", "t", "1", "5729.20", "500", "5000", "229.20")


def test_name_and_unit_mismatch_does_not_price(tmp_path):
    r = _price2017(tmp_path, [("6-29", "镀锌钢管", "m")], [ROW_629])
    assert r.priced_quotas == 0
    assert r.total_usable() is False
    reason = r.missing[0][2]
    assert "名称不符" in reason or "单位不符" in reason, reason
    assert r.official_rejected and r.official_rejected[0][0] == "6-29"


def test_unit_mismatch_alone_blocks(tmp_path):
    r = _price2017(tmp_path, [("6-29", "钢天窗架", "m")], [ROW_629])
    assert r.priced_quotas == 0
    assert "单位不符" in r.missing[0][2]


def test_name_mismatch_alone_blocks(tmp_path):
    r = _price2017(tmp_path, [("6-29", "不锈钢网架", "t")], [ROW_629])
    assert r.priced_quotas == 0
    assert "名称不符" in r.missing[0][2]


def test_matching_name_and_unit_prices(tmp_path):
    r = _price2017(tmp_path, [("6-29", "钢天窗架", "t")], [ROW_629])
    assert r.priced_quotas == 1
    assert r.material == Decimal("5000")


def test_empty_fields_do_not_block_but_are_disclosed(tmp_path):
    """历史夹具名称/单位为空：不否（避免误伤），但必须单列披露，不许悄悄放过。"""
    r = _price2017(tmp_path, [("6-29", "", "")], [ROW_629])
    assert r.priced_quotas == 1
    assert r.official_unverified, "缺字段放行必须留痕"
