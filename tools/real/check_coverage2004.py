# -*- coding: utf-8 -*-
"""五专业 2004 覆盖率表校验（正式表替换后仍须通过）。

数据侧交付 / 替换的文件：`out\\2004真单价闭环\\2004覆盖率_五专业.json`（schema 固定）。
本校验只验结构自洽，不重算基价：
  - 5 专业齐全（安装/土建/装饰/市政/园林）；
  - 通过 ≤ 抽样 且 覆盖率 = 通过/抽样×100（容差 0.11，表内保留 1 位）；
  - 状态 REAL 才计入「正式覆盖」，否则标待核实并 FAIL；
  - 口径/来源/施工期非空（没有出处的覆盖率不可引用）。

复现：python tools\\real\\check_coverage2004.py [--path <json>]   # exit 0 = PASS
"""
import argparse
import json
import os
import sys

WS = r"D:\dsh\计价软件"
DEFAULT = os.path.join(WS, "out", "2004真单价闭环", "2004覆盖率_五专业.json")
SPEC = ("安装", "土建", "装饰", "市政", "园林")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=DEFAULT)
    a = ap.parse_args()
    if not os.path.exists(a.path):
        print("COVERAGE2004=FAIL 缺文件：%s" % a.path)
        return 1
    data = json.load(open(a.path, encoding="utf-8"))
    rows = data.get("专业") or []
    got = [r.get("专业") for r in rows]
    bad = []
    if sorted(got) != sorted(SPEC):
        bad.append("专业集合不符：%s（应 %s）" % (got, list(SPEC)))
    for r in rows:
        n, s = r.get("通过"), r.get("抽样")
        cov = r.get("覆盖率")
        if not isinstance(n, int) or not isinstance(s, int) or s <= 0:
            bad.append("%s 通过/抽样非整数" % r.get("专业"))
            continue
        if n > s:
            bad.append("%s 通过 %d > 抽样 %d" % (r.get("专业"), n, s))
        exp = round(n / s * 100, 1)
        if cov is None or abs(float(cov) - exp) > 0.11:
            bad.append("%s 覆盖率 %s ≠ 通过/抽样 %.1f" % (r.get("专业"), cov, exp))
        if r.get("状态") != "REAL":
            bad.append("%s 状态=%s（正式覆盖须 REAL）" % (r.get("专业"), r.get("状态")))
    for k in ("口径", "来源", "施工期"):
        if not str(data.get(k) or "").strip():
            bad.append("缺 %s（没有出处的覆盖率不可引用）" % k)

    print("COVERAGE2004=%s 专业=%d" % (a.path, len(rows)))
    for r in rows:
        print("  %-4s 通过 %5s / 抽样 %5s  覆盖率 %5s%%  状态 %s" % (
            r.get("专业"), r.get("通过"), r.get("抽样"), r.get("覆盖率"), r.get("状态")))
    if bad:
        print("COVERAGE2004_RESULT=FAIL")
        for b in bad:
            print("  - " + b)
        return 1
    print("COVERAGE2004_RESULT=PASS（5 专业齐全、覆盖率自洽、出处齐全；替换正式表后同 schema 直接跑）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
