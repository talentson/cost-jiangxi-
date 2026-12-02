# -*- coding: utf-8 -*-
"""全复算标记层：区分「引擎算得」与「引用源表」。

为什么要这一层：
项目曾出现过一次对账「差 0.00」，但那个 0.00 是用源表的措施费覆盖值换来的
（走 ``compute_multi(measure_override=...)`` 这条路），本质是「用源表数据对齐源表」。
金额对上并不等于独立复算成立。本层把每个出数项的来源钉死成两个取值之一，
使「拿源表值凑平」在任何报表里都不可能被误读为「引擎复算一致」。

取值只有两个，不给模糊空间：

- ``computed``            引擎按费率/规则自己算出来的
- ``copied_from_source``  直接引用源表（或审核方给定）的值

用法::

    from tools.engine.provenance import mark, summary

    rows = [mark(1000, "computed"), mark(500, "copied_from_source", "措施费取源表")]
    summary(rows)   # {'computed': 1000.0, 'copied': 500.0, 'computed占比%': 66.67}
"""
from __future__ import annotations

__all__ = ["COMPUTED", "COPIED", "SOURCES", "mark", "summary"]

COMPUTED = "computed"
COPIED = "copied_from_source"
SOURCES = (COMPUTED, COPIED)


def mark(value: float, source: str, note: str = "") -> dict:
    """给一个出数金额打来源标记。

    value  金额（统一转成 float，避免 Decimal/str 混进来）
    source 只允许 ``"computed"`` 或 ``"copied_from_source"``，其他一律 ValueError
    note   可选说明（引用源表时建议写清取自哪张表/哪个数）

    返回 ``{"金额": float, "source": str, "note": str}``。
    """
    if source not in SOURCES:
        raise ValueError(
            "source 只能是 %s，收到 %r" % (" / ".join(SOURCES), source))
    return {"金额": float(value or 0), "source": source, "note": note or ""}


def summary(rows: list[dict]) -> dict:
    """按金额汇总来源占比（不是按条数）。

    返回 ``{"computed": 金额合计, "copied": 金额合计, "computed占比%": float}``。
    分母为 ``computed + copied``；分母为 0（空输入或全 0）时占比返回 0.0，不除零。
    """
    computed = 0.0
    copied = 0.0
    for row in rows or []:
        amount = float(row.get("金额") or 0)
        if row.get("source") == COPIED:
            copied += amount
        elif row.get("source") == COMPUTED:
            computed += amount
        else:
            raise ValueError(
                "source 只能是 %s，收到 %r" % (" / ".join(SOURCES), row.get("source")))
    total = computed + copied
    share = round(computed / total * 100.0, 2) if total else 0.0
    return {"computed": round(computed, 2), "copied": round(copied, 2),
            "computed占比%": share}
