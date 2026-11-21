# -*- coding: utf-8 -*-
"""表-09 双口径逐项对照判据（数据层，消费 `out\\外援\\表09_双口径逐项对照.csv`）。

为什么要有它（2026-11-19）：
  外援给出 48 项「含风险 / 不含风险」逐项对照，结论「48/48 差 0.00」。
  但本件风险额全为 0，`0.00 == 0.00` 恒成立——**退化复绿**，证明不了
  「风险额 ≠ 0 时风险费怎么进单价」。判据必须把这条记 SKIP 并让**结论行不许写 PASS**。

另定一处口径（本次真实发现，已报组内）：
  外援报「表-09 合价合计 258,753.22 vs 源件表-04 258,753.27，差 0.05（舍入）」。
  实测不是舍入，是**两种求和口径**：
    口径 A  逐项 (单价 × 工程量) 各取 2 位，再求和  = 258,753.27  ← 与源件表-04 **精确相等**
    口径 B  全精度累加，最后一次取 2 位            = 258,753.22  ← 外援报的那个数
  两个数都算对，但参照物不同：表-04 走的是口径 A（造价软件通行做法）。
  本判据两个口径分别算、分别对参照，并把 A−B=0.05 写进结论，避免被当成舍入误差抹掉。

判据：
  ① 项数 = 48 ｜ 无缺页
  ② 逐行「差 = 含风险 − 不含风险」
  ③ 逐行「判据」列与实际比较一致
  ④ 口径 A 合计 == 表-04 分部分项 258,753.27（差 0.00）
  ⑤ 口径 B 合计 == 258,753.22，且 A−B == 0.05（口径差，非舍入错）
  ⑥ 风险额 ≠ 0 的项才判「风险费进单价」；本件 0 项 → SKIP（退化复绿·未验证）

退出码：0=无 FAIL；1=有 FAIL；2=用法错误。
结论行：`T09_DUAL_CALIBER=PASS` 或 `PASS_WITH_DEGRADED`（存在退化复绿 SKIP 时）
        或 `FAIL`。**有退化复绿时绝不写 PASS。**
"""
from __future__ import annotations

import csv
import io
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CSV = os.path.join(WS, "out", "外援", "表09_双口径逐项对照.csv")

Q = Decimal("0.01")
EXPECT_ROWS = 48
TABLE04_FENBU = Decimal("258753.27")
TABLE09_TOTAL = Decimal("258753.22")
DEGRADED = "退化复绿·未验证"

OK, BAD, NA = [], [], []
QUIET = False


def _say(msg):
    if not QUIET:
        print(msg)


def chk(name, cond, detail=""):
    if cond:
        OK.append(name)
        _say("%-56s PASS %s" % (name, detail))
    else:
        BAD.append(name)
        _say("%-56s FAIL %s" % (name, detail))


def skip(name, why):
    NA.append(name)
    _say("%-56s SKIP %s" % (name, why))


def D(x):
    s = (x or "").strip()
    return Decimal(s) if s else Decimal("0")


def load(path=None):
    return list(csv.DictReader(io.open(path or CSV, encoding="utf-8-sig")))


