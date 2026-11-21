# -*- coding: utf-8 -*-
"""表-04 费用行的「有没有源」必须能答出来。

判据：表内每个 `0.00` 都要能回答——**它是算出来的 0，还是没算**。
  · jx-2008-2004  费率齐、有价 → 费项有源，`0.00` 照写（它有 zero_assumed 与「未计取」页背书）
  · jx-2013-2017  2017 库无基价 → 取到价 0 条 → 全部费项无源 → 写法必须是「缺源·不出数」
  · jx-2024-pending 同上，且额外有费率未送达的费项

实测背景（2026-11-18）：
  jx-2013-2017 的 fee 六键全 0.00、missing_items 为空、missing 64 条 —— 正文写 0.00
  而「缺项」页写着 64 条缺项。附页与正文说的不是一件事：只看正文会读成「本工程没有这些费用」。
"""
from decimal import Decimal

import openpyxl
import pytest

from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.pricing_cli import write_table04


def _proj(system_id: str) -> Project:
    q = QuotaItem(no="A1-1", name="平整场地", unit="m2", qty=Decimal("1"),
                  price=Decimal("0"), amount=Decimal("0"))
    b = BillItem(code="010101001001", name="平整场地", feature="土壤类别: 一、二类土",
                 unit="m2", qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    b.quotas.append(q)
    return Project(name="费用行来源探针",
                   units=[Unit(name="u", sections=[Section(name="s", bills=[b])])],
                   system_id=system_id)


def _rows(path) -> dict[str, str]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["表-04"]
    out, started = {}, False
    for r in ws.iter_rows(values_only=True):
        cells = ["" if v is None else str(v) for v in r]
        if cells and cells[0] == "费用代号":
            started = True
            continue
        if started and cells and cells[0]:
            out[cells[0]] = cells[2] if len(cells) > 2 else ""
    wb.close()
    return out


def test_2013_all_fee_rows_are_marked_missing(tmp_path):
    res = price_project(_proj("jx-2013-2017"), system_id="jx-2013-2017", profession="建筑工程")
    assert res.fee_missing == set(res.fee), (
        "2013 取到价 0 条时，每个费项都必须进 fee_missing；实测 fee=%r fee_missing=%r"
        % (res.fee, res.fee_missing))
    p = tmp_path / "t04_2013.xlsx"
    write_table04(p, res, project_name="t", profession="建筑工程", caliber=None, status=None)
    rows = _rows(p)
    assert rows, "表-04 未读到费用行"
    for key in res.fee:
        assert rows.get(key) == "缺源·不出数", (
            "费项 %s 应写「缺源·不出数」，实测 %r" % (key, rows.get(key)))


def test_2024_all_fee_rows_are_marked_missing_and_no_guifei(tmp_path):
    res = price_project(_proj("jx-2024-pending"), system_id="jx-2024-pending", profession="建筑工程")
    assert "规费" not in res.fee, "2024 口径不得出现「规费」"
    assert res.fee_missing == set(res.fee)
    p = tmp_path / "t04_2024.xlsx"
    write_table04(p, res, project_name="t", profession="建筑工程", caliber=None, status=None)
    rows = _rows(p)
    for key in res.fee:
        assert rows.get(key) == "缺源·不出数", (key, rows.get(key))


def test_2024_has_vat_row(tmp_path):
    res = price_project(_proj("jx-2024-pending"), system_id="jx-2024-pending", profession="建筑工程")
    assert "增值税" in res.fee, "2024 费用结构必须含「增值税」"


def test_2008_fee_rows_stay_numeric(tmp_path):
    """有源体系不许被「缺源·不出数」污染——它那些 0.00 是算出来的 0。"""
    res = price_project(_proj("jx-2008-2004"), system_id="jx-2008-2004", profession="建筑工程")
    assert res.fee_missing == set(), "2008 费率齐、有价，不应有 fee_missing"
    p = tmp_path / "t04_2008.xlsx"
    write_table04(p, res, project_name="t", profession="建筑工程", caliber=None, status=None)
    rows = _rows(p)
    assert rows, "表-04 未读到费用行"
    total_key = res.total_key
    assert rows.get(total_key) == str(res.total()), (
        "总造价行应写数字 %s，实测 %r" % (res.total(), rows.get(total_key)))
    for key, val in rows.items():
        assert val != "缺源·不出数", "有源体系不该出现「缺源·不出数」：%s" % key


def test_no_quota_at_all_is_also_missing(tmp_path):
    """挂了清单但**一条定额都没挂**：同样是「没算」，不得写 `0.00`。

    边界实测（2026-11-18）：`n_quota == 0` 时，守卫 `n_quota and n_quota <= len(missing)`
    因 `n_quota` 为假而短路 → `fee_missing` 为空 → 表里六行全写 `0.00`，
    而实际**一条都没算**。判据「每个 0.00 都要答得出算没算」在这里答不出。
    """
    b = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                 qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    proj = Project(name="无组价", units=[Unit(name="u", sections=[Section(name="s", bills=[b])])])
    for sid in ("jx-2013-2017", "jx-2024-pending"):
        res = price_project(proj, system_id=sid, profession="建筑工程")
        assert res.missing == [], "本用例的对象就是「一条定额都没挂」，missing 应为空"
        assert res.fee_missing == set(res.fee), (
            "%s 一条定额都没挂 → 每个费项都是「没算」，实测 fee_missing=%r"
            % (sid, res.fee_missing))
        p = tmp_path / ("t04_noquota_%s.xlsx" % sid)
        write_table04(p, res, project_name="t", profession="建筑工程",
                      caliber=None, status=None)
        rows = _rows(p)
        for key in res.fee:
            assert rows.get(key) == "缺源·不出数", (sid, key, rows.get(key))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-o", "addopts="]))
