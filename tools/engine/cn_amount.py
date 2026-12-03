# -*- coding: utf-8 -*-
"""人民币中文大写：``10,263,884.88`` → ``壹仟零贰拾陆万叁仟捌佰捌拾肆元捌角捌分``。

为什么单独一个模块：成果书封面（表-01）的「工程造价（大写）」是**客户唯一会逐字读**
的金额。写「待填」等于把最后一笔校验推给读者；直接写阿拉伯数字又不合票据体例。
这套转换只有一条正确路径，且零的处理有五种情形（组内夹零、跨组补零、整组为零、
有分无角、到元为止），散在出件函数里没人测得住，所以立成模块 + 独立单测。

口径（《正确填写票据和结算凭证的基本规定》第三条）::

    到「元」为止 → 「元」后写「整」      1.00        → 壹元整
    到「角」为止 → 写「角」（可省「整」）  0.50        → 零元伍角整
    「分」位有数 → 「分」后不写「整」      1.05        → 壹元零伍分

三个不显而易见的约定：

1. **整数部分按四位分组**（个／万／亿／万亿），组内按 拾佰仟 读；某组为零且后面
   还有非零组时，只补**一个**「零」——``100000001`` 是 壹亿零壹，不是 壹亿零零零…零壹。
2. **负数写「负」**（冲减、退款金额会用到），不去掉符号只转绝对值——那会把红字写成蓝字。
3. **``None`` / 空串返回 ``""``**：取不到金额是「没有值」，不是「零元整」。调用方拿空串
   去写占位符（``NO_AMOUNT`` / 「未提供」），不在这里编一个零。

非数字（如误传 ``"壹佰元"``）**抛错**，不静默返回空串：静默会把上游的类型错误
藏进成果书里，而封面是最后一道人工核对的关口。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

__all__ = ["DIGITS", "GROUP_UNITS", "to_upper", "integer_to_upper"]

#: 数字 → 大写（下标即位值）
DIGITS = "零壹贰叁肆伍陆柒捌玖"

#: 组内位值（个十百千的第 i 位乘数）
POS_UNITS = ("", "拾", "佰", "仟")

#: 四位分组的组名：个／万／亿／万亿
GROUP_UNITS = ("", "万", "亿", "万亿")

#: 只认十进制数字串（可带正负号、可带千分位逗号），``float``/``Decimal``/``int`` 也收
_NUMERIC = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def _four_to_upper(n: int) -> str:
    """0..9999 → 组内读法（夹零只写一个「零」，末尾零不读）。"""
    if n == 0:
        return ""
    out = ""
    zero_pending = False
    pos = 0
    while n:
        digit = n % 10
        if digit == 0:
            # 只有「后面还有非零位」时零才算数，靠 zero_pending 延后决定
            zero_pending = bool(out)
        else:
            if zero_pending:
                out = DIGITS[0] + out
            out = DIGITS[digit] + POS_UNITS[pos] + out
            zero_pending = False
        n //= 10
        pos += 1
    return out


def integer_to_upper(n: int) -> str:
    """整数 → 大写（不含「元」）。``0`` → ``零``。"""
    n = int(n)
    if n < 0:
        return "负" + integer_to_upper(-n)
    if n == 0:
        return DIGITS[0]
    groups = []
    while n:
        groups.append(n % 10000)
        n //= 10000
    if len(groups) > len(GROUP_UNITS):
        raise ValueError("金额超出可表示范围（最多到万亿，即 16 位整数）：%r" % n)
    out = ""
    zero_pending = False       # 前面跳过了整组为零的组，下一个非零组要补一个「零」
    for idx in range(len(groups) - 1, -1, -1):
        value = groups[idx]
        if value == 0:
            if out:
                zero_pending = True
            continue
        # 补零的两种来源：跳过整组零（zero_pending），或该组首位不在「仟」位
        if out and (zero_pending or value < 1000):
            out += DIGITS[0]
        out += _four_to_upper(value) + GROUP_UNITS[idx]
        zero_pending = False
    return out


def _to_decimal(value) -> Decimal:
    """入参 → Decimal（两位小数、四舍五入）。非数字抛 TypeError / ValueError。"""
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, bool):
        # bool 是 int 的子类，True 会被读成 1 元 —— 那是上游传错了参数类型
        raise TypeError("金额不能是布尔值：%r" % (value,))
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, float):
        dec = Decimal(repr(value))
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        if not _NUMERIC.match(text):
            raise ValueError("不是合法金额：%r" % (value,))
        try:
            dec = Decimal(text)
        except InvalidOperation as exc:                   # pragma: no cover - 正则已挡
            raise ValueError("不是合法金额：%r" % (value,)) from exc
    else:
        raise TypeError("金额类型不支持：%r" % (type(value).__name__,))
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_upper(value) -> str:
    """金额 → 中文大写（含 元/角/分）。

    ``None`` / 空串 → ``""``（「没有值」，不是「零元整」）；非数字抛错。
    """
    if value is None:
        return ""
    if isinstance(value, str) and not value.strip():
        return ""
    dec = _to_decimal(value)
    negative = dec < 0
    if negative:
        dec = -dec
    cents = int(dec * 100)                                # 已 quantize，无精度残留
    yuan, rest = divmod(cents, 100)
    jiao, fen = divmod(rest, 10)

    text = integer_to_upper(yuan) + "元"
    if fen:
        if jiao:
            text += DIGITS[jiao] + "角"
        else:
            text += DIGITS[0]                             # 有分无角：元零X分（不写「零角」）
        text += DIGITS[fen] + "分"
    elif jiao:
        text += DIGITS[jiao] + "角整"
    else:
        text += "整"
    return ("负" if negative else "") + text
