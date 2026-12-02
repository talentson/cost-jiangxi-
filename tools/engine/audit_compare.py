# -*- coding: utf-8 -*-
"""送审 vs 审定对比（审计型）：逐清单审减额、审减率、缺项识别与 TOP 榜。

编制型链路回答「这份预算怎么算出来」；本模块回答审计人员的问题
「审定比送审少了多少、少在哪几条、我该先看哪一条」。

口径（写死在这里，不随调用方变）
--------------------------------
1. ``审减额 = 送审金额 - 审定金额``，**一律带符号**：正数=审减（少给钱），
   负数=审增（多给钱）。**字段值与合计都不取绝对值**——审计要看方向，
   取绝对值会把审增伪装成审减，把「该追的钱」写成「省下的钱」。
   唯一按「量级」处理的是 TOP 排序键（见 :func:`_rank_key`），它只决定名次，
   不碰字段值。
2. ``审减率% = 审减额 / 送审金额 × 100``；送审金额为 0 时返回 ``None``，
   不返回 0 也不返回 100：0 元基数上的比率没有意义，写死一个数就会被误读
   （「0」读成没减，「100」读成减到底）。
3. 缺项：送审有、审定无 → 审定记 0、原因「审定未列此项」；审定有、送审无 →
   送审记 0、审减额取负（加钱）、原因「送审漏项」。
4. 金额为 ``None`` / 空串 / 不可解析 → 不猜 0，审减额记 ``None``、原因「金额缺失」。
5. 三个合计（送审/审定/审减）**同口径**：只收「审减额算得出」的行，所以恒等式
   ``审减合计 == 送审合计 - 审定合计`` 永远成立。算不出的行被排除后**不许悄悄低报**：
   ``未计入合计行数`` / ``未计入金额`` 把它们交代清楚，``可盖章`` 直接给出结论。
6. 原因取值见 :data:`REASONS`，永不为空。金额未变的行记「金额未变」，
   与「调整过但恰好抵平」区分开。
7. 同一编码重复出现 → 金额相加（丢行等于丢钱）；只要其中一行为 ``None``，
   该编码合计记为未知。
8. 编码为空的行不丢弃：编码记 ``None``、原因「编码缺失」，金额照算并在缺项统计里计一次。

返回结构::

    {"明细": [{"编码","名称","送审金额","审定金额","审减额","审减率%","原因"}],
     "审减合计": float,          # 带符号净额：正=净省钱，负=净加钱
     "送审合计": float, "审定合计": float,
     "审增合计": float,          # 负值之和，与「审减额」同号约定（负数=加钱）
     "审增行数": int,
     "未计入合计行数": int,      # 审减额算不出来的行数（金额缺失/不可解析）
     "未计入金额": {"送审": float, "审定": float},   # 被排除的已知金额，防止低报无告警
     "可盖章": bool,             # 未计入合计行数 == 0 才 True
     "TOP": [按审减额量级降序前 10 条，0 值与金额未知的行不进榜],
     "TOP候选行数": int, "TOP已截断": bool,
     "缺项统计": {"送审有审定无": int, "审定有送审无": int}}

``审增合计`` 为什么是负数：与 :data:`审减额` 同一套符号约定，直接相加才有意义
（``审减合计 = 纯审减额之和 + 审增合计``）。要看「审增多少」取 ``-审增合计``。
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

__all__ = ["compare", "REASONS", "MISSING_CODE_PREFIX", "TOP_LIMIT"]

#: 金额按分收口，避免 float 尾差在 TOP 榜上抖序
_CENT = Decimal("0.01")
_RATE_PLACE = Decimal("0.0001")

#: TOP 榜默认取前 10 条
TOP_LIMIT = 10

#: 「原因」的全部取值；四种主口径 + 两种数据缺陷/无变化
REASONS = ("金额调整", "金额未变", "审定未列此项", "送审漏项", "金额缺失", "编码缺失")

#: 输入行里金额可能挂的字段名（送审/审定各自的第一顺位都是「金额」）
_AMOUNT_FIELDS = ("金额", "送审金额", "审定金额", "合价", "合计", "结算金额")
_NAME_FIELDS = ("名称", "清单名称", "项目名称")

#: 编码缺失行的内部排序前缀（保证这类行排在明细最后，不混进正常编码序列）
MISSING_CODE_PREFIX = "\x00无编码"


def _dec(value):
    """转 Decimal；None / 空串 / 不可解析 / NaN / Inf 一律返回 None（不猜数）。"""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, (int, float, str)):
        text = str(value).strip()
        for junk in ("\u00a0", "\u3000", " ", "\u00a5", "￥"):
            text = text.replace(junk, "")
        text = text.replace(",", "").replace("\uff0c", "")
        if not text:
            return None
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError):
            return None
        return number if number.is_finite() else None
    return None


def _pick(row, fields):
    """按字段名顺位取第一个「有内容」的值；全空返回 None。"""
    for field in fields:
        if field not in row:
            continue
        value = row[field]
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _money(value):
    """Decimal → 两位小数的 float；None 原样透传（未知就是未知）。"""
    if value is None:
        return None
    return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def _collect(rows, key):
    """按 ``key`` 归并一侧清单，返回 {内部键: {"编码","名称","合计","金额已知"}}。"""
    out = {}
    for index, row in enumerate(rows or []):
        if not isinstance(row, dict):
            continue
        raw = row.get(key)
        code = None if raw is None else str(raw).strip() or None
        inner = code if code is not None else f"{MISSING_CODE_PREFIX}{index}"
        name = _pick(row, _NAME_FIELDS)
        name = "" if name is None else str(name).strip()
        amount = _dec(_pick(row, _AMOUNT_FIELDS))
        entry = out.get(inner)
        if entry is None:
            out[inner] = {
                "编码": code,
                "名称": name,
                "合计": amount if amount is not None else Decimal(0),
                "金额已知": amount is not None,
            }
        else:
            if not entry["名称"] and name:
                entry["名称"] = name
            if amount is None:
                entry["金额已知"] = False
            else:
                entry["合计"] += amount
    return out


def _sorted_keys(keys):
    """编码升序，编码缺失（内部前缀）的行排最后。"""
    return sorted(keys, key=lambda k: (str(k).startswith(MISSING_CODE_PREFIX), str(k)))


def _rank_key(row):
    """TOP 排序键：按审减额的**量级**降序（审减 800 与审增 -900 都该上榜）。

    只决定名次，不改字段符号——返回的 ``审减额`` 依旧带符号。
    同量级时送审金额大的在前，再按编码定序，保证同输入同输出。
    """
    diff = row["审减额"]
    magnitude = diff if diff >= 0 else -diff
    return (-magnitude, -(row["送审金额"] or 0.0), str(row["编码"] or ""))


def compare(send: list, audit: list, key: str = "清单编码") -> dict:
    """逐清单比对送审版与审定版，算出审减额/审减率并给出 TOP 榜。

    :param send: 送审清单，行是 dict，至少含 ``key``；金额读 ``_AMOUNT_FIELDS`` 里第一个有值的字段
    :param audit: 审定清单，结构同上
    :param key: 关联键，默认「清单编码」
    :return: 见模块文档的返回结构
    """
    send_map, audit_map = _collect(send, key), _collect(audit, key)
    everything = set(send_map) | set(audit_map)

    rows = []
    send_total = audit_total = diff_total = increase_total = Decimal(0)
    excluded_rows = 0
    excluded_send = excluded_audit = Decimal(0)
    increase_rows = 0
    for inner in _sorted_keys(everything):
        send_entry, audit_entry = send_map.get(inner), audit_map.get(inner)
        in_send, in_audit = send_entry is not None, audit_entry is not None

        send_amount = (send_entry["合计"] if send_entry["金额已知"] else None) \
            if in_send else Decimal(0)
        audit_amount = (audit_entry["合计"] if audit_entry["金额已知"] else None) \
            if in_audit else Decimal(0)
        name = (send_entry or audit_entry)["名称"]
        code = (send_entry or audit_entry)["编码"]

        if send_amount is None or audit_amount is None:
            diff, reason = None, "金额缺失"
        elif in_send and in_audit:
            diff = send_amount - audit_amount
            reason = "金额调整" if diff != 0 else "金额未变"
        elif in_send:
            diff, reason = send_amount, "审定未列此项"
        else:
            diff, reason = Decimal(0) - audit_amount, "送审漏项"
        if code is None:
            reason = "编码缺失"  # 数据缺陷优先报出来，金额照算

        rate = None
        if diff is not None and send_amount is not None and send_amount != 0:
            rate = float((diff / send_amount * 100).quantize(_RATE_PLACE, rounding=ROUND_HALF_UP))

        rows.append({
            "编码": code,
            "名称": name,
            "送审金额": _money(send_amount),
            "审定金额": _money(audit_amount),
            "审减额": _money(diff),
            "审减率%": rate,
            "原因": reason,
        })

        # 三个合计同口径：只收「审减额算得出来」的行，恒等式才成立。
        # 算不出的行不许安静地消失——落到「未计入」三个字段里，盖章前一眼能看见。
        if diff is None:
            excluded_rows += 1
            if send_amount is not None:
                excluded_send += send_amount
            if audit_amount is not None:
                excluded_audit += audit_amount
        else:
            send_total += send_amount
            audit_total += audit_amount
            diff_total += diff
            if diff < 0:
                increase_rows += 1
                increase_total += diff

    # TOP：0 值与金额未知的行不进榜（榜上全是「没动的清单」等于没有线索），
    # 审增行按量级参与排名（负号保留，方向由字段自己说）
    candidates = [row for row in rows if row["审减额"] is not None and row["审减额"] != 0]
    candidates.sort(key=_rank_key)

    return {
        "明细": rows,
        "审减合计": _money(diff_total),
        "送审合计": _money(send_total),
        "审定合计": _money(audit_total),
        "审增合计": _money(increase_total),
        "审增行数": increase_rows,
        "未计入合计行数": excluded_rows,
        "未计入金额": {"送审": _money(excluded_send), "审定": _money(excluded_audit)},
        "可盖章": excluded_rows == 0,
        "TOP": candidates[:TOP_LIMIT],
        "TOP候选行数": len(candidates),
        "TOP已截断": len(candidates) > TOP_LIMIT,
        "缺项统计": {
            "送审有审定无": sum(1 for k in send_map if k not in audit_map),
            "审定有送审无": sum(1 for k in audit_map if k not in send_map),
        },
    }