def judge(rows):
    """跑 ①–⑥，返回 (fail 数, skip 数, 是否退化复绿)。quiet 由模块级 QUIET 控制。"""
    global OK, BAD, NA
    OK, BAD, NA = [], [], []

    chk("① 项数 = %d（实际 %d）" % (EXPECT_ROWS, len(rows)), len(rows) == EXPECT_ROWS)
    pages_bad = [r["清单编码"] for r in rows if r["判据"].strip() == "缺页"]
    chk("① 无缺页", not pages_bad, "缺页=%s" % pages_bad[:4])

    bad_diff = [r["清单编码"] for r in rows
                if (D(r["含风险综合单价"]) - D(r["不含风险综合单价"])).quantize(Q, ROUND_HALF_UP)
                != D(r["差"]).quantize(Q, ROUND_HALF_UP)]
    chk("② 逐行「差 = 含风险 − 不含风险」", not bad_diff, "不符=%s" % bad_diff[:4])

    mismatch = [r["清单编码"] for r in rows
                if (r["判据"].strip() == "OK")
                != (D(r["差"]).quantize(Q) == D(r["应等于(风险额/工程量)"]).quantize(Q))]
    chk("③ 判据列与「差 == 应等于」一致", not mismatch, "不一致=%s" % mismatch[:4])

    a = sum((D(r["不含风险综合单价"]) * D(r["工程量"])).quantize(Q, ROUND_HALF_UP) for r in rows)
    chk("④ 口径 A（逐项取整后求和）= 表-04 分部分项 %.2f" % TABLE04_FENBU,
        a == TABLE04_FENBU, "实测 %s（差 %s）" % (a, (a - TABLE04_FENBU).quantize(Q)))

    b = sum(D(r["不含风险综合单价"]) * D(r["工程量"]) for r in rows).quantize(Q, ROUND_HALF_UP)
    chk("⑤ 口径 B（全精度累加后取整）= %.2f" % TABLE09_TOTAL,
        b == TABLE09_TOTAL, "实测 %s（差 %s）" % (b, (b - TABLE09_TOTAL).quantize(Q)))
    chk("⑤ A−B=0.05 属两种求和口径之差，不是舍入错",
        (a - b).quantize(Q) == Decimal("0.05"), "A−B=%s" % (a - b).quantize(Q))

    nz = [r for r in rows if D(r["应等于(风险额/工程量)"]).quantize(Q) != Decimal("0.00")]
    degraded = not nz

    # ⑦ 合计闭合（并入外援 judge_t09_dual.py 的第三条，2026-11-19）：
    #    Σ逐项差 == Σ(风险额/量)。它与 ③ 不是同一层——
    #    ③ 只查「判据列标注」与逐行算术是否自相矛盾；一行可以「差≠应等于 且 判据=RED」而自洽，
    #    这时 ③ 过、⑦ 才抓得到总额不闭合。两条都留，不是重复。
    diff_sum = sum(D(r["差"]) for r in rows).quantize(Q, ROUND_HALF_UP)
    risk_sum = sum(D(r["应等于(风险额/工程量)"]) for r in rows).quantize(Q, ROUND_HALF_UP)
    chk("⑦ 合计闭合：Σ逐项差 %s == Σ风险额/量 %s%s"
        % (diff_sum, risk_sum, "（本件退化 0.00==0.00）" if degraded else ""),
        diff_sum == risk_sum, "差 %s" % (diff_sum - risk_sum).quantize(Q))
    if nz:
        chk("⑥ 风险额非 0 的 %d 项：差 == 风险额/工程量" % len(nz),
            all(D(r["差"]).quantize(Q) == D(r["应等于(风险额/工程量)"]).quantize(Q) for r in nz))
    else:
        skip("⑥ 风险额 ≠ 0 时风险费如何进单价",
             "本件 %d/%d 风险额均为 0，`0.00 == 0.00` 恒成立 → %s；"
             "**不得据此说风险费逻辑已验证**" % (len(rows), len(rows), DEGRADED))
    return len(BAD), len(NA), degraded


def verdict(n_bad, n_na, degraded):
    if n_bad:
        return "FAIL"
    return "PASS_WITH_DEGRADED" if degraded else "PASS"


