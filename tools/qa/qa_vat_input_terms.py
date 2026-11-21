# -*- coding: utf-8 -*-
"""进项税额填写判据（Chief 2026-11-19 定的填数规则，机械化）。

规矩原文：
  K1/K2 必须与 K3/K4 同构：`税额 = 含税额 / (1 + r) * r`
  不许写成 `材料费 * r`，也不许直接塞 res.material（那是把含税额当税额）。

由 `K1 = M/(1+r)*r` 反解隐含税率：`r = K1 / (材料费 − K1)`
  · 若 K1 == 材料费        → 分母为 0，量纲错（把含税额当税额）→ 红
  · 若 K1 >  材料费        → 更错 → 红
  · 若 K1 > 0 且 r 不在 [1%, 20%] → 税率不合常理 → 红（除非有出处，需显式登记）
  · 若 材料费 > 0 而 K1 == 0 → 缺源（现状），不得当作「已算」；由 zero_assumed 判据接管

两种模式：
  --selftest  用合成数据证明每条判据**能红**（不等引擎改完就能证明）
  --live      跑 9 个专业样例，统计当前有多少「材料/机械非 0 但 K1/K2 缺」
"""
from __future__ import annotations

import os
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

R_MIN, R_MAX = D("0.01"), D("0.20")
TOL = D("0.0005")


def implied_rate(amount: D, tax: D):
    """由 税额 = 金额/(1+r)*r 反解 r；分母非正返回 None（量纲错）。"""
    base = amount - tax
    if base <= 0:
        return None
    return tax / base


def judge(amount: D, tax: D, label: str) -> list:
    """返回问题列表（空＝合规）。amount=材料费/机械费，tax=K1/K2。"""
    v = []
    if amount <= 0 and tax > 0:
        v.append("%s：金额为 0 却有税额 %s——没有计税基数" % (label, tax))
        return v
    if amount <= 0:
        return v                       # 本来就 0，合法
    if tax == 0:
        v.append("%s：金额 %s > 0 但税额为 0（缺源，须披露，不得算作已算）" % (label, amount))
        return v
    if tax >= amount:
        v.append("%s：税额 %s >= 含税额 %s —— 把含税额当税额，量纲错" % (label, tax, amount))
        return v
    r = implied_rate(amount, tax)
    if r is None:
        v.append("%s：反解不出税率" % label)
    elif not (R_MIN <= r <= R_MAX):
        v.append("%s：隐含税率 %.3f%% 不在 %s%%–%s%% ，需出处登记"
                 % (label, r * 100, R_MIN * 100, R_MAX * 100))
    return v


def selftest() -> int:
    print("== 自证：每条判据都能红 ==")
    cases = [
        ("① 直接把材料费当税额（量纲错）", D("100"), D("100"), True),
        ("② 税额大于含税额",              D("100"), D("120"), True),
        ("③ 按 13% 正解（100/(1.13)*0.13=11.50）", D("100"), D("11.50"), False),
        ("④ 按 9% 正解",                 D("100"), D("8.26"), False),
        ("⑤ 金额>0 但税额 0（缺源）",        D("100"), D("0"), True),
        ("⑥ 金额=0 税额=0（合法）",          D("0"), D("0"), False),
        ("⑦ 隐含税率 40%（不合常理）",        D("100"), D("28.57"), True),
    ]
    fails = 0
    for name, amt, tax, expect_red in cases:
        probs = judge(amt, tax, name)
        got_red = bool(probs)
        ok = got_red == expect_red
        r = implied_rate(amt, tax)
        print("  [%s] %-26s 金额=%-8s 税额=%-9s 隐含率=%-9s %s"
              % ("OK  " if ok else "FAIL", name, amt, tax,
                 ("%.2f%%" % (r * 100)) if r is not None else "—",
                 probs[0][:44] if probs else "合规"))
        if not ok:
            fails += 1
    print()
    print("VAT_SELFTEST=%s  fail=%d" % ("PASS" if not fails else "FAIL", fails))
    return 0 if not fails else 1


def live() -> int:
    from tools.engine.pricing import price_project
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
    SAMPLE = [("建筑工程", "A1-1"), ("装饰工程", "3-275"), ("安装工程", "C1-455"),
              ("园林绿化工程", "231"), ("桩基工程", "A2-10"),
              ("金属结构制作安装工程", "A6-126"),
              ("混凝土木构件制作安装工程", "A4-1"),
              ("人工大型土石方工程", "A1-1"), ("机械大型土石方工程", "A1-100")]

    def mk(no):
        b = BillItem(code="010101001001", name="复核", feature="", unit="m2", qty=D("100"),
                     price=D("0"), amount=D("0"))
        b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D("100"),
                                  price=D("0"), amount=D("0")))
        return Project(name="VAT", units=[Unit(name="U", sections=[Section(name="S", bills=[b])])])

    print("== live：当前 K1/K2 填写状况 ==")
    print("%-24s %-10s %-8s %-10s %-8s %s" % ("专业", "材料", "K1", "机械", "K2", "判定"))
    print("-" * 92)
    bad = 0
    for prof, no in SAMPLE:
        res = price_project(mk(no), system_id="jx-2008-2004", profession=prof)
        k1 = D(str(res.fee.get("K1", 0)))
        k2 = D(str(res.fee.get("K2", 0)))
        p = judge(res.material, k1, "材料") + judge(res.machine, k2, "机械")
        if p:
            bad += 1
        print("%-24s %-10s %-8s %-10s %-8s %s"
              % (prof, res.material, k1, res.machine, k2, p[0][:40] if p else "合规"))
    print()
    print("VAT_LIVE=%s  有问题的专业 %d/%d" % ("FAIL" if bad else "PASS", bad, len(SAMPLE)))
    print("注：现状 K1/K2 恒为 0，所以这里的「缺源」是已知缺口，等引擎按规则填入后再看 V1/V2 是否红。")
    return 1 if bad else 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if "--live" in sys.argv:
        return live()
    print(__doc__)
    print("用法： --selftest ｜ --live")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
