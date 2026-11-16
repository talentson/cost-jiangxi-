# -*- coding: utf-8 -*-
"""impact 判据（W3）：编辑日志必须带前后金额，否则台账算不出差额。

派工依据（Chief 2026-11-16 W3 裁决 A）：impact 放进 `operation_log.payload`，不新开表。
字段规格：

    "impact": {"scope", "code",
               "before": {"unit_price", "amount"},
               "after":  {"unit_price", "amount"},
               "delta_amount",        // after − before，正＝增加
               "basis",               // 现值列 or engine_recalc
               "source"}              // recorded | unrecorded

四条硬要求（进判据，不只写在文档里）：
  ① 同一写事务内取 before/after —— 判据无法验证，记为已知边界；
  ② source 只许 recorded/unrecorded；recorded 必须有 delta_amount，unrecorded 必须 null
     （不许用"重算两遍"顶替，那属推定值）；
  ③ revoke-conv / replay-* 也要写 impact，否则累计差额漏段 —— 五个 action 全覆盖；
  ④ basis 必须写明 before 取自现值列还是引擎重算值。

**delta 我自己算**：`delta_amount` 必须等于 `after.amount − before.amount`（±0.01）。
不读它自报的数——今天所有假绿都是「读自报」。

legacy 处理：impact 落地前的旧日志没有这个字段，按基线时间放行并计清单，
基线用 `--baseline` 显式生成（落 json），不写死在代码里。

用法：
    python tools\\qa\\impact_gate.py                 # 按基线判
    python tools\\qa\\impact_gate.py --baseline      # 生成/刷新基线
退出码：0 无 FAIL / 1 有 FAIL / 2 用法错误
"""
import argparse
import glob
import json
import os
import sqlite3
import sys
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))
import total_gate as TG  # noqa: E402

BASELINE = os.path.join(WS, "out", "qa", "impact_baseline.json")
SCAN_ROOTS = ("out/projects", "out/_验收")
IMPL_ACTIONS = ("set-composition", "apply-conv", "revoke-conv", "revoke-composition",
                "replay-composition", "replay-conv")


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def _iter_dbs(roots=None):
    for root in (roots or SCAN_ROOTS):
        base = os.path.join(WS, root)
        if not os.path.isdir(base):
            continue
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git")]
            if "_tmp" in d.replace("\\", "/").split("/") and any(
                    s.startswith("pytest-") for s in d.replace("\\", "/").split("/")):
                dirs[:] = []
                continue
            for f in files:
                if f == "project.db":
                    yield os.path.join(d, f)


def load_baseline():
    if not os.path.isfile(BASELINE):
        return None
    try:
        return json.load(open(BASELINE, encoding="utf-8"))
    except (OSError, ValueError):
        return None


REASON_CODES = ("NOT_CONSUMED", "NO_AFTER", "NO_BASE", "NO_X_ITEM", "DEFERRED_FEE", "UNKNOWN")
ZERO_DELTA_EXEMPT = ("replay-composition", "replay-conv")


def check_impact(imp, action=None):
    """校验一条 impact。返回 findings 列表（空＝合法）。

    action 用于语义判据：`delta_amount == 0` 且不是 replay-* 时，必须有 reason_code
    说明「为什么没变」。这条补的正是「只看自洽抓不到」的洞 ——
    `delta == after − before` 在两边相等时恒成立，历史行 #4（撤销后 Δ=0）就是这么混过去的。
    replay-* 的 Δ=0 是正确语义（同参数重放），不判可疑。
    """
    out = []
    if not isinstance(imp, dict):
        return [{"code": "I0_NOT_DICT", "msg": "impact 不是对象：%r" % (type(imp).__name__,)}]
    src = str(imp.get("source") or "").strip()
    if src not in ("recorded", "unrecorded"):
        out.append({"code": "I1_BAD_SOURCE",
                    "msg": "impact.source=%r 不在 {recorded, unrecorded}" % (imp.get("source"),)})
    if not str(imp.get("basis") or "").strip():
        out.append({"code": "I2_NO_BASIS",
                    "msg": "impact.basis 为空——必须写明 before 取自现值列还是引擎重算值"})
    for k in ("scope", "code"):
        if not str(imp.get(k) or "").strip():
            out.append({"code": "I3_MISSING_FIELD", "msg": "impact.%s 为空" % k})
    rc = imp.get("reason_code")
    if rc is not None and str(rc).strip() not in REASON_CODES:
        out.append({"code": "I10_BAD_REASON_CODE",
                    "msg": "reason_code=%r 不在枚举 %s" % (rc, list(REASON_CODES))})
    before = imp.get("before") or {}
    after = imp.get("after") or {}
    delta = imp.get("delta_amount")

    if src == "recorded":
        for side, obj in (("before", before), ("after", after)):
            if not isinstance(obj, dict) or "amount" not in obj:
                out.append({"code": "I4_NO_SIDE_AMOUNT",
                            "msg": "recorded 但 impact.%s.amount 缺失" % side})
        if delta in (None, ""):
            out.append({"code": "I5_RECORDED_NO_DELTA",
                        "msg": "source=recorded 却没有 delta_amount"})
        else:
            try:
                b = TG.D(before.get("amount"))
                a = TG.D(after.get("amount"))
                d = TG.D(delta)
                if abs((a - b) - d) > TG.Decimal("0.01"):
                    out.append({"code": "I6_DELTA_MISMATCH",
                                "msg": "delta_amount=%s ≠ after−before=%s（差 %s）"
                                       % (d, a - b, d - (a - b))})
            except (ValueError, TypeError) as e:
                out.append({"code": "I7_DELTA_UNPARSABLE", "msg": "金额不可解析：%s" % e})
        # Z0 语义判据：Δ=0 但不是 replay-* → 必须有 reason_code 说明为什么没变
        if delta not in (None, "") and str(action or "") not in ZERO_DELTA_EXEMPT:
            try:
                if TG.D(delta) == 0 and str(rc or "").strip() in ("", "UNKNOWN"):
                    out.append({"code": "Z0_ZERO_DELTA_NO_REASON",
                                "msg": "Δ=0（action=%s）却没有可用的 reason_code（%r）——"
                                       "「delta == after−before」在两边相等时恒成立，只看自洽抓不到"
                                       % (action, rc)})
            except (ValueError, TypeError):
                pass
    else:                                    # unrecorded
        if delta not in (None, ""):
            out.append({"code": "I8_UNRECORDED_HAS_DELTA",
                        "msg": "source=unrecorded 却给了 delta_amount=%r——"
                               "推定值不得冒充记录值" % (delta,)})
    return out


