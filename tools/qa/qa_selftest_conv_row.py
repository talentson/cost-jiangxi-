# -*- coding: utf-8 -*-
"""换算行判据自测（计价测试 2026-11-11）。

证明三件事：
  ① 真错价（k 不是两位小数）必须判错，不许被当换算行洗白；
  ② 换算/系数行（k 为干净两位小数、在 0.05–20）放过；
  ③ 原值行（k=1）不算换算行。
Chief 第一版写成 `k.quantize(0.01) == k.quantize(0.01)`（恒等式），1.2346 会被放过——本自测专门钉死这点。
"""
import sys
from decimal import Decimal

sys.path.insert(0, r"D:\dsh\计价软件\tools\qa")
from qa_independent import classify_conv   # noqa: E402

CASES = [
    # (说明, 合价, 数量, 单价, 期望是否换算行)
    ("原值行",        Decimal("1000.00"), Decimal("10"), Decimal("100"), False),
    ("系数 1.4",      Decimal("1400.00"), Decimal("10"), Decimal("100"), True),
    ("系数 0.7",      Decimal("700.00"),  Decimal("10"), Decimal("100"), True),
    ("系数 1.04",     Decimal("1040.00"), Decimal("10"), Decimal("100"), True),
    ("真错价 1.2346", Decimal("1234.60"), Decimal("10"), Decimal("100"), False),
    ("真错价 1.115",  Decimal("1115.00"), Decimal("10"), Decimal("100"), False),
    ("系数越界 30",   Decimal("30000.00"), Decimal("10"), Decimal("100"), False),
    ("数量为 0",      Decimal("100.00"),  Decimal("0"),  Decimal("100"), False),
]

ok = True
print("%-16s %14s %8s %8s  %-8s %-8s %s" % ("情形", "合价", "数量", "单价", "折算k", "判定", "结果"))
for name, amt, qty, pr, want in CASES:
    is_conv, k = classify_conv(amt, qty, pr)
    good = (is_conv == want)
    ok = ok and good
    print("%-16s %14s %8s %8s  %-8s %-8s %s"
          % (name, amt, qty, pr, ("%.4f" % k) if k is not None else "-",
             "换算行" if is_conv else "非换算", "PASS" if good else "FAIL"))

print("\nCONV_ROW_SELFTEST=%s (%d/%d)" % ("PASS" if ok else "FAIL",
                                          sum(1 for c in CASES
                                              if classify_conv(c[1], c[2], c[3])[0] == c[4]),
                                          len(CASES)))
sys.exit(0 if ok else 1)