def main(argv=()):
    global QUIET
    from argv_strict import parse
    opt = parse(argv, {"--selftest": 0},
                usage="chk_t09_dual_caliber.py [--selftest]",
                prog="chk_t09_dual_caliber.py")
    if opt.get("--selftest"):
        return selftest()
    if not os.path.exists(CSV):
        print("用法错误：找不到 %s" % CSV)
        return 2
    rows = load()
    need = ["清单编码", "工程量", "不含风险综合单价", "含风险综合单价", "差",
            "应等于(风险额/工程量)", "判据"]
    lack = [c for c in need if c not in (rows[0] if rows else {})]
    if lack:
        print("用法错误：CSV 缺列 %s（实际列：%s）" % (lack, list(rows[0].keys())))
        return 2
    print("CSV：%s（%d 行）" % (os.path.relpath(CSV, WS), len(rows)))
    n_bad, n_na, degraded = judge(rows)
    v = verdict(n_bad, n_na, degraded)
    if degraded:
        print("")
        print("★ 本件风险额全为 0：⑥ 无判据对象，本次结果属「%s」。" % DEGRADED)
        print("  要真判「风险额≠0 时风险费怎么进单价」，需一份设了风险额的件，")
        print("  或按模板公式（MaterialRiskAmount / IIF(Quantity=0,1,Quantity)）造数，")
        print("  模板层公式已单独验：tools\\reports\\chk_t09_rpt_templates.py（13 条）。")
    print("\nT09_DUAL_CALIBER=%s pass=%d fail=%d skip=%d%s"
          % (v, len(OK), n_bad, n_na, "（%s）" % DEGRADED if degraded else ""))
    # 效力词（06 文档 §19）：④ 有源件锚（表-04 分部分项），其余为自洽/口径核对。
    print("效力：④ 为「与源件一致」（锚＝表-04 分部分项 258,753.27；一手坐标："
          "建筑工程.xls 表-04 (4,3)〔0起〕=R5c4，交叉表-08 (90,9)=R91c10 同为该值）；"
          "⑤ 对的是外部中间值；①②③⑥⑦ 为自洽性检查。")
    return 0 if not n_bad else 1


def selftest():
    """先证明能红，再说能绿。反例 1–3 借用外援 judge_t09_dual.py，反例 4 为本判据独有。"""
    global QUIET
    base = load()
    cases = []

    b1 = [dict(x) for x in base]
    b1[0]["含风险综合单价"] = str(D(b1[0]["不含风险综合单价"]) + Decimal("0.05"))
    cases.append(("反例1 改了单价没改差", b1))

    b2 = [dict(x) for x in base]
    b2[1]["应等于(风险额/工程量)"] = "0.05"
    cases.append(("反例2 有风险额但单价未加", b2))

    b3 = [dict(x) for x in base]
    b3[2]["判据"] = "缺页"
    cases.append(("反例3 缺页", b3))

    b4 = [dict(x) for x in base]
    b4[3]["工程量"] = str(D(b4[3]["工程量"]) + Decimal("1"))
    cases.append(("反例4 工程量被改（口径 A 对不上表-04）", b4))

    # 反例5（⑦ 独有）：某行 差≠应等于 但判据老实标成 RED（③ 会过），总额因此不闭合
    b5 = [dict(x) for x in base]
    b5[4]["差"] = "0.00"
    b5[4]["应等于(风险额/工程量)"] = "0.05"
    b5[4]["判据"] = "RED"
    cases.append(("反例5 判据标 RED 但总额不闭合（③ 过、⑦ 红）", b5))

    QUIET = True
    fails = 0
    rows = []
    for name, rs in cases:
        n_bad, _n_na, _dg = judge(rs)
        ok = n_bad > 0
        rows.append((name, n_bad, "✔ 能红" if ok else "✘ 假绿"))
        fails += 0 if ok else 1
    n_bad, n_na, dg = judge(base)
    ok = n_bad == 0
    rows.append(("正例 真实数据", n_bad, ("✔ 能绿（%s）" % DEGRADED) if (ok and dg) else ("✔ 能绿" if ok else "✘ 误红")))
    fails += 0 if ok else 1
    QUIET = False

    print("=== 自测：四个反例必须红，真实数据必须绿 ===")
    for name, n_bad, tag in rows:
        print("%-42s fail=%d  %s" % (name, n_bad, tag))
    if dg:
        print("\n★ 正例的正确结论是 PASS_WITH_DEGRADED（%s），不是 PASS。" % DEGRADED)
    print("\nT09_DUAL_SELFTEST=%s fail=%d" % ("PASS" if fails == 0 else "FAIL", fails))
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
