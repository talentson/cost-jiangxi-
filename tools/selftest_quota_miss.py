# -*- coding: utf-8 -*-
"""「定额码不在库」守卫自测（D-06 残余，2026-11-12）。

覆盖两处同源代码：
  ① `apply_conversions` —— 出件链路（13 本直价/组价）经过的那条；
  ② `build()`            —— PoC/演示路径（`p5_gen_v35`、`gen_settle_reports`、`main`）。

判据：
  · 定额码不在库时**两处都不许 KeyError**；
  · 组价行照出，但标「未组价」、金额 0，**且不得以 0 混进 A/A1/A2**；
  · 异常进 `BUILD_WARNINGS`（build 不自己 print，由调用方决定），下一次 build 清空；
  · 正常库上 `build()` 结果与基线**完全不变**（A=79771.52 / 10 项）。

用法：python tools\\selftest_quota_miss.py
退出码：0 = 全部通过；1 = 有断言不成立。
"""
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import calc_boq_poc as E  # noqa: E402

BAD = "__NOT_IN_QUOTA__"
BASE_A = "79771.52"
results = []


def case(name, cond, note=""):
    results.append((name, bool(cond), note))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name,
                       ("  ← " + note) if note and not cond else ""))


def with_boq(patch):
    """临时改写 BOQ 的前 n 项，返回还原函数。"""
    old = list(E.BOQ)
    E.BOQ = patch(old)
    return lambda: setattr(E.BOQ, "_", None) if False else setattr(E, "BOQ", old)


def main():
    # ① apply_conversions：不在库也不崩
    try:
        cons, traces, checks, direct = E.apply_conversions(BAD, [], "2013")
        case("1 apply_conversions 不在库：不崩", True)
        case("1b 返回 MISS 标记且消耗量为空",
             checks.get("定额存在") == "MISS" and cons == [] and str(direct) == "0",
             str(checks))
    except KeyError as e:
        case("1 apply_conversions 不在库：不崩", False, "KeyError %s" % e)

    # ② 正常库 build 基线
    items, A, A1, A1_adj, A2, conv = E.build("2013")
    case("2 正常库 build：10 项且 A=基线", len(items) == 10 and str(A) == BASE_A,
         "n=%d A=%s" % (len(items), A))
    case("2b 正常库无 WARN", not E.BUILD_WARNINGS, str(E.BUILD_WARNINGS))
    case("2c 正常库每项标已组价",
         all(i["组价状态"] == "已组价" for i in items))

    # ③ 整项定额码全不在库
    def patch_all_bad(old):
        b = dict(old[0])
        b["comps"] = [(BAD, 1.0)]
        return [b] + old[1:]
    restore = with_boq(patch_all_bad)
    try:
        items3, A3, _, _, _, _ = E.build("2013")
        it = items3[0]
        case("3 整项坏码：不崩且清单数不变", len(items3) == 10)
        case("3b 组价行标「定额码不在库·未组价」",
             it["组价"][0]["名称"] == "（定额码不在库·未组价）"
             and it["组价"][0]["校验"].get("定额存在") == "MISS")
        case("3c 该项 组价状态=未组价", it["组价状态"].startswith("未组价"))
        case("3d 未以 0 混进合计：A 低于基线",
             float(A3) < float(BASE_A), "A=%s" % A3)
        case("3e 未组价金额=0", str(it["合价"]) == "0.00" or str(it["合价"]) == "0",
             str(it["合价"]))
        case("3f WARN 记录两条（子目级 + 清单项级）",
             len(E.BUILD_WARNINGS) == 2, str(E.BUILD_WARNINGS))
    finally:
        restore()

    # ④ 一次 build 后 WARN 被清空（不跨次累积）
    E.build("2013")
    case("4 WARN 不跨次累积", not E.BUILD_WARNINGS, str(E.BUILD_WARNINGS))

    # ⑤ 混合项：一条好子目 + 一条坏码，只算好的那条
    def patch_mixed(old):
        b = dict(old[0])
        b["comps"] = list(old[0]["comps"]) + [(BAD, 1.0)]
        return [b] + old[1:]
    restore = with_boq(patch_mixed)
    try:
        items5, A5, _, _, _, _ = E.build("2013")
        it = items5[0]
        case("5 混合项：仍按好子目计价（A=基线）", str(A5) == BASE_A,
             "A=%s" % A5)
        case("5b 混合项标未组价（含坏子目）", it["组价状态"].startswith("未组价"))
        case("5c 混合项子目数为 2（好+坏都留痕）", len(it["组价"]) == 2,
             str(len(it["组价"])))
        case("5d 混合项只有 1 条 WARN（未整项拒）", len(E.BUILD_WARNINGS) == 1,
             str(E.BUILD_WARNINGS))
    finally:
        restore()

    # ⑥ 还原后基线复现
    items6, A6, _, _, _, _ = E.build("2013")
    case("6 还原后 A 回到基线", str(A6) == BASE_A, "A=%s" % A6)

    ok = sum(1 for _, c, _ in results if c)
    bad = [(n, note) for n, c, note in results if not c]
    print("\nQUOTA_MISS_SELFTEST=%s pass=%d fail=%d"
          % ("PASS" if not bad else "FAIL", ok, len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
