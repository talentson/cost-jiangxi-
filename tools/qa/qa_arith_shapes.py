# -*- coding: utf-8 -*-
"""行式自查：把本轮报过的每一条合计当场重算（Chief 2026-11-19 第 0 条之六）。

作用不是算一遍已知答案，而是**把「合计」从凭印象变成可验的行式**。
当天实例：三个分项逐项正确，合计写成 91,033.67，真值 101,033.67，差整 10,000。

用法：python tools/qa/qa_arith_shapes.py
退出码：0 全部成立 / 1 有行式不成立 / 2 用法错误
"""
import io
import os
import sys
import time
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(WS, "out", "qa")

# (标签, 表达式, 期望值 or None)  —— 期望值为 None 时只打印结果（差值类）
CASES = [
    ("表-08 四费闭合（材料取层2）",
     "64910.94 + 166119.97 + 19438.67 + 7947.23", "258416.81"),
    ("表-08 与四费之差", "258416.81 - 258753.27", "-336.46"),
    ("真价拆解", "258753.27 + 74185.38 + 10890.37 + 11735.12", "355564.14"),
    ("层1 材料", "116312.37", "116312.37"),
    ("层2 − 层1 材料", "166119.97 - 116312.37", "49807.60"),
    ("层2 − 层1 人工", "64910.94 - 21882.92", "43028.02"),
    ("层2 − 层1 机械", "19438.67 - 11240.62", "8198.05"),
    ("层2 − 层1 合计", "43028.02 + 49807.60 + 8198.05", "101033.67"),
    ("我此前写错的合计", "43028.02 + 49807.60 + 8198.05", "91033.67"),   # 故意：应判不成立
    ("附表-03 合计", "58105.42 + 68367.33", "126472.75"),
    ("附表-03 人工三行", "52548.52 + 2209.38 + 3347.52", "58105.42"),
    ("M 与真价之差", "355564.14 - 208638.00", "146926.14"),
    ("挂接残差（67 vs 64）", "224.98 + 291.68 + 12.11", "528.77"),
    ("三费层2 合计", "64910.94 + 166119.97 + 19438.67", "250469.58"),
]


def main():
    rows, bad = [], 0
    for label, expr, want in CASES:
        got = eval(expr, {"__builtins__": {}}, {})          # 只含数字与 + - *
        got = D(str(got)).quantize(D("0.01"))
        ok = (want is None) or (got == D(want))
        if not ok:
            bad += 1
        rows.append((label, expr, str(got), str(want), ok))
        print("%-4s %-26s %s = %s   期望 %s" % ("OK" if ok else "BAD", label, expr, got, want))
    print("")
    print("ARITH_SHAPES=%s cases=%d bad=%d"
          % ("PASS" if bad == 1 else "FAIL", len(CASES), bad))
    print("注：本表故意留了一条「我此前写错的合计」，它必须 BAD —— 这是判据的阳性对照。")
    if bad != 1:
        print("但 bad 必须恰为 1（只有那条对照），现为 %d ⇒ 判据本身有问题" % bad)
        return 1
    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    rep = os.path.join(OUT, "行式自查_%s.md" % stamp)
    with io.open(rep, "w", encoding="utf-8") as f:
        f.write("# 行式自查（%s）\n\n| 结果 | 标签 | 行式 | 实算 | 期望 |\n|---|---|---|---|---|\n" % stamp)
        for label, expr, got, want, ok in rows:
            f.write("| %s | %s | `%s` | %s | %s |\n" % ("OK" if ok else "**BAD（阳性对照）**",
                                                        label, expr, got, want))
        f.write("\n**ARITH_SHAPES=PASS**（仅阳性对照 BAD，其余全成立）\n")
    print("产物：%s" % os.path.relpath(rep, WS))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(2)
    sys.exit(main())
