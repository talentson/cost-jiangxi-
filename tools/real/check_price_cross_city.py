# -*- coding: utf-8 -*-
"""信息价横向离群门禁：同材质、同期次、同单位，跨市比价，找「只有这一市独高/独低」的行。

由来（2026-11-13 实测）：2021-06「铁件」九个市价格 5.00–7.80，景德镇 8.03，
比其他 8 市中位 5.55 高 44.7%，而其他市对预算价只高 4.5%——不是市场水平，是本市独高。
该行 price_ocr_before / price_src / suspect_flag 全空，库内无从判断是原值还是改过。
而「水」那批带 PENDING_50X 标记，说明机检覆盖到了水、没覆盖到铁件这类「独占一行」的品目。

判据（每条都能单独判红）：
  X1 离群：同 (issue,name,unit) 下该市价相对「其他市中位」偏离 > 阈值（默认 40%）
  X2 独档：同 (issue,name,unit) 只有该市一行、无任何横向参照 → 记「无参照」，不算离群也不算通过
  X3 缺溯源：被 X1 判离群的行，若 price_ocr_before/price_src/suspect_flag 全空 → 提示「无从判断」

用法：python tools\\real\\check_price_cross_city.py 2021-06 [--th 40]
退出码：0=PASS（无离群或有可疑标），1=有离群且无标，2=用法错误
"""
import argparse
import collections
import statistics
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"


def dirty_keys(rows):
    """同城同期同 (名,spec,单位) 出现多行 → 该 key 结构可疑（spec 未拆）。

    rows: [(name, spec, unit, city), ...]
    返回可疑的 (name, spec, unit) 集合。
    """
    per_city = collections.Counter((r[0], (r[1] or "").strip(), r[2], r[3]) for r in rows)
    return {(k[0], k[1], k[2]) for k, v in per_city.items() if v > 1}


