# -*- coding: utf-8 -*-
"""差额归因（``tools.engine.diff_cause``）验收：把差额变成可举证的结论。

## 为什么要有这一层

Task 3（``tools.engine.reconcile``）已经算出三个数：含覆盖 0.00、全复算 18,708.75、
工程造价层面 20,392.54。但「18,708.75」本身不是结论——它只说明「差在哪一项」，
没说「为什么差」。本任务把每个差额变成一条带**依据**的判断，并且：

1. **`可能原因` 只用六值枚举**：``舍入`` / ``单价口径不同`` / ``工程量不同`` /
   ``取费基数不同`` / ``派生差异`` / ``待核``。新增词就是破坏下游报表口径。
2. **判定按固定顺序，先命中先返回**（顺序本身是口径，不许实现者随手调换）：
   差额或目标为 None → 待核；|差额|/|目标| ≤ 0.1% → 舍入；项名含「措施」→
   取费基数不同；项名含「税金」→ 单价口径不同；项名含「规费」→ 取费基数不同；
   其余 → 待核。
3. **每条必须带 `证据`**：写清判断依据（金额、差异率、阈值、项名），
   让复核人不必读代码就能自己重算一遍。
4. **诚实原则**：归因是「可能原因」，不是定论。证据不足一律 ``待核``，
   不许拿一个「看起来像」的原因填上。

## 实测数（2026-12-02，``./.venv/Scripts/python.exe`` Python 3.12.15）

``reconcile(HESHENGLU_PROJECT)`` 全复算序（措施费不覆盖）::

    分部分项   9,083,195.18  目标 9,083,195.18  差       0.00  → 舍入
    措施费       134,530.40  目标   115,821.65  差  18,708.75  → 取费基数不同
    其他项目           0.00  目标        None    差      None  → 待核（未对账）
    规费         217,391.32  目标   217,391.32  差       0.00  → 舍入
    税前工程造价 9,435,116.90 目标 9,416,408.15 差  18,708.75  → 派生差异（= 措施费差）
    税金         849,160.52  目标   847,476.73  差   1,683.79  → 单价口径不同
    费用合计    10,284,277.42 目标 10,263,884.88 差 20,392.54  → 派生差异（= 措施费差+税金差）

工程造价那一层的 20,392.54 不是新的差异，是措施费差额被 9% 税率放大::

    18,708.75 + round(18,708.75 × 9%, 2) = 18,708.75 + 1,683.79 = 20,392.54  ✓

这条恒等式是本任务最硬的证据：造价层面的差可以逐分拆回「措施费一项 + 它的税金放大」，
不存在第二个未知差异源。
"""
from __future__ import annotations

import pytest

from tests.fixtures_heshenglu import HESHENGLU_PROJECT

#: 金额断言容差（源表金额保留两位小数）
TOL = 0.02

#: 裁定枚举（测试里独立写死，不 import 实现里的常量——否则实现改词测试跟着改，等于没测）
REASONS = ("舍入", "单价口径不同", "工程量不同", "取费基数不同", "派生差异", "待核")

#: 每条输出必须有的键
FIELDS = ("项", "差额", "可能原因", "建议", "证据")


# ============================================================ Step 1 的原始用例


def test_explain_classifies_price_vs_quantity():
    """brief 原始用例：任何一条输出都必须落在五值枚举里。"""
    r = {"各项": [{"项": "分部分项", "算得": 100.0, "目标": 110.0, "差额": -10.0,
                   "source": "computed"}]}
    out = __import__("tools.engine.diff_cause", fromlist=["explain"]).explain(r)
    assert out[0]["可能原因"] in ("舍入", "单价口径不同", "工程量不同", "取费基数不同", "待核")


# ============================================================ 输出结构


