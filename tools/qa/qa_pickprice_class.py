# -*- coding: utf-8 -*-
"""「待择价」拆两档的可机检判据（计价测试 2026-11-13，Chief 派）。

判据（顺序即优先级）：
  候选集 = 同期、同品目【整词相等】、同 spec_key、有价
  ① 本市多价待择：候选里 city=工程所在市 且 ≥2 条不同价  → 缺择价依据，等来源优先级
  ② 本市无该档  ：候选里 city=工程所在市 为 0 条          → 判未匹配，不再等择价
  ③ 本市单价可取：候选里 city=工程所在市 恰好 1 条        → 可直接用（不属本判据范围）
「异品目」不进候选：名称必须整词相等（`盲道吸水砖`/`彩色吸水砖` ≠ `吸水砖`），不做子串。
"""
import sqlite3, collections, sys

DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
CITY = "景德镇"


def candidates(con, name, spec_key, issue="2021-06"):
    q = ("select city, price, count(*) from info_price "
         "where issue=? and name=? and ifnull(spec_key,'')=? and price>0 and usable=1 "
         "group by city, price")
    return con.execute(q, (issue, name, spec_key)).fetchall()


def classify(cands, city=CITY):
    local = [c for c in cands if c[0] == city]
    prices = {round(c[1], 4) for c in local}
    if len(prices) >= 2:
        return "本市多价待择", sorted(prices)
    if len(prices) == 1:
        return "本市单价可取", sorted(prices)
    return "本市无该档", sorted({round(c[1], 4) for c in cands})


def selftest():
    cases = [
        ("全外市候选", [("鹰潭", 35.0, 1), ("抚州", 37.0, 1)], "本市无该档"),
        ("本市多价", [("景德镇", 30.0, 1), ("景德镇", 33.0, 1)], "本市多价待择"),
        ("本市单价", [("景德镇", 30.0, 1), ("南昌", 31.0, 1)], "本市单价可取"),
        ("空候选", [], "本市无该档"),
        ("本市同价重复", [("景德镇", 30.0, 2)], "本市单价可取"),
    ]
    bad = 0
    for why, cands, want in cases:
        got, _ = classify(cands)
        ok = got == want
        print(f"  [{'PASS' if ok else 'FAIL'}] {why:<14} → {got:<10} (期望 {want})")
        bad += (not ok)
    return bad


if __name__ == "__main__":
    print("== 判据自测（必须红/必须绿）==")
    bad = selftest()
    con = sqlite3.connect(DB, uri=True)
    print("\n== 活库：表-05 待择价 10 行逐行判定 ==")
    rows = [("吸水砖", "200*100*60")]  # 10 行同一物料
    for name, sp in rows:
        cands = candidates(con, name, sp)
        st, ps = classify(cands)
        print(f"  {name} {sp}：候选 {len(cands)} 条 {cands}")
        print(f"      → {st}")
    # 异品目对照：不整词会误收
    for alt in ("盲道吸水砖", "彩色吸水砖"):
        print(f"  异品目对照 {alt}：{candidates(con, alt, '200*100*60')}")
    print(f"\nPICKPRICE_SELFTEST={'PASS' if bad==0 else 'FAIL'} 失败={bad}")
    sys.exit(0 if bad == 0 else 1)
