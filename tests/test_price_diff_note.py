# -*- coding: utf-8 -*-
"""价差披露字段 `PriceResult.price_diff_note()`（2026-11-19，计价界面 的出件开关接这边）。

契约（两边都用这条判据，谁改谁红）：
  ① 方法**始终**返回一句真话，永不为空——出件层「引擎有就照抄」才不会因为空串把整行吞掉；
  ② 没接价差时，句子必须含「未接入价差」；
  ③ 接了人工价差时，句子必须含「人工价差已接入」+ 实际倍数 + 「材料」「机械」未接；
  ④ 没给单价的库要点名（labor_series_missing 不许静默）；
  ⑤ price_project 源码里出现 `price_diff`（出件层的自毁开关靠它触发），
     且类上必须有这个方法——两条缺一，界面那条用例就红。
"""
from decimal import Decimal
import inspect

from tools.engine import pricing
from tools.engine.pricing import price_project
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

SERIES = {"tj2005": (Decimal("23.5"), Decimal("60")),
          "zs2005": (Decimal("33.5"), Decimal("73"))}


def _project(*quotas: str) -> Project:
    bill = BillItem(code="010101001001", name="示例", feature="", unit="m2",
                    qty=Decimal("1"), price=Decimal("0"), amount=Decimal("0"))
    for no in quotas:
        bill.quotas.append(QuotaItem(no=no, name="", unit="", qty=Decimal("1"),
                                     price=Decimal("0"), amount=Decimal("0")))
    return Project(name="价差披露算例",
                   units=[Unit(name="单位工程", sections=[Section(name="土建", bills=[bill])])])


def _price(proj, **kw):
    return price_project(proj, system_id="jx-2008-2004", profession="建筑工程", **kw)


def test_note_never_empty_and_says_not_wired():
    note = _price(_project("A6-29")).price_diff_note()
    assert note.strip(), "空串会让出件层的整行披露消失"
    assert "未接入价差" in note


def test_note_reports_labor_wired_with_actual_ratios():
    note = _price(_project("A6-29", "B1-1"), labor_price=SERIES).price_diff_note()
    assert "人工价差已接入" in note
    assert "2.553191" in note and "2.179104" in note
    assert "材料" in note and "机械" in note
    assert "未接入价差" not in note


def test_note_names_series_without_price():
    note = _price(_project("A6-29", "B1-1"),
                  labor_price={"tj2005": SERIES["tj2005"]}).price_diff_note()
    assert "zs2005" in note, note


def test_note_mentions_uniform_when_uniform():
    note = _price(_project("A6-29"), labor_price=(Decimal("23.5"), Decimal("60"))).price_diff_note()
    assert "全件" in note


def test_hook_string_and_method_both_present():
    """出件层的自毁开关同时依赖这两条：源码里出现 price_diff + 类上有方法。"""
    assert "price_diff" in inspect.getsource(pricing.price_project)
    assert hasattr(pricing.PriceResult, "price_diff_note")