def test_every_row_carries_five_fields():
    """每条必须是 {项, 差额, 可能原因, 建议, 证据}，一个都不能少。"""
    from tools.engine.diff_cause import explain

    r = {"各项": [
        {"项": "措施费", "算得": 134.0, "目标": 115.0, "差额": 19.0, "source": "computed"},
    ]}
    out = explain(r)
    assert len(out) == 1
    for key in FIELDS:
        assert key in out[0], key
    assert isinstance(out[0]["证据"], str) and out[0]["证据"].strip()
    assert isinstance(out[0]["建议"], str) and out[0]["建议"].strip()


def test_evidence_has_no_format_residue():
    """证据是给人读的：不许漏出 ``%%`` 这种格式化残渣。"""
    from tools.engine.diff_cause import explain

    r = {"各项": [
        {"项": "措施费", "算得": 134.0, "目标": 115.0, "差额": 19.0, "source": "computed"},
        {"项": "税金", "算得": 200.0, "目标": 190.0, "差额": 10.0, "source": "computed"},
        {"项": "规费", "算得": 50.0, "目标": 40.0, "差额": 10.0, "source": "computed"},
        {"项": "分部分项", "算得": 100.0, "目标": 110.0, "差额": -10.0, "source": "computed"},
        {"项": "其他项目", "算得": 0.0, "目标": None, "差额": None, "source": "computed"},
    ]}
    for row in explain(r):
        assert "%%" not in row["证据"], row["证据"]
        assert "%%" not in row["建议"], row["建议"]


def test_reasons_never_escape_enum():
    """枚举闭包：混合一批项名/差额，可能原因必须全在五值里。"""
    from tools.engine.diff_cause import explain

    r = {"各项": [
        {"项": "分部分项", "算得": 100.0, "目标": 110.0, "差额": -10.0, "source": "computed"},
        {"项": "措施费", "算得": 1.0, "目标": 1.0, "差额": 0.0004, "source": "computed"},
        {"项": "税金", "算得": 200.0, "目标": 190.0, "差额": 10.0, "source": "computed"},
        {"项": "规费", "算得": 50.0, "目标": 40.0, "差额": 10.0, "source": "computed"},
        {"项": "其他项目", "算得": 0.0, "目标": None, "差额": None, "source": "computed"},
    ]}
    out = explain(r)
    assert {x["可能原因"] for x in out} <= set(REASONS)
    assert len(out) == 5                                    # 每条都出，不静默丢行


# ============================================================ 规则逐条


def test_missing_target_is_pending():
    """目标为 None（源表没给该值）= 未对账，不是「差为 0」，只能记待核。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 134530.40, "目标": None, "差额": None,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "待核"
    assert out[0]["差额"] is None
    assert "None" in out[0]["证据"] or "目标" in out[0]["证据"]


def test_missing_diff_is_pending():
    """差额为 None 时同样无法算差异率 → 待核。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 134530.40, "目标": 115821.65, "差额": None,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "待核"


def test_small_ratio_is_rounding():
    """|差额|/|目标| ≤ 0.1% → 舍入（0.1% 是裁定阈值，边界含等号）。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "分部分项", "算得": 1000.01, "目标": 1000.00, "差额": 0.01,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "舍入"
    assert "0.1%" in out[0]["证据"]

    # 边界：差额恰好 0.1%（=1.00 / 1000.00）仍算舍入
    edge = explain({"各项": [
        {"项": "分部分项", "算得": 1001.00, "目标": 1000.00, "差额": 1.00,
         "source": "computed"}]})
    assert edge[0]["可能原因"] == "舍入"


def test_rounding_wins_over_name_rule():
    """顺序证明：措施费只差 1 分时判舍入，不许被项名规则抢走。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 115821.66, "目标": 115821.65, "差额": 0.01,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "舍入"