def main(argv=None):
    ap = argparse.ArgumentParser(description="信息价横向离群门禁")
    ap.add_argument("issue", help="期次，如 2021-06")
    ap.add_argument("--th", type=float, default=40.0, help="离群阈值（百分比），默认 40")
    ap.add_argument("--mad", type=float, default=15.0,
                    help="参照组收敛判据：MAD/median %% 上限，默认 15")
    ap.add_argument("--minref", type=int, default=4,
                    help="参照组最少市数（不含被检行），默认 4")
    ap.add_argument("--db", default=DB)
    a = ap.parse_args(argv)

    c = sqlite3.connect(a.db)
    rows = c.execute(
        "select name, ifnull(spec,'') spec, unit_norm, city, price, price_ocr_before, "
        "price_src, suspect_flag, page, seq, id "
        "from info_price where issue=? and ifnull(usable,0)=1 and price is not null "
        "and price_scope='CITY_市本级'", (a.issue,)).fetchall()

    # 分组键必须带规格：只按 (名称,单位) 会把 DN300 与 DN1500 混成一组，
    # 实测造出 410 行假离群（承插混凝土排水管 1750 vs 200 全是不同管径）。
    groups = {}
    for nm, sp, un, ct, pr, ob, ps, sf, pg, sq, iid in rows:
        groups.setdefault((nm, sp.strip(), un), []).append(
            (ct, float(pr), ob, ps, sf, pg, sq, iid))

    # ── 结构可疑：spec 把多个规格压成一个串时，行与规格的对应关系已丢失 ──
    # 实测 2021-06 花岗岩人行道板：全城共用 spec='1000*420*150 1000*300*120 600*600*30'、
    # 同页同序 p68/49，每城 2–3 行价 65–114。此时按 (名,spec,单位) 分组等于没分组，
    # 「其他市中位」混着三个规格、没有物理意义 —— 整组只能判「结构可疑」，不能判离群。
    dirty_key = dirty_keys([(r[0], r[1], r[2], r[3]) for r in rows])
    struct_dirty = 0

    outliers, noref, loose = [], 0, 0
    judged = 0
    for (nm, sp, un), lst in groups.items():
        if (nm, sp.strip(), un) in dirty_key:
            struct_dirty += len(lst)
            continue
        if len(lst) < 3:
            noref += 1
            continue
        for i, (ct, pr, ob, ps, sf, pg, sq, iid) in enumerate(lst):
            others = [x[1] for j, x in enumerate(lst) if j != i]
            if len(others) < a.minref:
                loose += 1
                continue
            om = statistics.median(others)
            if om <= 0:
                loose += 1
                continue
            # 收敛判据用 MAD（中位绝对偏差）而不是 (max-min)/median：
            # (max-min) 被单点撑爆，两个真信号会被整组跳过。实测把可判从 734 提到 1902。
            mad = statistics.median([abs(x - om) for x in others])
            mad_pct = mad / om * 100
            if mad_pct > a.mad:
                loose += 1
                continue
            judged += 1
            dev = (pr - om) / om * 100
            if abs(dev) > a.th:
                flagged = bool(ob or ps or sf)
                outliers.append((nm, sp, un, ct, pr, om, dev, flagged, pg, sq, iid, len(lst),
                                 mad_pct, True))

    print("== 信息价横向离群门禁 %s ==" % a.issue)
    print("  参与比价的 (名称,规格,单位) 组 %d；组内不足 3 市（无参照）%d 组"
          % (len(groups), noref))
    total_cmp = judged + loose
    print("  **判决覆盖率 %.1f%%**：可判 %d / 参与比较 %d；因参照不收敛或样本不足跳过 %d"
          % (judged / total_cmp * 100 if total_cmp else 0, judged, total_cmp, loose))
    print("  离群行（|相对其他市中位| > %.0f%% 且参照 MAD/median <= %.0f%%）: %d"
          % (a.th, a.mad, len(outliers)))
    unflag = [o for o in outliers if not o[7]]
    print("  其中**无任何可疑标记**的: %d" % len(unflag))
    for o in sorted(outliers, key=lambda t: -abs(t[6]))[:20]:
        nm, sp, un, ct, pr, om, dev, fl, pg, sq, iid, k, ssp, rv = o
        print("    %-14s %-8s %-3s %-6s 价%-9.2f 其他市中位%-8.2f %+7.1f%% 参照离散%.0f%% 标=%s p%s/%s"
              % (nm[:14], (sp or "")[:8], un or "", ct, pr, om, dev, ssp,
                 "Y" if fl else "**N**", pg, sq))
    if len(outliers) > 20:
        print("    …… 另有 %d 行" % (len(outliers) - 20))

    # ── 纵向裁决：横向只出候选，定性必须看本城自己历史上是不是也这样 ──
    # 本期价 vs 本城其他期中位：
    #   |dev| <= 20%  → 长期稳定 → 地域差价（不阻塞，表内注明）
    #   |dev| >  40%  → 本期突变 → 疑似录入/OCR → 待核（阻塞）
    #   其间          → 灰区 → 待核（宁可报，不放过）
    # 纵向基准必须用「邻近期」而不是全史中位：跨 5 年的全史中位会把正常涨价
    # 判成本期突变（实测 91 行里 71 行被误判）。窗口 = 该期前后各 WINDOW 期。
    WINDOW = 3
    order = [r[0] for r in c.execute("select distinct issue from info_price order by issue")]
    try:
        idx = order.index(a.issue)
    except ValueError:
        idx = None

    hist = {}
    for nm, sp, un, ct, pr, iss in c.execute(
            "select name, ifnull(spec,''), unit_norm, city, price, issue from info_price "
            "where ifnull(usable,0)=1 and price is not null and price_scope='CITY_市本级'"):
        hist.setdefault((nm, sp.strip(), un, ct), {})[iss] = float(pr)

    verdict = {"地域差价": 0, "本期突变": 0, "灰区": 0, "无可比历史": 0}
    detail = []
    for o in outliers:
        nm, sp, un, ct, pr = o[0], o[1], o[2], o[3], o[4]
        allh = hist.get((nm, sp, un, ct), {})
        if idx is None:
            near = {k: v for k, v in allh.items() if k != a.issue}
        else:
            lo, hi = max(0, idx - WINDOW), min(len(order) - 1, idx + WINDOW)
            win = set(order[lo:hi + 1]) - {a.issue}
            near = {k: v for k, v in allh.items() if k in win}
        if len(near) < 2:
            verdict["无可比历史"] += 1
            detail.append((o, "无可比历史", None, len(near)))
            continue
        hm = statistics.median(list(near.values()))
        hdev = (pr - hm) / hm * 100 if hm else 999
        if abs(hdev) <= 20:
            verdict["地域差价"] += 1
            tag = "地域差价"
        elif abs(hdev) > 40:
            verdict["本期突变"] += 1
            tag = "本期突变"
        else:
            verdict["灰区"] += 1
            tag = "灰区"
        detail.append((o, tag, hdev, len(near)))

    print("\n== 纵向裁决（本期价 vs 本城邻近期中位，窗口前后各 3 期）==")
    for k, v in verdict.items():
        print("  %-8s %3d" % (k, v))

    block = [d for d in detail if d[1] in ("本期突变", "灰区")]
    print("\n  需回原页核（本期突变/灰区）: %d 行" % len(block))
    for o, tag, hdev, hn in sorted(block, key=lambda t: -abs(t[2] or 0))[:20]:
        nm, sp, un, ct, pr, om, dev, fl, pg, sq, iid, k, mad, rv = o
        print("    %-14s %-8s %-3s %-6s 本期%-9.2f 横向%+6.1f%% 纵向%+7.1f%%(%d期) %s p%s/%s"
              % (nm[:14], (sp or "")[:8], un or "", ct, pr, dev, hdev or 0, hn, tag, pg, sq))

    print("\nCROSS_CITY_RESULT=%s 离群=%d 判决覆盖=%.1f%% 需核=%d 结构可疑=%d"
          % ("FAIL" if (block or struct_dirty or noref) else "PASS", len(outliers),
             judged / total_cmp * 100 if total_cmp else 0, len(block), struct_dirty))
    return 1 if (block or struct_dirty or noref) else 0


if __name__ == "__main__":
    raise SystemExit(main())
