# -*- coding: utf-8 -*-
"""差额归因：把 ``reconcile()`` 的差额变成可举证的「可能原因」。

## 为什么要这一层

``tools.engine.reconcile`` 已经能说出「差在哪一项」（合盛路：措施费 18,708.75，
造价层面 20,392.54）。但一个数字不是结论：报表读者要知道的是「为什么差」，
而且是能自己复核的那种「为什么」。所以本模块对每个差额行输出::

    {"项", "差额", "口径", "可能原因", "建议", "证据"}

``证据`` 是关键：里面必须写清金额、差异率、阈值、命中的规则，复核人不读代码也能
把这句话重算一遍。写不出这种证据的，一律 ``"待核"``。

## 判定规则（顺序即口径，先命中先返回）

1. ``差额`` 或 ``目标`` 为 None → ``待核``（未对账，没有差异率可算）
2. ``|差额| / |目标| <= 0.1%`` → ``舍入``
3. 项名含「措施」→ ``取费基数不同``（措施费按费率 × 取费基数计取）
4. 项名含「税金」→ ``单价口径不同``（税率 / 计税基数口径）
5. 项名含「规费」→ ``取费基数不同``（规费按（人工费 + 机械费）× 费率计取）
6. **``派生差异``**（Ruling 220）：本项差额能由**其他项**的差额经简单运算精确解释
7. 其余 → ``待核``

顺序是硬约束：措施费只差一分钱时必须判 ``舍入`` 而不是 ``取费基数不同``，
否则「一致」会被误报成「口径错误」。

## 派生差异（第六个值，插在「待核」之前）

为什么要有它：合盛路全复算下 ``税前工程造价`` 差 18,708.75、``费用合计`` 差
20,392.54，两者原先都判 ``待核``。但::

    税前工程造价 = 措施费差额 18,708.75（同额传导，税前不含税）
    费用合计     = 措施费差额 18,708.75 + 税金差额 1,683.79 = 20,392.54  ✓ 逐分闭合

它们**不是两笔不明差额**，是措施费那一笔被 9% 税金放大后的派生结果。把已解的问题
报成未解，审计组长会白追一轮。所以：能精确闭环的判 ``派生差异``，``证据`` 里写明
「等于哪几项、怎么加出来的、残差多少」。

**只做能精确闭环的**（残差 ≤ 0.01）：候选算式只有「其他项的差额之和」，1～3 项，
系数全为 +1。不做「看起来像某个税率」的乘数猜测：能被精确解释的乘数放大，其放大
那一笔（税金）本身就是对账表里的一行，因此已经落在求和里；它不在表里时，税率只是
一个猜测，按纪律仍判 ``待核``。

候选不取同名行（同名行不是「其他项」的证据），也不取差额为 0 的行（0 不解释任何事）。

## 诚实边界（必须知道，别当成 bug）

- 归因是**可能原因**，不是定论。``证据`` 里写的也是「按…归因」，不是「已证实」。
- 规则里没有能产生 ``工程量不同`` 的证据来源：``reconcile()`` 的输出只有金额层级，
  没有单价与工程量明细。它留在枚举里是为了下游口径统一，不是因为本模块能判出来。
  正因如此，项名没命中规则时**不许**猜单价或工程量，只能 ``待核``。
- 目标为 0 时差异率无定义（不做 0 除）。此时跳过规则 2，继续按项名判；
  项名也没命中的记 ``待核``。

## 输入选择

``explain(result)`` 优先用 ``result["全复算各项"]``——那才是真差额的来源
（``"各项"`` 可能因为措施费引用了源表值而被抹平成 0）。没有该键（或为空）时
退回 ``"各项"``。整个函数只读，不改调用方的 result。

## 口径必须跟着数字走（终审补修问题 2，2026-12-03）

选哪一组行就是选**口径**，所以每条记录都带 ``"口径"`` 字段：

- ``"全复算"``——差额取自 ``全复算各项``（措施费按引擎自算值，不引用源表覆盖值）
- ``"含覆盖"``——差额取自 ``各项``（措施费按源表覆盖值参与的账）

为什么非得写出来：``demo_week`` 的摘要在同一段里给出第 2 步「合计差额 0.00」
（含覆盖）与第 3 步「最大差额 20,392.54」（全复算）。两个数口径不同却一个字不说，
读的人只能得出结论「系统自相矛盾」。口径是数字的一部分，不是注释。

做法选了「加字段」而不是「改返回结构为 {口径, 明细}」：``explain()`` 的返回是
``list[dict]``，改结构会破坏所有 `for row in explain(...)` 的调用方（``demo_week``
与后续报表），而口径对每一行都成立，逐行标注信息量相同、破坏面为零。
"""
from __future__ import annotations