def test_measure_fee_is_base_rule():
    """措施费 16.15% 的差 → 取费基数不同，且证据要写全金额/差异率/阈值/项名。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 134530.40, "目标": 115821.65, "差额": 18708.75,
         "source": "computed"}]})
    ev = out[0]["证据"]
    assert out[0]["可能原因"] == "取费基数不同"
    assert "18,708.75" in ev                                # 差额
    assert "115,821.65" in ev                               # 目标
    assert "16.15%" in ev                                   # 差异率
    assert "0.1%" in ev                                     # 阈值
    assert "措施" in ev                                     # 命中的项名规则


def test_tax_fee_is_price_rule():
    """税金差 0.20%（>0.1%）→ 单价口径不同（税率/计税基数）。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "税金", "算得": 849160.52, "目标": 847476.73, "差额": 1683.79,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "单价口径不同"
    assert "税金" in out[0]["证据"]


def test_guifei_is_base_rule():
    """规费差 >0.1% → 取费基数不同（规费按人工费+机械费×费率）。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "规费", "算得": 250000.00, "目标": 217391.32, "差额": 32608.68,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "取费基数不同"
    assert "规费" in out[0]["证据"]


def test_unknown_name_with_big_gap_is_pending():
    """诚实原则：项名没命中任何规则、差异率又超阈值 → 待核，不许猜单价或工程量。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "分部分项", "算得": 100.0, "目标": 110.0, "差额": -10.0,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "待核"
    assert "待核" in out[0]["证据"]
    # 待核的建议必须指向「补证据」，不许指向「按某个原因处理」
    assert "补" in out[0]["建议"]


