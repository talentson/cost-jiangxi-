# -*- coding: utf-8 -*-
"""横向离群门禁自测：把三次误报的教训各钉一条。

运行：python tools\\real\\selftest_price_cross_city.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import statistics  # noqa: E402

from check_price_cross_city import dirty_keys  # noqa: E402


def judge(prices, target_idx, th=40.0, spread_cap=30.0):
    """复刻门禁的判定，返回 (是否离群, 其他市中位, 参照离散度)。"""
    pr = prices[target_idx]
    others = [p for i, p in enumerate(prices) if i != target_idx]
    om = statistics.median(others)
    sub = sorted(others)
    sp = (sub[-1] - sub[0]) / om * 100 if om else 999
    if sp > spread_cap:
        return (None, om, sp)          # 参照不收敛 → 不判
    return (abs((pr - om) / om * 100) > th, om, sp)


CASES = [
    ("铁件·景德镇独高（参照收敛）", [5.0, 5.26, 5.5, 5.5, 5.6, 6.2, 8.03], 6, True,
     "其他 6 市 5.0–6.2 收敛，景德镇 8.03 高 46%"),
    ("大理石·参照不收敛（产地差异）", [180.0, 75.0, 88.0, 60.0, 75.0], 0, None,
     "其他市 60–88 离散 >30%，比价无意义"),
    ("同价齐整 · 不离群", [5.0, 5.0, 5.0, 5.0, 5.2], 4, False, "5.2 对中位 5.0 只高 4%"),
    ("独低也离群", [10.0, 10.2, 9.8, 10.0, 3.0], 4, True, "3.0 低 70%"),
    ("两市参照已收敛 · 8.03 仍判离群", [5.0, 5.2, 8.03], 2, True, "参照 5.0/5.2 离散 4%，8.03 高 57% 必判"),
]


def main():
    ok = bad = 0
    for name, prices, idx, want, why in CASES:
        got, om, sp = judge(prices, idx)
        good = (got == want)
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-28s 期望=%-5s 实得=%-5s 中位=%.2f 离散=%.0f%% %s"
              % ("PASS" if good else "FAIL", name, str(want), str(got), om, sp,
                 "" if good else "← " + why))

    # 结构可疑：同城同期同 (名,spec,单位) 多行 → 该 key 不可判
    struct_cases = [
        ("合并 spec 三行同城 → 结构可疑",
         [("花岗岩人行道板", "1000*420*150 1000*300*120", "m2", "九江"),
          ("花岗岩人行道板", "1000*420*150 1000*300*120", "m2", "九江")],
         True),
        ("每城一行 → 不结构可疑",
         [("铁件", "", "kg", "九江"), ("铁件", "", "kg", "赣州")],
         False),
    ]
    for label, rr, want_dirty in struct_cases:
        dk = dirty_keys(rr)
        good = bool(dk) == want_dirty
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
        print("  %s %-30s 期望可疑=%-5s 实得=%s"
              % ("PASS" if good else "FAIL", label, want_dirty, bool(dk)))

    print("CROSS_CITY_SELFTEST=%s %d/%d"
          % ("PASS" if bad == 0 else "FAIL", ok, ok + bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
