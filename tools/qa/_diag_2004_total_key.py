# -*- coding: utf-8 -*-
"""诊断：2004 费用文件的「总键」在各专业里到底指向哪一行（只读）。

C2 复核里 load_program_2004 对 63 个费用文件给出的总键分布是
{L:21, M:13, K:15, I:7}，恒等式对部分专业不成立。
先看原文：把每个文件里所有 name 含「造价」的行按 SequenceNo 全列出来，
并列出总键行的 BaseAmount 原文，判断「取最后一个含造价的输出行」是不是取错了。
"""
from __future__ import annotations

import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine import fee_program as FP  # noqa: E402

rows = FP._rows_2004()
family = sorted({FP._clean(r["__file"]) for r in rows
                 if FP._clean(r["__file"]).startswith("定额计价工料法__费用文件__")})
print("费用文件合计 %d" % len(family))

for fk in family:
    prog_rows = [r for r in rows if FP._clean(r["__file"]) == fk
                 and FP._clean(r["__table"]) == "Summary"]
    hit = [(FP._clean(r["CostCode"]), FP._clean(r["SequenceNo"]),
            FP._clean(r["Description"]), FP._clean(r["BaseAmount"]),
            FP._clean(r["CostRatio"]), FP._clean(r["Output"]))
           for r in prog_rows if any(w in FP._clean(r["Description"])
                                     for w in FP.TOTAL_WORDS_2004)]
    if not hit:
        print("\n--- %s\n    【无 Summary 行 / 无造价行】Summary 行数=%d" % (fk, len(prog_rows)))
        continue
    codes = [h[0] for h in hit]
    flag = "" if len(hit) == 1 else "  ← 多个造价行，取最后一个=%s" % codes[-1]
    print("\n--- %s\n    造价行 %d 个：%s%s" % (fk, len(hit), codes, flag))
    for c, seq, name, base, ratio, out in hit:
        print("      code=%-4s seq=%-4s out=%-5s ratio=%-8s name=%r\n           base=%r"
              % (c, seq, out, ratio, name, base))