def test_zero_target_does_not_crash():
    """目标为 0 时差异率无定义：不许 ZeroDivisionError，也不许凭空判舍入。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 100.0, "目标": 0.0, "差额": 100.0,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "取费基数不同"          # 项名规则照常生效
    assert "0.1%" not in out[0]["证据"] or "无法" in out[0]["证据"]

    zero = explain({"各项": [
        {"项": "其他项目", "算得": 0.0, "目标": 0.0, "差额": 0.0,
         "source": "computed"}]})
    assert zero[0]["可能原因"] == "舍入"                 # 0/0 视为无差异


# ============================================================ 全复算口径优先


def test_full_recompute_rows_take_priority():
    """有 `全复算各项` 时优先用它：那才是真差额，`各项` 可能被覆盖抹平。"""
    from tools.engine.diff_cause import explain

    r = {
        "各项": [{"项": "措施费", "算得": 115821.65, "目标": 115821.65,
                  "差额": 0.0, "source": "copied_from_source"}],
        "全复算各项": [{"项": "措施费", "算得": 134530.40, "目标": 115821.65,
                        "差额": 18708.75, "source": "computed"}],
    }
    out = explain(r)
    assert len(out) == 1                                  # 用的不是「各项」
    assert out[0]["差额"] == pytest.approx(18708.75, abs=TOL)
    assert out[0]["可能原因"] == "取费基数不同"


def test_falls_back_to_rows_without_full_key():
    """没有 `全复算各项` 就走 `各项`；空/缺键返回空表，不抛。"""
    from tools.engine.diff_cause import explain

    r = {"各项": [{"项": "税金", "算得": 849160.52, "目标": 847476.73,
                   "差额": 1683.79, "source": "computed"}]}
    assert explain(r)[0]["可能原因"] == "单价口径不同"
    assert explain({}) == []
    assert explain({"各项": []}) == []
    assert explain({"全复算各项": []}) == []


def test_explain_does_not_mutate_input():
    """只读：归因是旁路分析，不许改调用方的 result。"""
    import copy

    from tools.engine.diff_cause import explain

    r = {"各项": [{"项": "措施费", "算得": 134530.40, "目标": 115821.65,
                   "差额": 18708.75, "source": "computed"}]}
    before = copy.deepcopy(r)
    explain(r)
    assert r == before


# ============================================================ 真实数据回归（合盛路）


def test_heshenglu_attribution_makes_sense():
    """合盛路真实数据：归因结论要对得上 Task 3 的三个差额。"""
    from tools.engine.diff_cause import explain
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT)
    assert r["全复算差额"] == pytest.approx(18708.75, abs=TOL)
    assert r["全复算工程造价差额"] == pytest.approx(20392.54, abs=TOL)

    out = explain(r)
    by = {x["项"]: x for x in out}

    # 1) 全复算七行全出，不丢行
    assert len(out) == len(r["全复算各项"]) == 7

    # 2) 主差：措施费 18,708.75 → 取费基数不同
    assert by["措施费"]["可能原因"] == "取费基数不同"
    assert by["措施费"]["差额"] == pytest.approx(18708.75, abs=TOL)
    assert "18,708.75" in by["措施费"]["证据"]

    # 3) 税金 1,683.79 → 单价口径不同；规费/分部分项一致 → 舍入
    assert by["税金"]["可能原因"] == "单价口径不同"
    assert by["规费"]["可能原因"] == "舍入"
    assert by["分部分项"]["可能原因"] == "舍入"

    # 4) 未对账：证据不足，记待核
    assert by["其他项目"]["可能原因"] == "待核"
    assert by["其他项目"]["差额"] is None

    # 4b) 汇总层不是「两笔不明差额」：18,708.75 + 1,683.79 = 20,392.54 已逐分闭环。
    #     判「待核」等于把已解的问题报成未解，审计组长会白追一轮（Ruling 220 推翻）。
    assert by["税前工程造价"]["可能原因"] == "派生差异"
    assert "18,708.75" in by["税前工程造价"]["证据"]
    assert "措施费" in by["税前工程造价"]["证据"]
    assert by["费用合计"]["可能原因"] == "派生差异"
    assert "18,708.75" in by["费用合计"]["证据"]
    assert "1,683.79" in by["费用合计"]["证据"]
    assert "残差 0.00" in by["费用合计"]["证据"]

    # 5) 枚举闭包
    assert {x["可能原因"] for x in out} <= set(REASONS)


def test_guifei_then_tax_combo_follows_tax_rule():
    """裁定顺序是 措施 → 税金 → 规费：名同时含「规费」与「税金」时，税金先判。

    评审实测缺陷（fix 1）：`classify` 里规费分支排在税金分支之前，项名「规费及税金」
    被判成「取费基数不同」，与模块 docstring 规则 4（税金→单价口径）/ 规则 5
    （规费→取费基数）的顺序自相矛盾——实现与自述的裁定顺序必须一致，
    否则同一份口径按代码走和按文档走会给出两个答案。
    """
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "规费及税金", "算得": 1063900.00, "目标": 1064000.00, "差额": -10000.0,
         "source": "computed"}]})
    assert out[0]["可能原因"] == "单价口径不同"
    assert "税金" in out[0]["证据"]
    assert "0.94%" in out[0]["证据"]                      # 10,000/1,064,000 = 0.94% > 0.1%


def test_quantity_reason_is_declared_unreachable_today():
    """`工程量不同` 必须是「声明在枚举里、当前不可达」——用遍历探测钉死这一点。

    为什么要有这条：`QUANTITY` 只作为枚举值存在，没有任何分支能产出它（输入只有
    金额，没有单价与工程量明细，硬判才是猜）。这本身是诚实的，但**没有测试守着**：
    将来谁加了一条「差额大就判工程量」的分支，口径就悄悄变了，评审也看不出。
    所以这里把「当前可达集合 = 四种原因」当成断言，动这条规则得先改这份测试。
    """
    from tools.engine.diff_cause import QUANTITY, REASONS, explain

    names = ("分部分项", "措施费", "税金", "规费", "规费及税金",
             "税前工程造价", "费用合计", "其他项目")
    pairs = [
        (0.0, 100.0), (0.0004, 1.0), (0.01, 1000.0), (1.0, 1000.0),
        (1.001, 1000.0), (-10.0, 100.0), (18708.75, 115821.65), (1683.79, 847476.73),
        (100.0, 0.0), (0.0, 0.0), (None, 100.0), (100.0, None),
        (None, None), (2.0, 1.0), (0.5, 3.0), (-18708.75, 115821.65),
    ]

    reached = set()
    for name in names:
        rows = [{"项": name, "算得": 0.0,
                 "目标": target, "差额": diff, "source": "computed"}
                for diff, target in pairs]
        reached |= {x["可能原因"] for x in explain({"各项": rows})}

    # 1) 探测本身要有效：8 项名 × 16 组差额/目标 = 128 次判定，覆盖四种在用的原因
    assert reached == {"舍入", "单价口径不同", "取费基数不同", "待核"}, reached
    # 1b) 「派生差异」要拿**其他项**的差额才判得出来，本探测每批行同名 → 不可达。
    #     它是整表层面的判断，不是靠单行金额就能命中的第五条规则，这条守住这一点。
    assert "派生差异" not in reached
    # 2) 工程量不同：声明在枚举里（下游口径统一），但当前没有任何证据来源 → 不可达
    assert QUANTITY in REASONS
    assert QUANTITY not in reached
    assert "工程量不同" not in reached


def test_project_level_gap_decomposes_without_residue():
    """造价层面 20,392.54 = 措施费差 18,708.75 + 其税金放大 1,683.79，残差 0。

    这是「差在哪」的闭环证明：没有第二个未知差异源。
    """
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT)
    by = {x["项"]: x for x in r["全复算各项"]}
    measure_gap = by["措施费"]["差额"]
    tax_gap = by["税金"]["差额"]
    assert measure_gap + tax_gap == pytest.approx(r["全复算工程造价差额"], abs=TOL)
    assert round(measure_gap * 0.09, 2) == pytest.approx(tax_gap, abs=TOL)


def test_measure_fee_base_is_labor_cost():
    """「取费基数不同」这条归因的证据前提：措施费确实是「基数 × 费率」算出来的。

    分专业实测（2017 口径）：措施费 = 人工费 × 专业费率，三个专业分毫不差::

        市政建筑  700,000.00 × 16.50% = 115,500.00
        建筑      100,000.00 × 17.63% =  17,630.00
        市政安装   12,000.00 × 11.67% =   1,400.40
        合计                          134,530.40   ✓ 等于全复算措施费

    这条把「取费基数不同」从「按项名猜」变成「有算式支撑」：措施费随基数和费率走，
    而源表 115,821.65 比它低 18,708.75（16.15%），所以差异只可能落在基数或费率口径上。
    注意**不能**再往下断言是基数还是费率——五值枚举把这二者并进「取费基数不同」，
    而源表没给分专业措施费，分不出落在哪个专业。那一步是待核，不是结论。
    """
    from tools.engine import fee_engine

    rates = {"市政建筑": 0.165, "建筑": 0.1763, "市政安装": 0.1167}
    total = 0.0
    for unit, (name, rate) in zip(HESHENGLU_PROJECT["units"], rates.items()):
        out = fee_engine.compute_multi(
            [unit], tax_mode="一般计税", region="在市区",
            tax_rate_override=9.0, standard="2017", bill_includes_manage=True)
        measure = out["provenance"]["措施费"]["金额"]
        assert measure == pytest.approx(unit["人工费"] * rate, abs=TOL), name
        total += measure

    assert total == pytest.approx(134530.40, abs=TOL)       # = 引擎全复算措施费
    assert total - 115821.65 == pytest.approx(18708.75, abs=TOL)


# ============================================================ 派生差异（Ruling 220）


def test_derived_gap_is_explained_by_other_rows():
    """能由其他项差额精确加出的，判「派生差异」，并把算式逐项写进证据。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 134530.40, "目标": 115821.65, "差额": 18708.75,
         "source": "computed"},
        {"项": "税金", "算得": 849160.52, "目标": 847476.73, "差额": 1683.79,
         "source": "computed"},
        {"项": "费用合计", "算得": 10284277.42, "目标": 10263884.88, "差额": 20392.54,
         "source": "computed"},
    ]})
    by = {x["项"]: x for x in out}
    assert by["措施费"]["可能原因"] == "取费基数不同"      # 先命中的项名规则不被抢走
    assert by["税金"]["可能原因"] == "单价口径不同"
    assert by["费用合计"]["可能原因"] == "派生差异"
    ev = by["费用合计"]["证据"]
    assert "18,708.75" in ev and "1,683.79" in ev and "20,392.54" in ev
    assert "措施费" in ev and "税金" in ev
    assert "残差 0.00" in ev
    # 建议必须指向「按那些项处理」，不是「补证据再定性」——它已经解了
    assert "追因" in by["费用合计"]["建议"]