import math
from decimal import Decimal

__all__ = [
    "explain",
    "classify",
    "REASONS",
    "SUGGESTIONS",
    "TOLERANCE",
    "PENDING",
    "ROUNDING",
    "PRICE",
    "QUANTITY",
    "BASE",
    "DERIVED",
    "CALIBERS",
    "CALIBER_FULL",
    "CALIBER_WITH_OVERRIDE",
]

#: 舍入阈值：|差额| / |目标| 落在 0.1%（含等号）以内判「舍入」
TOLERANCE = 0.001

#: 派生差异的闭环容差：几笔差额相加后与本项差额的差必须 ≤ 一分钱
DERIVED_TOL = 0.01

#: 归因枚举（六值，闭集；新词会破坏下游报表口径）
ROUNDING = "舍入"
PRICE = "单价口径不同"
#: 保留为下游口径统一，**当前未启用**：``reconcile()`` 的输出只有金额层级，
#: 没有单价与工程量明细，没有任何证据能把差额判到「工程量不同」，硬判就是猜。
#: 因此 classify() 里没有产出该值的分支（由 test_quantity_reason_is_declared_unreachable_today
#: 遍历探测钉住）。将来要启用，先让输入带上工程量证据，再改那条测试。
QUANTITY = "工程量不同"
BASE = "取费基数不同"
#: 本项差额由其他项差额精确解释（如「措施费差额 + 其税金放大」），不是独立差异源。
#: 判定要用整表证据，所以只在 ``explain()`` 拿得到其他行时才可能命中。
DERIVED = "派生差异"
PENDING = "待核"
REASONS = (ROUNDING, PRICE, QUANTITY, BASE, DERIVED, PENDING)

#: 差额口径（闭集两值）：这批差额取自哪一组行。**逐行返回，不许留给读者猜**。
#: ``全复算`` = ``result["全复算各项"]``（措施费按引擎自算值）；
#: ``含覆盖`` = ``result["各项"]``（措施费按源表覆盖值参与的账）。
CALIBER_FULL = "全复算"
CALIBER_WITH_OVERRIDE = "含覆盖"
CALIBERS = (CALIBER_FULL, CALIBER_WITH_OVERRIDE)

#: 每种可能原因的下一步（都可执行，不含「大概就是这样」）
SUGGESTIONS = {
    ROUNDING: "无需处理：差异在分位舍入容差内，不影响结论，报表注明「分位舍入」即可。",
    PRICE: "核对税率与计税基数：税率版本、含税/不含税口径、计税基数是否与源表一致，"
           "按项重算一遍税金。",
    QUANTITY: "退回清单层核对工程量与定额消耗量，按单位工程逐条比对综合单价合价。",
    BASE: "核对取费基数与费率：按专业拆分基数（人工费/人工费+机械费/是否含管理费利润），"
          "与源表费率表逐条比对，确认基数口径差异落在哪个专业。",
    DERIVED: "无需单独追因：该项差额已由证据列出的其他项逐分解释，按那些项的结论处理即可；"
             "若那些项本身尚未定性，先定性它们。",
    PENDING: "补证据再定性：取源表该项的单价、工程量、取费基数明细后重算；"
             "证据不足前不要按金额接近选一个原因。",
}


# ============================================================ 小工具


