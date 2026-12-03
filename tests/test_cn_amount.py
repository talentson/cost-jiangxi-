# -*- coding: utf-8 -*-
"""中文大写金额（表-01 封面的「工程造价（大写：___ 元）」）。

口径（brief 给定，不许自创）：

1. **真转，不许写「待填」**：封面括号里那一串必须是算出来的，不是占位文本。
2. 数字 → 零壹贰叁肆伍陆柒捌玖；单位 → 拾佰仟万亿；元/角/分照写。
3. 零的三种情形分开处理（这是大写最容易写错的地方，也是本文件的主要目的）：
   - 组内夹零：``1001`` → 壹仟零壹（一个「零」，不是两个）；
   - 跨组补零：``10001`` → 壹万零壹；``100005678`` → 壹亿零伍仟陆佰柒拾捌；
   - 整组为零：``100000001`` → 壹亿零壹（中间八个零只写一个「零」）。
4. 角/分：到「分」不写「整」；到「角」写「角」；到「元」写「元整」。
   （《正确填写票据和结算凭证的基本规定》第三条：到元为止写「整」，
   到角为止「可以不写」，有分不写 —— 本实现统一取「写」，便于机检。）

期望值全部按上表手写，不从实现回读。
"""
from __future__ import annotations

import pytest


def _u(x):
    from tools.engine.cn_amount import to_upper
    return to_upper(x)


# ============================================================ 元 / 角 / 分

def test_brief_example_10263884_88():
    """brief 亲自给的那个数：10,263,884.88。"""
    assert _u(10263884.88) == "壹仟零贰拾陆万叁仟捌佰捌拾肆元捌角捌分"


def test_integer_yuan_writes_zheng():
    assert _u(1) == "壹元整"
    assert _u(10) == "壹拾元整"                       # 财务大写：壹拾，不是「拾」
    assert _u(100) == "壹佰元整"
    assert _u(0) == "零元整"


def test_jiao_only_writes_jiao():
    """到「角」为止：写「角」（不写「分」）。"""
    assert _u(0.5) == "零元伍角整"
    assert _u(110.10) == "壹佰壹拾元壹角整"


def test_fen_only_inserts_ling():
    """有分无角：角位是零 → 「元零X分」（不许写成「元X分」）。"""
    assert _u(0.05) == "零元零伍分"
    assert _u(20.03) == "贰拾元零叁分"


def test_yuan_jiao_fen_all_present():
    assert _u(1234.56) == "壹仟贰佰叁拾肆元伍角陆分"


def test_negative_amount():
    """冲减/退款金额：负号写「负」，其余同正数。"""
    assert _u(-100) == "负壹佰元整"
    assert _u(-0.05) == "负零元零伍分"


def test_rounding_is_half_up_on_cents():
    """1.005 元 → 1.01 元（两位小数、四舍五入），不许截断成 1.00。"""
    assert _u(1.005) == "壹元零壹分"
    assert _u(2.999) == "叁元整"                      # 3.00 → 到元为止


# ============================================================ 万 / 亿 / 零

def test_wan_boundary():
    assert _u(10000) == "壹万元整"
    assert _u(20000) == "贰万元整"
    assert _u(100000) == "壹拾万元整"


def test_wan_leading_zero_group():
    """1000001 = 壹佰万零壹：万组之后的个位组不足四位 → 补「零」。"""
    assert _u(1000001) == "壹佰万零壹元整"


def test_yi_boundary_and_inner_zeros():
    assert _u(100000000) == "壹亿元整"
    assert _u(100010001) == "壹亿零壹万零壹元整"      # 亿组、万组、个位组各一个 1
    assert _u(100005678) == "壹亿零伍仟陆佰柒拾捌元整"  # 万亿组零 → 补一个零


def test_one_hundred_million_and_one():
    """brief 点名的 100000001：中间八个零只写一个「零」。"""
    assert _u(100000001) == "壹亿零壹元整"


def test_group_internal_zero():
    """组内夹零只写一个「零」：1001 / 10001 / 1000234。"""
    assert _u(1001) == "壹仟零壹元整"
    assert _u(10001) == "壹万零壹元整"
    assert _u(1000234) == "壹佰万零贰佰叁拾肆元整"
    assert _u(1000002340) == "壹拾亿零贰仟叁佰肆拾元整"


def test_trillion_uses_wanyi():
    """万亿位：1,234,567,890,123 —— 按四位分组是 1万亿｜2345亿｜6789万｜0123。"""
    assert _u(1234567890123) == (
        "壹万亿贰仟叁佰肆拾伍亿陆仟柒佰捌拾玖万零壹佰贰拾叁元整")


def test_large_value_with_cents():
    assert _u(98765432.10) == "玖仟捌佰柒拾陆万伍仟肆佰叁拾贰元壹角整"


# ============================================================ 取不到值 / 非法输入

def test_none_is_empty_not_zero():
    """取不到金额返回空串：空串不等于「零元整」，不许拿 0 冒充。"""
    assert _u(None) == ""
    assert _u("") == ""


def test_non_numeric_raises():
    with pytest.raises((TypeError, ValueError)):
        _u("壹佰元")


def test_integer_helper_is_exposed_for_unit_testing():
    """整数部分单独可测（万/亿/零的边界不必每次都套一层「元整」）。"""
    from tools.engine.cn_amount import integer_to_upper
    assert integer_to_upper(0) == "零"
    assert integer_to_upper(1026) == "壹仟零贰拾陆"
    assert integer_to_upper(10000) == "壹万"
    assert integer_to_upper(100000001) == "壹亿零壹"