def test_derived_needs_exact_closure():
    """闭合不上就仍是「待核」：差一分钱也不许判派生，「看起来像」不是闭环。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "措施费", "算得": 134530.40, "目标": 100000.00, "差额": 34530.40,
         "source": "computed"},
        {"项": "费用合计", "算得": 10284277.42, "目标": 10263884.88, "差额": 20392.54,
         "source": "computed"},
    ]})
    by = {x["项"]: x for x in out}
    assert by["费用合计"]["可能原因"] == "待核"
    assert "派生" not in by["费用合计"]["可能原因"]


def test_derived_single_row_input_still_pending():
    """只有一行时没有「其他项」可借，派生差异不可能命中——仍按证据不足记待核。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [
        {"项": "费用合计", "算得": 10284277.42, "目标": 10263884.88,
         "差额": 20392.54, "source": "computed"}]})
    assert out[0]["可能原因"] == "待核"


# ============================================================ 终审补修（问题 2）
# `explain()` 用全复算口径，但返回里没有口径字段
#
# 实测旧行为（2026-12-03）：每条只有 项/差额/可能原因/建议/证据 五个字段，
# 传含「全复算各项」的 result 时确实优先用了全复算（对的），但**一个字都没说**
# 这些差额是全复算口径。于是 demo 摘要第 2 步「合计差额 0.00」（含覆盖）与
# 第 3 步「最大差额 20,392.54」（全复算）并排出现，没有口径标注 —— 读者只能
# 读成系统自相矛盾。裁定做法 a：每条加「口径」字段，不改返回结构。


