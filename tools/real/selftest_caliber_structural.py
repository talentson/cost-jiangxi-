# -*- coding: utf-8 -*-
"""G7 结构混用检查的自测：用合成样例证明规则会判对，也证明它会判不了。

用法：python tools\\real\\selftest_caliber_structural.py
退出码：0=全部通过；1=有断言失败。

**本自测全部是合成样例**——手上 13 本真实审核书都是 2013/2017 口径，
没有真实 2024 工程件，所以「真件命中率」仍标「未验证」，不冒充。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import caliber_structural_check as cs  # noqa: E402

FAILS = []

SUM2024 = ["分部分项工程量清单合计", "措施项目合计", "其他项目合计", "增值税"]
SUM2024_WITH_FEE = SUM2024 + ["规费"]
SUM2013 = ["分部分项工程量清单计价合计", "单价措施", "总价措施", "其他项目", "规费", "税金"]
MEAS_OLD = ["安全文明施工措施费", "其他总价措施费"]
MEAS_NEW = ["安全生产措施费", "其他总价措施费"]


def chk(name, got, want):
    ok = got == want
    print("  %-4s %-48s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))
    if not ok:
        FAILS.append(name)


def main():
    print("=== S1 口径=2024 仍单列规费 → 应命中 ===")
    r = cs.check(SUM2024_WITH_FEE, MEAS_NEW, "2024")
    chk("执行", r["执行"], True)
    chk("命中规则", [h["规则"] for h in r["命中"]], ["S1"])
    chk("等级", r["命中"][0]["等级"], "费用结构混用")

    print("\n=== S1 反证：口径=2024 无规费行 → 不应命中 S1 ===")
    r = cs.check(SUM2024, MEAS_NEW, "2024")
    chk("执行", r["执行"], True)
    chk("命中规则", [h["规则"] for h in r["命中"]], [])

    print("\n=== S2 口径=2024 仍用旧名 → 应命中 ===")
    r = cs.check(SUM2024, MEAS_OLD, "2024")
    chk("命中规则", [h["规则"] for h in r["命中"]], ["S1"] if False else ["S2"])
    chk("等级", r["命中"][0]["等级"], "名称未更新（提示级）")

    print("\n=== S2 反证：口径=2024 用新名 → 不应命中 ===")
    r = cs.check(SUM2024, MEAS_NEW, "2024")
    chk("命中规则", [h["规则"] for h in r["命中"]], [])

    print("\n=== S1' 口径=2013 却没有规费行 → 应命中（误删规费）===")
    r = cs.check([n for n in SUM2013 if n != "规费"], MEAS_OLD, "2013")
    chk("命中规则", [h["规则"] for h in r["命中"]], ["S1'"])

    print("\n=== 反证：口径=2013 正常 → 不命中 ===")
    r = cs.check(SUM2013, MEAS_OLD, "2013")
    chk("命中规则", [h["规则"] for h in r["命中"]], [])

    print("\n=== 口径未定 → 必须「未执行」，不许当通过 ===")
    r = cs.check(SUM2024_WITH_FEE, MEAS_OLD, None)
    chk("执行", r["执行"], False)
    chk("原因非空", bool(r.get("原因")), True)
    chk("flag 写明未执行", cs.flag_text(r).startswith("S 结构混用：未执行"), True)

    print("\n=== 不可机检的三条必须如实列出 ===")
    chk("S3 在列", "S3 综合单价含税/不含税" in r["不可机检"], True)
    chk("S4 在列", "S4 甲供材是否进入综合单价" in r["不可机检"], True)
    chk("实测状态写明真件未验证", "真件未验证" in r["实测状态"], True)

    print("\nRESULT=%s 失败%d项" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
    for f in FAILS:
        print("  - %s" % f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
