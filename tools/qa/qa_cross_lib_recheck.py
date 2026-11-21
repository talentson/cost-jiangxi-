# -*- coding: utf-8 -*-
"""复验引擎的 `cross_lib_hits`（2026-11-19）。

金标准来自我自己 09:40 那份实证（`out\qa\跨库借价实证_20261119.md`）：
  六专业用 A1-1 组价 → 除「建筑工程」外 5 个都应披露跨库（映射库 X → 命中 tj2005）
  反向对照：只在 zs2005 的 3-275 给「建筑工程」组价 → 应披露 1 条（tj2005 → zs2005）
  查不到（ZZ-9999）→ 只进 missing，**不进** cross_lib_hits

四条判据：
  V1 五条该报的都报了（按 专业/映射库/命中库/编号 四条对）
  V2 建筑工程（A1-1）不得有披露（本就命中本库）
  V3 反向对照必须披露，且方向正确
  V4 查不到的不得进 cross_lib_hits（只能进 missing）
"""
from __future__ import annotations

import json
import os
import sys
from decimal import Decimal as D

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine.pricing import PROFESSION_LIB, price_project   # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

EXPECT_CROSS = {"装饰工程", "安装工程", "市政建筑工程", "市政安装工程", "园林绿化工程"}
RESULTS = []


def rec(tag, ok, detail):
    RESULTS.append((tag, ok, detail))
    print("[%s] %-52s %s" % ("OK  " if ok else "FAIL", tag, detail))


def mk(code: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=D("100"), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=code, name="", unit="", qty=D("100"),
                              price=D("0"), amount=D("0")))
    return Project(name="cross_lib复验", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


def hits_of(res):
    """取 cross_lib_hits，兼容 dict 列表 / 字符串列表 两种形态。"""
    raw = getattr(res, "cross_lib_hits", None)
    if raw is None:
        return None
    return list(raw)


def main() -> int:
    print("RUN_AT %s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 96)
    has_field = hasattr(price_project(mk("A1-1"), system_id="jx-2008-2004",
                                      profession="建筑工程"), "cross_lib_hits")
    rec("V0 PriceResult 带 cross_lib_hits 字段", has_field, "hasattr=%s" % has_field)
    if not has_field:
        print("字段不存在 → 后续无法复验")
        return 1

    print()
    print("%-12s %-8s %-8s %s" % ("专业", "映射库", "披露条数", "cross_lib_hits 原文"))
    print("-" * 96)
    detail = {}
    for prof, lib in PROFESSION_LIB.items():
        res = price_project(mk("A1-1"), system_id="jx-2008-2004", profession=prof)
        h = hits_of(res)
        detail[prof] = {"mapped": lib, "hits": h, "missing": list(res.missing),
                        "a1": str(res.fee.get("A1"))}
        print("%-12s %-8s %-8s %s" % (prof, lib, len(h), json.dumps(h, ensure_ascii=False)[:70]))

    # V1 五条
    want = EXPECT_CROSS
    got = {p for p, d in detail.items() if d["hits"]}
    rec("V1 该报的五条都报了", got == want,
        "应报=%s ｜ 实报=%s ｜ 多=%s 少=%s"
        % (sorted(want), sorted(got), sorted(got - want), sorted(want - got)))

    # V1b 每条内容对得上（命中库必须是 tj2005）
    bad = []
    for p in got:
        txt = json.dumps(detail[p]["hits"], ensure_ascii=False)
        if "tj2005" not in txt or "A1-1" not in txt:
            bad.append((p, txt[:60]))
    rec("V1b 每条披露含命中库 tj2005 与编号 A1-1", not bad, str(bad[:2] or "全部命中"))

    # V2 建筑不得有
    rec("V2 建筑工程（本库命中）不得披露", not detail["建筑工程"]["hits"],
        "披露=%s" % (detail["建筑工程"]["hits"] or "无"))

    # V3 反向对照
    res = price_project(mk("3-275"), system_id="jx-2008-2004", profession="建筑工程")
    h3 = hits_of(res)
    txt3 = json.dumps(h3, ensure_ascii=False)
    rec("V3 反向对照 3-275 必须披露（tj2005→zs2005）",
        bool(h3) and "zs2005" in txt3 and "3-275" in txt3,
        "披露=%s ｜ fee.A1=%s ｜ missing=%s" % (txt3[:70], res.fee.get("A1"), res.missing or "无"))

    # V4 查不到只进 missing
    res = price_project(mk("ZZ-9999"), system_id="jx-2008-2004", profession="建筑工程")
    h4 = hits_of(res)
    rec("V4 查不到（ZZ-9999）不进 cross_lib_hits，只进 missing",
        (not h4) and bool(res.missing),
        "披露=%s ｜ missing=%s" % (h4 or "无", res.missing[:1]))

    print()
    print("=" * 96)
    fails = [r for r in RESULTS if not r[1]]
    print("CROSS_LIB_REVIEW=%s  checks=%d fail=%d"
          % ("FAIL" if fails else "PASS", len(RESULTS), len(fails)))
    out = os.path.join(WS, "out", "qa", "cross_lib_复验_%s.json"
                       % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S"))
    import io
    json.dump({"run_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
               "detail": detail, "results": [[t, o, d] for t, o, d in RESULTS]},
              io.open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("产物 %s" % os.path.basename(out))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
