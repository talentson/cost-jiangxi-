# -*- coding: utf-8 -*-
"""工程量计算式：安全求值 + 留痕（清单量与定额量分别计算）。

支持写法：
    3.5*2.4*2                  普通四则
    3.5*2.4*2 + 1.2*0.6        求和
    (12.5-0.3)*2.8             括号
    3.5*2.4*2 # 首层地面        井号后为备注，不参与计算

安全：只允许数字、+ - * / ( ) 与小数点，用 ast 白名单求值，禁止任何属性访问/函数调用。
"""
from __future__ import annotations

import ast
import operator
import re

_ALLOWED = {ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError("非法常量：%r" % (node.value,))
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_eval_node(node.operand))
    raise ValueError("表达式含不支持的语法：%s" % type(node).__name__)


def evaluate(expr: str) -> dict:
    """求值并返回留痕信息。空式返回 0。"""
    raw = str(expr or "").strip()
    note = ""
    if "#" in raw:
        raw, note = raw.split("#", 1)
        note = note.strip()
    body = raw.strip()
    if not body:
        return {"结果": 0.0, "计算式": "", "备注": note, "状态": "空式"}
    if not re.fullmatch(r"[0-9+\-*/().\s]+", body):
        return {"结果": None, "计算式": body, "备注": note,
                "状态": "含非法字符（只允许数字与 + - * / 括号）"}
    try:
        val = _eval_node(ast.parse(body, mode="eval"))
    except ZeroDivisionError:
        return {"结果": None, "计算式": body, "备注": note, "状态": "除数为零"}
    except Exception as e:                                   # noqa: BLE001
        return {"结果": None, "计算式": body, "备注": note, "状态": "解析失败：%s" % e}
    return {"结果": round(val, 6), "计算式": body, "备注": note, "状态": "OK"}


def dual_qty(bill_expr: str, quota_expr: str = "", quota_unit_factor: float = 1.0) -> dict:
    """清单量与定额量分别计算。

    bill_expr:  清单工程量计算式（按清单单位）
    quota_expr: 定额工程量计算式；留空则用清单量 ÷ 定额单位系数
    quota_unit_factor: 定额扩大单位系数（如 100m2 → 100）
    """
    b = evaluate(bill_expr)
    out = {"清单量": b}
    if quota_expr.strip():
        q = evaluate(quota_expr)
        out["定额量"] = q
        out["说明"] = "清单量与定额量分别按各自计算式求值"
    else:
        if b["结果"] is None:
            out["定额量"] = {"结果": None, "状态": "清单量无效，无法推算"}
        else:
            v = round(b["结果"] / (quota_unit_factor or 1.0), 6)
            out["定额量"] = {"结果": v, "计算式": "%g ÷ %g" % (b["结果"], quota_unit_factor or 1),
                             "状态": "OK"}
        out["说明"] = "定额量 = 清单量 ÷ 定额扩大单位系数"
    return out


def main() -> int:
    cases = ["3.5*2.4*2", "3.5*2.4*2 + 1.2*0.6", "(12.5-0.3)*2.8",
             "3.5*2.4*2 # 首层地面", "", "import os", "1/0", "2**10"]
    for c in cases:
        r = evaluate(c)
        print("  %-28r → %-10s %s" % (c, r["结果"], r["状态"]))
    print("=== 清单量/定额量分别算 ===")
    print("  ", dual_qty("12.5*2.4*0.3", "", 10))
    print("  ", dual_qty("12.5*2.4*0.3", "12.5*2.4*0.3/10", 10))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