def test_explain_records_carry_caliber_full_recompute():
    """有「全复算各项」时：用全复算，且每条记录自报「全复算」。"""
    from tools.engine.diff_cause import explain

    r = {"各项": [{"项": "措施费", "算得": 115821.65, "目标": 115821.65,
                   "差额": 0.0, "source": "copied_from_source"}],
         "全复算各项": [{"项": "措施费", "算得": 134530.40, "目标": 115821.65,
                        "差额": 18708.75, "source": "computed"}]}
    out = explain(r)
    assert out[0]["差额"] == pytest.approx(18708.75, abs=TOL)   # 仍优先全复算
    assert out[0]["口径"] == "全复算"


def test_explain_records_carry_caliber_when_falling_back():
    """退回「各项」时口径要跟着改口，不能沿用上一个标签。"""
    from tools.engine.diff_cause import explain

    out = explain({"各项": [{"项": "税金", "算得": 849160.52, "目标": 847476.73,
                             "差额": 1683.79, "source": "computed"}]})
    assert out[0]["口径"] == "含覆盖"


def test_explain_caliber_is_one_of_two_and_never_empty():
    """口径是闭集两值，且永远不许空着（空着等于又回到「没说」）。"""
    from tools.engine.diff_cause import explain

    for r in ({"各项": [{"项": "规费", "目标": 1.0, "差额": 0.0}]},
              {"全复算各项": [{"项": "规费", "目标": 1.0, "差额": 0.0}],
               "各项": [{"项": "规费", "目标": 1.0, "差额": 0.0}]}):
        out = explain(r)
        assert out and out[0]["口径"] in ("全复算", "含覆盖"), out


def test_heshenglu_explain_is_labelled_full_recompute():
    """真实数据回归：合盛路七行全部标「全复算」，与 demo 第 2 步的 0.00 区分得开。"""
    from tools.engine.diff_cause import explain
    from tools.engine.reconcile import reconcile

    r = reconcile(HESHENGLU_PROJECT)
    out = explain(r)
    assert len(out) == 7
    assert {x["口径"] for x in out} == {"全复算"}
