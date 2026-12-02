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

两项结构性约定（评审要求，防止标记层自己变成误导源）：

1. ``depends_on_source``：金额虽然由引擎重算，但计算基数里混进了源表值的项，
   必须打 ``True``。典型是 ``measure_override`` 生效时的
   ``税前工程造价`` / ``税金`` / ``费用合计`` —— 它们不是独立复算。
2. ``summary()`` **只接受互斥项**（分部分项 / 措施费 / 其他项目 / 规费）。
   ``税前工程造价`` / ``税金`` / ``费用合计`` 是同一笔钱的汇总层级，
   混进来会把同一笔钱数好几遍；它们会被排除并列入 ``"已排除汇总层级"``，
   其中 ``depends_on_source`` 为 True 的金额另计 ``"含源表依赖项"``，不参与 ``computed占比%``。

用法::

    from tools.engine.provenance import mark, summary

    rows = [mark(1000, "computed", name="分部分项"),
            mark(500, "copied_from_source", "措施费取源表", name="措施费")]
    summary(rows)
    # {'computed': 1000.0, 'copied': 500.0, 'computed占比%': 66.67, '占比提示': '',
    #  '含源表依赖项': 0.0, '源表依赖项': [], '已排除汇总层级': [],
    #  '引用源表项数': 1, '全复算': False}
"""
from __future__ import annotations

__all__ = ["COMPUTED", "COPIED", "SOURCES", "MUTUALLY_EXCLUSIVE", "SUMMARY_LEVELS",
           "mark", "summary"]

COMPUTED = "computed"
COPIED = "copied_from_source"
SOURCES = (COMPUTED, COPIED)

#: 互斥项：彼此相加才等于税前造价，可以直接进 summary 的分子分母
MUTUALLY_EXCLUSIVE = ("分部分项", "措施费", "其他项目", "规费")

#: 汇总层级：同一笔钱的更高层表述，进 summary 会重复计数
SUMMARY_LEVELS = ("税前工程造价", "税金", "费用合计")


def mark(value: float, source: str, note: str = "", *,
         name: str = "", depends_on_source: bool = False) -> dict:
    """给一个出数金额打来源标记。

    value             金额（统一转成 float；``None`` 记为 0.0，但 ``"原值"`` 保留 None 以便区分）
    source            只允许 ``"computed"`` 或 ``"copied_from_source"``，其他一律 ValueError
    note              可选说明（引用源表时建议写清取自哪张表/哪个数）
    name              项名（``分部分项``/``措施费``/``其他项目``/``规费`` 之一才可在 summary 里计入；
                      汇总层级名会在 summary 里被排除并告警式列出）
    depends_on_source 金额由引擎重算、但计算基数含源表值时置 True（如措施费覆盖后的税前/税金/合计）

    返回 ``{"金额": float, "source": str, "note": str, "项": str,
    "depends_on_source": bool, "原值": 原输入}``。
    """
    if source not in SOURCES:
        raise ValueError(
            "source 只能是 %s，收到 %r" % (" / ".join(SOURCES), source))
    return {"金额": float(value or 0), "source": source, "note": str(note or ""),
            "项": str(name or ""), "depends_on_source": bool(depends_on_source),
            "原值": value}


def _is_summary_level(name: str, depends_on_source: bool) -> bool:
    if depends_on_source or name in SUMMARY_LEVELS:
        return True
    return any(tag in name for tag in ("税前", "税金", "费用合计"))


def summary(rows: list[dict]) -> dict:
    """按金额汇总来源占比——**只接受互斥项**。

    输入口径（硬约束）：
    - 互斥项 ``分部分项`` / ``措施费`` / ``其他项目`` / ``规费``：按 source 分入
      ``computed`` 与 ``copied`` 两桶，``computed占比% = computed/(computed+copied)*100``。
    - 未命名行（``"项"`` 为空）视为调用方已声明其为互斥金额，照样计入。
    - 汇总层级 ``税前工程造价`` / ``税金`` / ``费用合计``（或任何带税前/税金/费用合计字样的项）：
      **一律排除**，不参与占比，项名列入 ``"已排除汇总层级"``；其中 ``depends_on_source``
      为 True 的金额按最大口径记入 ``"含源表依赖项"``（不累加嵌套层级）。
    - 其他未知项名：``ValueError``（不认识就不许悄悄算进去）。

    返回 ``{"computed", "copied", "computed占比%", "占比提示", "含源表依赖项",
    "源表依赖项", "已排除汇总层级", "引用源表项数", "全复算"}``。

    ``"含源表依赖项"`` 取被污染项里**最大口径的那一笔**（同一笔钱只计一次，不累加
    税前/税金/合计这种嵌套层级），项名见 ``"源表依赖项"``；它同样不进 ``computed占比%``。

    注意：``computed占比%`` 是按**金额**算的，一项金额为 0 的源表覆盖在占比上看不出来
    （例如措施费被源表 0 替掉时占比仍可能是 100.0）。判定「是否全复算」必须看
    ``"全复算"`` 与 ``"引用源表项数"``，不要只看占比。
    """
    computed = 0.0
    copied = 0.0
    dependent = 0.0
    dependent_names: list[str] = []
    excluded: list[str] = []
    n_copied = 0
    zero_copied = False
    for row in rows or []:
        source = row.get("source")
        if source not in SOURCES:
            raise ValueError(
                "source 只能是 %s，收到 %r" % (" / ".join(SOURCES), source))
        amount = float(row.get("金额") or 0)
        name = str(row.get("项") or "")
        if _is_summary_level(name, bool(row.get("depends_on_source"))):
            excluded.append(name or "(未命名汇总项)")
            if row.get("depends_on_source"):
                dependent_names.append(name or "(未命名汇总项)")
                dependent = max(dependent, amount)
            continue
        if name and name not in MUTUALLY_EXCLUSIVE:
            raise ValueError(
                "summary 只接受互斥项 %s（收到项名 %r）；汇总层级请标注 depends_on_source"
                % (" / ".join(MUTUALLY_EXCLUSIVE), name))
        if source == COPIED:
            copied += amount
            n_copied += 1
            if not amount:
                zero_copied = True
        else:
            computed += amount
    total = computed + copied
    share = round(computed / total * 100.0, 2) if total else 0.0
    caveat = ("存在金额为 0 的源表覆盖项：占比看不出污染，必须看 全复算/引用源表项数"
              if zero_copied else "")
    return {"computed": round(computed, 2), "copied": round(copied, 2),
            "computed占比%": share,
            "占比提示": caveat,
            "含源表依赖项": round(dependent, 2),
            "源表依赖项": dependent_names,
            "已排除汇总层级": excluded,
            "引用源表项数": n_copied,
            "全复算": n_copied == 0 and not dependent_names}
