# -*- coding: utf-8 -*-
"""「已知结构差异」守卫：定额基价的恒等式到底是三项还是四项。

背景（2026-11-19）：Chief 收到「A13 族（轨道式基础铺拆费）基价含 D 类架线费/回程费，
所以「基价 = 人工+材料+机械」对它不成立，全库校验必须排除 A13 族」这条，要求写成
「已知结构差异」用例，防止下一个人把它当 bug 修。

我独立核了一遍，**结论要改**：`quota` 表里有 `其他` 列，而 A13 那些差额**恰好等于「其他」**。
按四项式（基价 = 人工+材料+机械+其他）校验，**全库 20,984 行全部成立**。

所以这不是「某一族的特例」，是**三项式本身写漏了一项**。
「排除 A13 族」会把 B10 / 9-3 / B7- 那 70 条继续留在红里，还会被当成缺陷。

本脚本把这件落成守卫：
  K1 四项式全库成立（容差 1 分：只允许 2 条 1 分舍入差）
  K2 三项式不成立的行必须**全部**是「其他 ≠ 0」的（差额与「其他」一致，除已登记的 2 条舍入）
  K3 A13 族的三项式差额逐条等于「其他」——结构事实，不是缺陷
  K4 守卫：四项式一旦出现不成立 → 红（说明有人改了分量没改基价）
  K5 守卫：三项式不成立条数若骤降为 0（例如把「其他」硬并进机械费）→ 也报，
     因为那会改变金额口径，必须有人明确说这是有意为之

用法：python tools\\qa\\qa_quota_identity_structure.py
退出码：0 全过；1 有 FAIL；2 环境错（库不在）
"""
from __future__ import annotations

import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
Q = Decimal("0.01")
TOL = Decimal("0.01")

# 已登记：两项式差额与「其他」差 1 分，属舍入，不是结构差异
ROUNDING_KNOWN = {("B10-6", "12.83", "12.84"), ("B10-30", "38.00", "37.99")}

RESULTS = []


def rec(tag, ok, detail):
    RESULTS.append((tag, ok, detail))
    print("[%s] %-50s %s" % ("OK  " if ok else "FAIL", tag, detail), flush=True)


def dec(v) -> Decimal:
    return Decimal(str(v if v is not None else 0)).quantize(Q, rounding=ROUND_HALF_UP)


def main() -> int:
    if not os.path.exists(DB):
        print("ENV_INCOMPLETE 缺 %s" % DB)
        return 2
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute("select 编号,名称,基价,人工费,材料费,机械费,其他 from quota "
                       "where trim(coalesce(编号,''))<>''").fetchall()
    con.close()
    print("RUN_AT %s ｜ 库内（编号非空）%d 行"
          % (__import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"), len(rows)))
    print("=" * 90)

    three_bad, four_bad = [], []
    for r in rows:
        b = dec(r["基价"])
        s3 = dec(r["人工费"]) + dec(r["材料费"]) + dec(r["机械费"])
        o = dec(r["其他"])
        if abs(b - s3) > TOL:
            three_bad.append((r["编号"], b - s3, o))
        if abs(b - s3 - o) > TOL:
            four_bad.append((r["编号"], b - s3 - o))

    # K1
    rec("K1 四项式 基价==人+材+机+其他 全库成立", not four_bad,
        "%d/%d 成立 ｜ 不成立 %d 条 %s"
        % (len(rows) - len(four_bad), len(rows), len(four_bad), four_bad[:3] or ""))

    # K2
    off = [(c, str(d), str(o)) for c, d, o in three_bad if abs(d - o) > TOL]
    unexpected = [x for x in off if x not in ROUNDING_KNOWN]
    rec("K2 三项式不成立者，差额必等于「其他」（除已登记的 2 条舍入）",
        not unexpected,
        "三项式不成立 %d 条 ｜ 差额≠其他 %d 条 ｜ 未登记 %d 条 %s"
        % (len(three_bad), len(off), len(unexpected), unexpected[:3] or ""))
    for x in ROUNDING_KNOWN:
        print("     已登记舍入（差额与「其他」差 1 分）：%s" % (x,))

    # K3
    a13 = [r for r in rows if r["编号"].startswith("A13-")]
    a13_bad = [(c, d, o) for c, d, o in three_bad if c.startswith("A13-")]
    a13_ok_other = all(abs(d - o) <= TOL for _, d, o in a13_bad)
    rec("K3 A13 族：三项式差额逐条等于「其他」（结构事实，不是缺陷）",
        a13_ok_other and len(a13_bad) > 0,
        "A13 族 %d 条，三项式不成立 %d 条，差额与「其他」一致=%s"
        % (len(a13), len(a13_bad), a13_ok_other))

    # K4 守卫：四项式若被破坏 → 红
    print()
    print("守卫生效条件（供下一个人看）：")
    print("  · K1 红 ⇒ 有人改了分量没改基价（或改了基价没改分量）——这是**真缺陷**，要查")
    print()

    # K5 守卫：三项式不成立条数骤降为 0 → 报
    rec("K5 三项式不成立条数不应为 0（否则「其他」被并进别的项）",
        len(three_bad) > 0,
        "当前 %d 条（0.591%%）——这些年本来就是靠「其他」项闭合的" % len(three_bad))

    print("=" * 90)
    fails = [r for r in RESULTS if not r[1]]
    print("QUOTA_IDENTITY=%s  checks=%d fail=%d" % ("FAIL" if fails else "PASS",
                                                    len(RESULTS), len(fails)))
    if fails:
        for t, _, d in fails:
            print("  FAIL %s  %s" % (t, d))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