def scan(roots=None):
    base = load_baseline()
    base_ts = (base or {}).get("baseline_ts")
    rows_all, fails, legacy = 0, [], []
    by_action = {}
    for db in _iter_dbs(roots):
        try:
            con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
        except sqlite3.DatabaseError:
            continue
        try:
            tabs = {r[0] for r in con.execute(
                "select name from sqlite_master where type='table'")}
            if "operation_log" not in tabs:
                continue
            try:
                logs = con.execute(
                    "select id, ts, action, payload from operation_log").fetchall()
            except sqlite3.DatabaseError:
                continue
            for lid, ts, action, payload in logs:
                rows_all += 1
                by_action[action] = by_action.get(action, 0) + 1
                try:
                    p = json.loads(payload) if payload else {}
                except (TypeError, ValueError):
                    p = {}
                imp = p.get("impact") if isinstance(p, dict) else None
                if imp is None:
                    rec = {"db": _rel(db), "id": lid, "ts": ts, "action": action}
                    # impact 落地前的旧日志：按基线放行并计清单
                    if base_ts and str(ts or "") <= str(base_ts):
                        legacy.append(rec)
                    elif base_ts is None:
                        legacy.append(dict(rec, why="无基线，按 legacy 计入清单"))
                    else:
                        fails.append(dict(rec, code="I9_NO_IMPACT",
                                          msg="基线之后的日志缺 impact（action=%s）" % action))
                    continue
                for f in check_impact(imp, action=action):
                    fails.append({"db": _rel(db), "id": lid, "ts": ts,
                                  "action": action, "code": f["code"], "msg": f["msg"]})
        except sqlite3.DatabaseError:
            pass
        finally:
            con.close()
    return {"logs": rows_all, "fails": fails, "legacy": legacy,
            "by_action": by_action, "baseline_ts": base_ts}


def make_baseline():
    r = scan()
    ts = max([str(x.get("ts") or "") for x in r["legacy"]] or [""])
    os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
    payload = {"baseline_ts": ts, "legacy_count": len(r["legacy"]),
               "note": "impact 落地基线：ts <= baseline_ts 的日志无 impact 时记 legacy，不追补、不推定"}
    with open(BASELINE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    print("IMPACT_BASELINE 已写：ts=%r legacy=%d" % (ts, len(r["legacy"])))
    print("  → %s" % _rel(BASELINE))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="impact 判据")
    ap.add_argument("--baseline", action="store_true", help="生成/刷新基线")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    if a.baseline:
        return make_baseline()

    r = scan()
    print("== impact 判据（编辑日志前后金额）==")
    print("  日志 %d 条 ｜ 违规 %d ｜ legacy %d ｜ 基线 ts=%r"
          % (r["logs"], len(r["fails"]), len(r["legacy"]), r["baseline_ts"]))
    print("  动作分布：%s" % ("、".join("%s×%d" % kv for kv in sorted(r["by_action"].items())) or "无"))
    miss = [x for x in r["fails"] if x["code"] == "I9_NO_IMPACT"]
    if miss:
        by = {}
        for x in miss:
            by[x["action"]] = by.get(x["action"], 0) + 1
        print("  缺 impact：%d 条（%s）" % (len(miss),
                                        "、".join("%s×%d" % kv for kv in sorted(by.items()))))
    for x in r["fails"][:12]:
        print("   !! %s id=%s %s  %s  %s" % (x["db"], x["id"], x["action"], x["code"], x["msg"]))
    if len(r["fails"]) > 12:
        print("   …… 另有 %d 条" % (len(r["fails"]) - 12))
    cov = [a for a in IMPL_ACTIONS if a not in r["by_action"]]
    if cov:
        print("  未见日志的动作（可能是本阶段未发生，不是通过）：%s" % "、".join(cov))
    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)
    print("IMPACT_GATE_RESULT=%s 违规=%d legacy=%d"
          % ("FAIL" if r["fails"] else "PASS", len(r["fails"]), len(r["legacy"])))
    return 1 if r["fails"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
