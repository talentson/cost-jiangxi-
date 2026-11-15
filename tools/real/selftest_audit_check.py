# -*- coding: utf-8 -*-
"""audit_check 门禁自测：锁死「30 本真实件全部有结论 + t04 基线不退化」。

用法：
    python tools\\real\\selftest_audit_check.py
退出码：0=全部通过；1=有断言失败；2=环境或素材缺失。

断言（每条都可证伪）：
  T1 30 本真实件中，t04=13、fei1=13、跳过=4，**无法解析/读取失败 = 0**
  T2 t04 13 本「不可复算金额」合计 == 3,129,985.88（历史基线，不许漂）
  T3 t04 13 本「税基」合计 == 110,221,909.73、「表列总造价」合计 == 113,534,078.10
  T4 t04 13 本 C2 判定全部 == DISCOUNT_APPLIED 且系数 == 0.945
  T5 fei1 13 本 C2 判定全部 == DISCOUNT_APPLIED 且系数 == 0.945
  T6 fei1 13 本「表列总造价」合计 == 125,768,440.21（审定总额）
  T7 反证：把下浮登记清空后，同一本 t04 必须判 DISCOUNT_UNEXPLAINED（不许永远 PASS）
"""
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import audit_check as ac  # noqa: E402
import template_adapter as ta  # noqa: E402

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(WS, "samples", "白改黑")
HS_T04 = os.path.join(SAMPLE, "高新区航空小镇基础设施一期工程（结算审核）",
                      "白改黑道路及梧桐大道附属", "合盛路", "合盛路.xlsx")

FAILS = []


def chk(name, got, want):
    ok = got == want
    print("  %-4s %-46s got=%s want=%s" % ("PASS" if ok else "FAIL", name, got, want))
    if not ok:
        FAILS.append(name)


def main():
    print("=== T1-T6 全量 30 本 ===")
    if not os.path.isdir(SAMPLE):
        print("素材缺失：%s" % SAMPLE)
        return 2
    import glob
    files = [f for f in glob.glob(os.path.join(SAMPLE, "**", "*.xlsx"), recursive=True)
             if not os.path.basename(f).startswith("~$")]
    reg = ta.load_discount_registry()
    res = [ac.check_one(f, reg) for f in files]
    by = {}
    for r in res:
        by.setdefault(r.get("模板") or "skip", []).append(r)

    chk("T1 总本数", len(res), 30)
    chk("T1 t04 本数", len(by.get("t04", [])), 13)
    chk("T1 fei1 本数", len(by.get("fei1", [])), 13)
    chk("T1 跳过本数", len(by.get("skip", [])), 4)
    unr = [r for r in res if r["状态"] in ("无法解析", "读取失败")]
    chk("T1 无法解析/读取失败", len(unr), 0)

    t04 = [r for r in by.get("t04", []) if r.get("检查")]
    fei1 = [r for r in by.get("fei1", []) if r.get("检查")]

    def s(rows, *path):
        tot = Decimal(0)
        for r in rows:
            v = r["检查"]
            for p in path:
                v = v[p]
            tot += Decimal(v)
        return tot.quantize(Decimal("0.01"))

    chk("T2 t04 不可复算合计", s(t04, "C3_取费依据", "不可复算金额"), Decimal("3129985.88"))
    chk("T3 t04 税基合计", s(t04, "C2_混口径", "税基"), Decimal("110221909.73"))
    chk("T3 t04 表列总造价合计", s(t04, "C2_混口径", "表列总造价"), Decimal("113534078.10"))
    chk("T4 t04 C2 全 DISCOUNT_APPLIED",
        all(r["检查"]["C2_混口径"]["判定"] == "DISCOUNT_APPLIED" for r in t04), True)
    chk("T4 t04 系数全集", sorted({r["检查"]["C2_混口径"]["下浮系数"] for r in t04}), ["0.945"])
    chk("T5 fei1 C2 全 DISCOUNT_APPLIED",
        all(r["检查"]["C2_混口径"]["判定"] == "DISCOUNT_APPLIED" for r in fei1), True)
    chk("T5 fei1 系数全集", sorted({r["检查"]["C2_混口径"]["下浮系数"] for r in fei1}), ["0.945"])
    chk("T6 fei1 表列总造价合计", s(fei1, "C2_混口径", "表列总造价"), Decimal("125768440.21"))

    print("\n=== T7 反证：清空下浮登记后必须判 DISCOUNT_UNEXPLAINED ===")
    empty = {"factors": [], "by_factor": {}, "exists": False, "path": "(empty)"}
    r = ac.check_one(HS_T04, empty)
    chk("T7 判定", r["检查"]["C2_混口径"]["判定"], "DISCOUNT_UNEXPLAINED")
    chk("T7 计入有发现", r["状态"], "有发现")

    print("\nRESULT=%s 失败%d项" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
    if FAILS:
        for f in FAILS:
            print("  - %s" % f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
