# -*- coding: utf-8 -*-
"""表-14 总造价层 + 精确换算判据：都读 out\\_验收\\W4_两行取费 这份**记录值**快照。

派工依据（Chief 2026-11-16）：
  ① 精确判据用引擎真实规则路径，别用自称的假规则（假 rule_uid 不进 traces / cost_split）；
  ② 总造价层按**逐项闭合**判：`Δtotal == ΔA + ΔC + ΔI + ΔK`，不是只看差值相等；
  ③ `last_log_id IS NULL` 的行必须排除 —— 那是加列前的历史行，混进「相邻两行」
     会得出 Δtotal=0 的假结论（文书在合盛路 10 行同批快照上踩过同一形态）。

对象（实测 2026-11-16 17:09）：
```
fee_result 列：id/regime/payload/total/created_at/last_log_id
  id=1 total=60209.43 last_log_id=None  A=16356.28   ← 历史行，排除
  id=2 total=60209.43 last_log_id=2     A=16356.28
  id=3 total=73994.03 last_log_id=3     A=28183.34
```
"""
import json
import os
import sqlite3
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(WS, "out", "_验收", "W4_两行取费", "project.db")


def _rows():
    """读 fee_result，**排除 last_log_id IS NULL**（加列前的历史行）。"""
    if not os.path.isfile(DB):
        pytest.skip("两行取费快照缺失：%s" % DB)
    con = sqlite3.connect(Path(os.path.abspath(DB)).as_uri() + "?mode=ro", uri=True)
    try:
        cols = [d[1] for d in con.execute("pragma table_info(fee_result)")]
        if "last_log_id" not in cols:
            pytest.skip("fee_result 无 last_log_id 列，无法排除历史行")
        rows = con.execute(
            "select id, total, last_log_id, payload from fee_result"
            " where last_log_id is not null order by id").fetchall()
    finally:
        con.close()
    out = []
    for rid, total, logid, payload in rows:
        try:
            p = json.loads(payload) if payload else {}
        except (TypeError, ValueError):
            continue
        out.append({"id": rid, "total": total, "last_log_id": logid, "p": p})
    return out


def _d(x):
    return D(str(x).replace(",", "").strip()) if x not in (None, "") else None


def test_total_delta_closes_on_components():
    """总造价层：Δtotal == ΔA + ΔC + ΔI + ΔK（逐项闭合，±0.01）。"""
    rows = _rows()
    if len(rows) < 2:
        pytest.skip("排除历史行后只剩 %d 行，无「相邻两行」可比" % len(rows))
    a, b = rows[-2], rows[-1]

    d_total = _d(b["total"]) - _d(a["total"])
    keys = [("A", "分部分项"), ("C", "总价措施"), ("M", "措施合计"),
            ("O", "其他项目"), ("I", "规费"), ("K", "税金")]
    parts, used = [], []
    for k, label in keys:
        va, vb = _d(a["p"].get(k)), _d(b["p"].get(k))
        if va is None or vb is None:
            continue
        if k == "M" and "C" in a["p"] and "C" in b["p"]:
            continue                      # 有 C 就不再用 M，避免重复计
        parts.append((label, vb - va))
        used.append(k)
    if len(parts) < 2:
        pytest.skip("两行 payload 里可取的费用项不足（只用上 %s），无法逐项闭合" % used)

    s = sum((v for _l, v in parts), D("0"))
    detail = " ｜ ".join("%s %+.2f" % (l, v) for l, v in parts)
    print("\n[总造价层] id=%s→%s Δtotal=%+.2f ｜ 逐项：%s ｜ Σ=%+.2f ｜ 差=%+.2f"
          % (a["id"], b["id"], d_total, detail, s, d_total - s))
    assert abs(d_total - s) <= D("0.01"), (
        "Δtotal %s ≠ Σ逐项 %s（差 %s）：%s" % (d_total, s, d_total - s, detail))


def test_precise_trace_uses_real_rule():
    """精确判据：从任一行 payload 的 `items[].subs[].traces` 取真规则，判 after/before == 系数。

    注意路径：`cost_split`/`traces` 在 `items[].subs[]`，**不在 `items[]`**；
    traces 的键是中文（换算ID / 前 / 后 / 系数）。
    """
    rows = _rows()
    if not rows:
        pytest.skip("无有效 fee_result 行")
    hit = None
    for r in rows[::-1]:
        for it in (r["p"].get("items") or []):
            for s in (it.get("subs") or []):
                for t in (s.get("traces") or []):
                    if "系数" in t and "前" in t and "后" in t:
                        hit = (r["id"], it.get("code"), s.get("quota"), t)
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            break
    if not hit:
        pytest.skip("payload 里没有带「系数/前/后」的系数换算轨迹（可能该次取费时换算已被覆盖）")

    rid, code, quota, t = hit
    before, after, k = _d(t["前"]), _d(t["后"]), _d(t["系数"])
    print("\n[精确] fee_result id=%s 清单=%s 定额=%s：%s → %s，系数 %s"
          % (rid, code, quota, before, after, k))
    assert before and before > 0, "换算前基数 %s 为 0" % before
    assert abs(after / before - k) <= D("0.01"), (
        "比值 %.6f ≠ 系数 %s（%s → %s）" % (float(after / before), k, before, after))