def _num(value) -> float | None:
    """宽松取数：None / 布尔 / 非数字串 / NaN / inf 一律当「没有值」。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        out = float(value)
    elif isinstance(value, str):
        text = value.replace(",", "").replace("，", "").strip()
        if not text:
            return None
        try:
            out = float(text)
        except ValueError:
            return None
    else:
        return None
    return out if math.isfinite(out) else None


def _money(value: float | None) -> str:
    """金额千分位两位小数；None 写字面量，别让读者以为是 0。"""
    return "None" if value is None else format(float(value), ",.2f")


def _pct(ratio: float) -> str:
    """差异率：小于 0.01% 时多给两位，免得把 0.0010% 印成 0.00%。"""
    percent = ratio * 100.0
    if percent and abs(percent) < 0.01:
        return "%.4f%%" % percent
    return "%.2f%%" % percent


def _rate(diff: float | None, target: float | None) -> float | None:
    """|差额| / |目标|；目标为 0 时无定义（差额为 0 视为无差异，返回 0.0）。"""
    if diff is None or target is None:
        return None
    if target == 0:
        return 0.0 if diff == 0 else None
    return abs(diff) / abs(target)


def _threshold_text(ratio: float | None) -> str:
    if ratio is None:
        return "差异率无定义（目标为 0.00，无法计算）"
    return "差异率 %s" % _pct(ratio)


# ============================================================ 派生差异


def _find_derivation(diff: float, others) -> tuple[str, float] | None:
    """在「其他项的差额」里找一条能精确加出本项差额的算式。

    返回 ``(算式文本, 残差)``；找不到返回 ``None``。候选只有「1～3 项之和」，
    系数全为 +1，残差必须 ≤ ``DERIVED_TOL``（一分钱）。

    为什么不做「× 税率」：能被精确解释的乘数放大，放大出来的那一笔（税金）本身
    就是对账表里的一行，因此已经落在求和里（20,392.54 = 18,708.75 + 1,683.79）；
    它在表里不存在时，税率只能靠猜，按纪律不做。
    """
    cands = [(n, d) for n, d in others
             if d is not None and abs(float(d)) > DERIVED_TOL and n]
    n = len(cands)
    for i in range(n):
        nm, d = cands[i]
        if abs(diff - d) <= DERIVED_TOL:
            return ("%s（%s）" % (_money(d), nm), round(diff - d, 2))
    for i in range(n):
        n1, d1 = cands[i]
        for j in range(i + 1, n):
            n2, d2 = cands[j]
            total = d1 + d2
            if abs(diff - total) <= DERIVED_TOL:
                return ("%s（%s）+ %s（%s）" % (_money(d1), n1, _money(d2), n2),
                        round(diff - total, 2))
    for i in range(n):
        n1, d1 = cands[i]
        for j in range(i + 1, n):
            n2, d2 = cands[j]
            for k in range(j + 1, n):
                n3, d3 = cands[k]
                total = d1 + d2 + d3
                if abs(diff - total) <= DERIVED_TOL:
                    return ("%s（%s）+ %s（%s）+ %s（%s）"
                            % (_money(d1), n1, _money(d2), n2, _money(d3), n3),
                            round(diff - total, 2))
    return None


# ============================================================ 单行归因


def classify(name: str, diff: float | None, target: float | None,
             others=None) -> tuple[str, str]:
    """单行归因 → ``(可能原因, 证据)``。规则顺序见模块文档，先命中先返回。

    ``others`` 是整表里「其他项」的 ``[(项名, 差额), ...]``，只用于规则 6
    （派生差异）；不给就跳过该规则（单行输入没有别人的差额，本来就解释不了）。
    """
    name = (name or "").strip()

    # —— 规则 1：未对账。没有目标值就没有差异率，任何判断都是猜。
    if target is None:
        return PENDING, ("目标为 None（源表未给该值），差额无法计算：未对账项不做归因，"
                         "按待核处理。")
    if diff is None:
        return PENDING, ("差额为 None（目标 %s 在、但差额未算出），无差异率可算，"
                         "按待核处理。" % _money(target))

    ratio = _rate(diff, target)
    over = ratio is not None and ratio > TOLERANCE

    # —— 规则 2：舍入。先于项名规则，否则「一致」会被误报成口径错误。
    if ratio is not None and ratio <= TOLERANCE:
        if diff == 0:
            return ROUNDING, ("差额 %s / 目标 %s = 0.00%%，两项相等，无实质差异，"
                              "落在 0.1%% 舍入容差内。" % (_money(diff), _money(target)))
        return ROUNDING, ("差额 %s / 目标 %s = %s ≤ 0.1%%（舍入阈值），"
                          "差异在分位舍入容差内。"
                          % (_money(diff), _money(target), _pct(ratio)))

    head = ("差额 %s / 目标 %s，%s" % (_money(diff), _money(target), _threshold_text(ratio)))
    gate = ("超过 0.1% 舍入阈值" if over else "已排除舍入")

    # —— 规则 3：措施费「费率 × 取费基数」，差在基数或费率口径。
    if "措施" in name:
        return BASE, ("%s，%s；项名「%s」含「措施」，措施费按费率×取费基数计取，"
                      "按取费基数/费率口径差异归因（本次全复算未引用源表措施费）。"
                      % (head, gate, name))

    # —— 规则 4：税金随税率与计税基数变，是单价（税率）口径问题。
    #     必须先于规则 5 的规费判定：项名可能同时含两个词（如「规费及税金」），
    #     裁定顺序是 措施 → 税金 → 规费，先命中先返回。评审 fix 1 前这里反过，
    #     导致「规费及税金」被判成取费基数不同，与 docstring 规则 4/5 自相矛盾。
    if "税金" in name:
        return PRICE, ("%s，%s；项名「%s」含「税金」，税金由税率与计税基数决定，"
                       "按税率/计税基数口径不同归因。" % (head, gate, name))

    # —— 规则 5：规费按（人工费 + 机械费）× 费率计取，同样落在取费基数上。
    if "规费" in name:
        return BASE, ("%s，%s；项名「%s」含「规费」，规费按（人工费+机械费）×费率计取，"
                      "按取费基数/费率口径差异归因。" % (head, gate, name))

    # —— 规则 6：派生差异。本项差额若能由**其他项**的差额精确加出来，就不是独立
    #     差异源（合盛路：税前 = 措施费差；费用合计 = 措施费差 + 税金差）。
    #     判「待核」等于把已解的问题报成未解，审计组长会白追一轮。
    #     只认逐分闭合的算式，验不出来的继续往下走判待核。
    if others:
        found = _find_derivation(diff, others)
        if found is not None:
            expr, residual = found
            return DERIVED, (
                "%s，%s；本项差额 %s 可由其他项差额精确加出：%s = %s（残差 %s ≤ %.2f），"
                "判「派生差异」——它不是独立的差异源，各项自身的结论才是要追的。"
                % (head, gate, _money(diff), expr, _money(diff), _money(residual),
                   DERIVED_TOL))

    # —— 规则 7：证据不足。reconcile 只有金额层级，分不出单价还是工程量。
    return PENDING, ("%s，%s；项名「%s」不在措施/税金/规费之列、差额也不能由其他项"
                     "精确加出，而 reconcile 输出只有金额层级、没有单价与工程量明细，"
                     "无法区分单价口径与工程量差异，证据不足记待核。" % (head, gate, name))


# ============================================================ 入口


def _pick_rows(result) -> tuple[list, str]:
    """选行并**同时**给出这批行的口径：``(rows, 口径)``。

    口径不是装饰：``全复算各项`` 与 ``各项`` 的差额可以差一个数量级（合盛路 20,392.54
    vs 0.00），拿哪一组必须跟着数字一起交出去，否则下游只能猜。
    取不到行时口径返回空串（``explain()`` 那时直接返回空表，不产出无口径的记录）。
    """
    if not isinstance(result, dict):
        return [], ""
    for key, caliber in (("全复算各项", CALIBER_FULL), ("各项", CALIBER_WITH_OVERRIDE)):
        rows = result.get(key)
        if isinstance(rows, list) and rows:
            return [r for r in rows if isinstance(r, dict)], caliber
    return [], ""


def explain(result: dict) -> list[dict]:
    """对 ``reconcile()`` 的输出逐项归因。

    返回 ``[{"项", "差额", "口径", "可能原因", "建议", "证据"}, ...]``，顺序与输入行一致，
    行数不丢不增（未对账的行也在，记 ``待核``）。

    ``口径`` 逐行写清这批差额是哪个账算出来的（``全复算`` / ``含覆盖``，见模块文档）；
    不知道口径的差额等于没对账 —— 所以这一格永不留空。

    传空/缺键/非 dict 时返回空表；不改动 ``result``。
    """
    rows, caliber = _pick_rows(result)
    if not rows:
        return []
    out = []
    # 整表差额快照（先都算好，避免逐行重复解析）
    snapshot = []
    for r in rows:
        raw = _num(r.get("差额"))
        snapshot.append((str(r.get("项") or "").strip(),
                         None if raw is None else round(raw, 2)))
    for idx, row in enumerate(rows):
        name, diff = snapshot[idx]
        target = _num(row.get("目标"))
        # 「其他项」：不同名、不同行。同名行不算证据（对账表里项名本就唯一，
        # 探针里重复同名时更不能互相解释成派生）。
        others = [p for k, p in enumerate(snapshot) if k != idx and p[0] != name]
        reason, evidence = classify(name, diff, target, others=others)
        out.append({
            "项": name,
            "差额": diff,
            "口径": caliber,
            "可能原因": reason,
            "建议": SUGGESTIONS[reason],
            "证据": evidence,
        })
    return out
