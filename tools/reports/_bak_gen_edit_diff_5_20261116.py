# -*- coding: utf-8 -*-
"""表-14 编辑前后对比（W3）。读取 `operation_log.payload.impact` 出**真差额**。

规格（Chief 2026-11-16 裁决，方案 A，impact 放 payload，不新开表）：
  impact = {scope, code, before{unit_price,amount}, after{unit_price,amount},
            delta_amount, basis: "现值列|engine_recalc", source: "recorded|unrecorded"}

分层判据（两层不可混）：
  ① 清单层（可判）：Σdelta_amount(recorded) == Σ(after.amount) − Σ(before.amount) ±0.01
  ② 总造价层：需要 impact 里带 project 级前后总造价，或另给 summary 前后；
     只到 boq_item 级时**记 UNVER**——不拿"重算两遍"顶替。
     另：**编辑差额 ≠ 送审−审定**（后者含 0.945 下浮与措施/规费/税金），这两者不可互校，
     今天 D4 判据刚在同一处栽过（Σ五项 5,992,251.43 vs 总造价 5,662,677.60，差正好是下浮额）。

旧日志（无 impact）：标 `legacy` 并单独列清单，**不追补、不推定**。

用法：
  python tools\\reports\\gen_edit_diff.py [--project <project.db>]
产物：out\\reports\\edit_diff\\编辑留痕对比_<工程>.csv / .md
退出码：0 判据全过 / 1 判据不过 / 2 用法或数据缺失
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
from decimal import Decimal as D, InvalidOperation
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(WS, "out", "reports", "edit_diff")
TOL = D("0.01")

ACTION_ZH = {
    "set-composition": "改组价（挂定额/含量）",
    "apply-conv": "套换算",
    "revoke-conv": "撤销换算",
    "replay-composition": "重放组价",
    "replay-conv": "重放换算",
    "revoke-edit": "撤销编辑",
}


def _dec(v):
    if v in (None, ""):
        return None
    try:
        return D(str(v))
    except (InvalidOperation, ValueError):
        return None


def _summ(action, d):
    if action in ("set-composition", "replay-composition"):
        comps = d.get("comps") or []
        det = d.get("detail") or []
        priced = [x for x in det if x.get("unit_price") not in (None, "")]
        return "组价 %d 条（%d 条有单价）；%s" % (
            len(comps), len(priced),
            "、".join("%s×%s" % (c[0], c[1]) for c in comps[:3]))
    if action in ("apply-conv", "replay-conv"):
        return "定额 %s 套换算，系数 %s，目标 %s" % (
            d.get("quota", "?"), d.get("coef", "?"), d.get("target", "?"))
    if action in ("revoke-conv", "revoke-edit"):
        return "撤销：id=%s，定额 %s，系数 %s" % (
            d.get("id", "?"), d.get("quota", "?"), d.get("coef", "?"))
    return "、".join("%s=%s" % (k, v) for k, v in list(d.items())[:3])


# 动作未生效：换算/套价没真正作用到金额上 —— 这是功能缺陷
_NOT_EFFECTIVE = ("NOT_CONSUMED", "NO_X_ITEM")
# 仅缺金额记录：动作本身生效了，只是台账算不出金额
_MISSING_AMOUNT = ("NO_AFTER", "NO_BASE")


def _note_for(srcs, why, code=None):
    """把 unrecorded 分两档，并把判定依据一起写出来。

    优先用机器可读的 `impact.reason_code`；缺失时回退中文关键词，且**在说明里注明是回退判的**——
    否则引擎换一句文案，这一档就会悄悄从「缺陷」退化成「仅缺记录」，又一个看起来干净的假绿。
    """
    if srcs == "recorded":
        return ""
    code = (code or "").strip() or "unknown"
    if code in _NOT_EFFECTIVE:
        tier = "动作未生效（缺陷）"
    elif code in _MISSING_AMOUNT:
        tier = "仅缺金额记录"
    elif any(k in (why or "") for k in ("尚未被", "不支持换算", "未生效", "未应用", "原值")):
        tier = "动作未生效（缺陷）"
        code += "（按关键词判定）"
    else:
        tier = "仅缺金额记录"
        if code == "unknown":
            code += "（按关键词判定）"
    return "%s｜reason_code=%s｜原文：%s" % (tier, code, why or "引擎未给原因")


def _suspect_of(r):
    """Chief 2026-11-16 裁决：Δ=0 且 action ∉ replay-*、又没有 reason_code 说明 → 可疑。
    replay-* 的 Δ=0 是正确语义（同参数重放），必须开口子；有 reason_code 说明也不判。
    只看 delta == after − before 的判据会放行这类行：两边相等，它自洽。"""
    if r.get("来源") != "recorded":
        return False
    d = _dec(r.get("差额"))
    if d is None or d != 0:
        return False
    act = str(r.get("action_raw") or "")
    if act.startswith("replay") or "重放" in str(r.get("动作") or ""):
        return False
    code = str(r.get("reason_code") or "unknown").strip()
    return code in ("", "unknown") or code.startswith("unknown")
def _fee_layers(path):
    """总造价层：相邻两行 total 之差（记录值）。返回 (verdict, info)。
    自己开一只只读连接——复用调用方的连接会撞上它已 close（今天真踩过）。"""
    import sqlite3 as _s
    from pathlib import Path as _P
    try:
        _c = _s.connect(_P(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True)
    except Exception as e:
        return "UNVER", {"原因": "fee_result 读不到：%s" % e}
    try:
        rows = list(_c.execute("select id, total, payload from fee_result order by id"))
    except Exception as e:
        _c.close()
        return "UNVER", {"原因": "fee_result 读不到：%s" % e}
    _c.close()
    if len(rows) < 2:
        return "UNVER", {"原因": "fee_result 仅 %d 行，无相邻两行可比（不拿单行推差）"
                         % len(rows)}
    (i1, t1, p1), (i2, t2, p2) = rows[-2], rows[-1]
    if t1 in (None, "") or t2 in (None, ""):
        return "UNVER", {"原因": "相邻两行 total 有空值（id=%s/%s）" % (i1, i2)}

    def _A(payload):
        try:
            items = json.loads(payload or "{}").get("items") or []
            return sum(D(str(x.get("amount") or "0")) for x in items)
        except Exception:
            return None

    if (p1 or "") == (p2 or ""):
        # 同一份 payload 存了两行（同一批重跑的常见形态）：不是编辑前后，不能拿它算差
        return "UNVER", {"原因": "相邻两行 payload 相同（id=%s/%s），疑似同批重跑，非编辑前后" % (i1, i2)}
    a1, a2 = _A(p1), _A(p2)
    info = {"相邻行": "id=%s → id=%s" % (i1, i2),
            "Δtotal": str((D(str(t2)) - D(str(t1))).quantize(D("0.01"))),
            "ΔA": (None if a1 is None or a2 is None
                   else str((a2 - a1).quantize(D("0.01"))))}
    return "OK", info


def _viol_list(rows):
    """没有成品列时，用 来源+金额是否齐 判违约行（recorded 但 before/after/delta 缺一）。"""
    out = []
    for r in rows:
        if r["来源"] != "recorded":
            continue
        if any(_dec(r[k]) is None for k in ("改前金额", "改后金额", "差额")):
            out.append(r)
    return out


def _layer_ok(pairs):
    """清单层自洽：Σdelta == Σafter − Σbefore（pairs 为 (before, after, delta) 的 Decimal）。
    空集合返回 None——空集合恒真，不能算通过。"""
    pairs = [x for x in pairs if None not in x]      # 金额解析不出来的一律排除，不在和里当 0
    if not pairs:
        return None
    b = sum((x[0] for x in pairs), D("0"))
    a = sum((x[1] for x in pairs), D("0"))
    d = sum((x[2] for x in pairs), D("0"))
    return abs((a - b) - d) <= TOL


def selftest():
    """证明清单层判据**能绿也能红**：一致 → True；差额对不上 → False；空集 → None。"""
    ok1 = _layer_ok([(D("100.00"), D("130.00"), D("30.00"))]) is True
    ok2 = _layer_ok([(D("100.00"), D("130.00"), D("25.00"))]) is False
    ok3 = _layer_ok([(D("100.00"), D("130.00"), D("30.00")),
                     (D("50.00"), D("80.00"), D("30.00"))]) is True
    ok4 = _layer_ok([]) is None
    ok5 = _note_for("unrecorded", "真实库换算尚未被 unit_price 消费").startswith("动作未生效")
    ok6 = _note_for("unrecorded", "撤销后无子目，after 不成立").startswith("仅缺金额记录")
    ok7 = _note_for("recorded", "") == ""
    # 有 reason_code 时以代码为准，且说明里要带出代码
    ok8 = (_note_for("unrecorded", "文案随便写", "NOT_CONSUMED").startswith("动作未生效")
           and "reason_code=NOT_CONSUMED" in _note_for("unrecorded", "文案随便写", "NOT_CONSUMED"))
    ok9 = (_note_for("unrecorded", "尚未被消费", "NO_AFTER").startswith("仅缺金额记录"))
    # 缺代码 + 无关键词 → 保守落到「仅缺记录」，但必须标 unknown，不许假装知道
    ok10 = "reason_code=unknown" in _note_for("unrecorded", "说不清的原因")
    # Δ=0 判据三支：revoke 无说明→可疑；replay Δ=0→不可疑；有 reason_code→不可疑
    ok11 = _suspect_of({"来源": "recorded", "差额": "0.00", "action_raw": "revoke-conv",
                        "动作": "撤销换算", "reason_code": ""}) is True
    ok12 = _suspect_of({"来源": "recorded", "差额": "0.00", "action_raw": "replay-conv",
                        "动作": "重放换算", "reason_code": ""}) is False
    ok13 = _suspect_of({"来源": "recorded", "差额": "0.00", "action_raw": "revoke-conv",
                        "动作": "撤销换算", "reason_code": "NO_CHANGE"}) is False
    print("SELFTEST 一致→绿 %s ｜ 对不上→红 %s ｜ 多行→绿 %s ｜ 空集→N/A %s"
          % (ok1, ok2, ok3, ok4))
    print("SELFTEST 分档 换算未生效→缺陷 %s ｜ 撤销无after→仅缺记录 %s ｜ recorded→空 %s"
          % (ok5, ok6, ok7))
    print("SELFTEST reason_code 优先 %s ｜ 代码压过文案 %s ｜ 缺失标 unknown %s"
          % (ok8, ok9, ok10))
    print("SELFTEST Δ=0 revoke→可疑 %s ｜ replay→放行 %s ｜ 有说明→放行 %s"
          % (ok11, ok12, ok13))
    _ok = all((ok1, ok2, ok3, ok4, ok5, ok6, ok7, ok8, ok9, ok10, ok11, ok12, ok13))
    print("EDIT_DIFF_SELFTEST=%s" % ("PASS" if _ok else "FAIL"))
    return 0 if _ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=os.path.join(
        WS, "out", "projects", "real", "白改黑-合盛路", "project.db"))
    a = ap.parse_args(argv)
    p = os.path.abspath(a.project)
    if not os.path.exists(p):
        print("MISSING %s" % p)
        return 2
    con = sqlite3.connect(Path(p).as_uri() + "?mode=ro", uri=True)
    row = con.execute("select name from project limit 1").fetchone()
    proj = (row[0] if row else None) or os.path.basename(os.path.dirname(p))
    itab = {r[0]: (r[1], r[2]) for r in con.execute("select id, code, name from boq_item")}
    by_code = {r[0]: r[1] for r in con.execute("select code, id from boq_item")}

    logs = list(con.execute(
        "select id, ts, action, target, payload, result, operator "
        "from operation_log order by ts, id"))
    rows, legacy, rec = [], [], []
    sum_before = sum_after = sum_delta = D("0")
    prev_ts, bad = "", []
    for rid, ts, action, target, payload, result, operator in logs:
        try:
            d = json.loads(payload or "{}")
        except Exception:
            d = {}
        imp = d.get("impact") if isinstance(d, dict) else None
        t = str(target).strip()
        item_id = None
        if t.isdigit():
            hit = con.execute("select id from boq_item where id=?", (int(t),)).fetchone()
            item_id = hit[0] if hit else None
        if item_id is None:
            item_id = by_code.get(t)
        code, name = (itab.get(item_id) or (t, ""))

        if not isinstance(imp, dict):
            legacy.append(rid)
            before = after = delta = ""
            note = "legacy（无 impact 字段，2026-11-16 前的日志；不追补、不推定）"
            basis = srcs = ""
        else:
            b, af = (imp.get("before") or {}), (imp.get("after") or {})
            before = b.get("amount") or ""
            after = af.get("amount") or ""
            delta = imp.get("delta_amount")
            basis = imp.get("basis") or ""
            srcs = imp.get("source") or ""
            _why = imp.get("reason") or imp.get("note") or ""
            if _dec(delta) == 0 and d.get("comps"):
                # Δ=0 时把本次组价写出来：与现值相同 → 多为真无变化；不同 → before 可能取晚了
                _why = (_why + " ｜本次组价=%s" % d.get("comps")).strip(" ｜")
            note = _note_for(srcs, _why, imp.get("reason_code"))
            if srcs == "recorded":
                bd, ad, dd = _dec(before), _dec(after), _dec(delta)
                if None in (bd, ad, dd):
                    bad.append("#%s recorded 但金额不全（before=%s after=%s delta=%s）"
                               % (rid, before, after, delta))
                else:
                    rec.append(rid)
                    sum_before += bd
                    sum_after += ad
                    sum_delta += dd
        if ts < prev_ts:
            bad.append("#%s 时间倒退 %s < %s" % (rid, ts, prev_ts))
        prev_ts = ts
        cur = con.execute("select ref_amount from boq_item where id=?",
                          (item_id,)).fetchone() if item_id else None
        rows.append({
            "log_id": rid, "时间": ts, "动作": ACTION_ZH.get(action, action),
            "清单编码": code, "清单名称": name,
            "摘要": _summ(action, d) if isinstance(d, dict) else "",
            "改前金额": before, "改后金额": after, "差额": delta,
            "依据": basis, "来源": srcs, "reason_code": (imp or {}).get(
                "reason_code") or ("" if not isinstance(imp, dict) else "unknown"),
            "action_raw": action, "说明": note,
            "结果": result or "", "操作人": operator or "",
            "清单当前合价(现值·非差额)": (("%.2f" % float(cur[0]))
                                    if cur and cur[0] not in (None, "") else ""),
        })
    con.close()

    # 判据 ① 清单层自洽。
    # 0 条 recorded 时是**空集合自洽**（Σ=0、差=0 恒成立），必须记 N/A 而不是 PASS——
    # 今天已经被空集合恒真坑过一次（C8 三条在缺源态下的 na），这里不重复。
    gap = (sum_after - sum_before) - sum_delta
    chk_list = _layer_ok([(_dec(r["改前金额"]), _dec(r["改后金额"]), _dec(r["差额"]))
                          for r in rows if r["来源"] == "recorded"])
    # ③ 自洽但语义可疑：撤销/套换算类，Δ 为 0。delta == after − before 成立（都 0），
    #    所以"只看自洽"的判据会放行；但它通常意味着算 before 时状态已变。
    _suspect = [r for r in rows if _suspect_of(r)]
    # 判据 ② 总造价层：清单级 impact 不足以下结论，记 UNVER（不重算顶替）
    chk_proj = None
    # 判据 ③ 行数守恒
    # 行数守恒含四桶：legacy ｜ recorded 合格 ｜ recorded 违约（三件套不全）｜ unrecorded。
    # 少算「违约」这一桶，就会在坏数据上给出假红或假绿。
    _viol = _viol_list(rows)
    chk_rows = (len(rows) == len(legacy) + len(rec) + len(_viol)
                + sum(1 for r in rows if r["来源"] == "unrecorded"))

    os.makedirs(OUT, exist_ok=True)
    base = os.path.join(OUT, "编辑留痕对比_%s" % proj.replace(os.sep, "_"))
    keys = list(rows[0].keys()) if rows else ["log_id"]
    with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write("# 表-14 编辑前后对比 · %s\n\n" % proj)
        fh.write("共 **%d** 条编辑 ｜ 带 impact 且 recorded **%d** 条 ｜ legacy **%d** 条 ｜ 未记录 `unrecorded` **%d** 条\n\n"
                 % (len(rows), len(rec), len(legacy),
                    sum(1 for r in rows if r["来源"] == "unrecorded")))
        fh.write("> **两条不可混的口径**：\n"
                 "> 1. 本表的差额是「编辑后 − 编辑前」；\n"
                 "> 2. 结算汇总里的差是「送审 − 审定」，含 0.945 下浮与措施／规费／税金的差，"
                 "**两者不可互校**（今天 D4 判据刚在同一处栽过：Σ五项 5,992,251.43 vs 总造价 "
                 "5,662,677.60，差正好是下浮额 329,573.83）。\n\n")
        import datetime as _dt
        fh.write("> 生成时刻：%s（汇报测试结果请一并带时刻与 pytest 汇总行原文）\n\n"
                 % _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        if legacy:
            fh.write("> legacy 清单（无 impact，属 2026-11-16 前的历史日志）：%s\n\n"
                     % "、".join("#%s" % x for x in legacy[:40])
                     + ("…" if len(legacy) > 40 else ""))
        fh.write("| log# | 时间 | 动作 | 清单 | 名称 | 改前 | 改后 | 差额 | 依据 | 来源 | 说明 | 操作人 |\n")
        fh.write("|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            fh.write("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |\n"
                     % (r["log_id"], r["时间"], r["动作"], r["清单编码"], r["清单名称"],
                        r["改前金额"], r["改后金额"], r["差额"], r["依据"], r["来源"],
                        r["说明"].replace("|", "／"), r["操作人"]))

    import datetime as _dt
    print("生成时刻：%s" % _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("工程：%s ｜ 编辑 %d ｜ recorded %d ｜ legacy %d ｜ unrecorded %d"
          % (proj, len(rows), len(rec), len(legacy),
             sum(1 for r in rows if r["来源"] == "unrecorded")))
    print("清单层：Σ改前 %s ｜ Σ改后 %s ｜ Σ差额 %s ｜ 自洽差 %s → %s"
          % (sum_before, sum_after, sum_delta, gap,
             "N/A（0 条 recorded，无校验对象）" if chk_list is None
             else ("PASS" if chk_list else "FAIL")))
    _fv, _fi = _fee_layers(a.project)
    if _fv == "OK":
        print("总造价层：Δtotal=%s（记录值 %s）｜ΔA=%s ｜ 桥接 Δtotal≈ΔA+ΔC+ΔI+ΔK 需两行带齐 C/I/K，本版不推定"
              % (_fi.get("Δtotal"), _fi.get("相邻行"), _fi.get("ΔA")))
    else:
        print("总造价层：UNVER（%s）" % _fi.get("原因"))
    if _suspect:
        print("可疑·Δ=0（自洽但语义存疑：何时取的 before？）：%s"
              % "、".join("#%s %s" % (r["log_id"], r["动作"]) for r in _suspect))
    print("产物：%s.csv / .md" % base)
    # 终态要把总造价层算进来：清单层绿而总造价层 UNVER 时，不能写 PASS
    _fv2 = locals().get("_fv")
    if bad or not chk_rows or chk_list is False:
        _res = "FAIL"
    elif _suspect:
        _res = "SUSPECT"
    elif chk_list is None:
        _res = "UNVER"
    elif _fv2 == "OK":
        _res = "PASS"
    else:
        _res = "PASS_WITH_UNVER"      # 清单层绿、总造价层无可判对象
    print("EDIT_DIFF=%s 判据：清单层=%s 行数守恒=%s legacy=%d 违约=%d 可疑=%d"
          % (_res, chk_list, chk_rows, len(legacy), len(_viol), len(_suspect)))
    for b in bad:
        print("  !! %s" % b)
    for r in _suspect:
        print("  ?? #%s %s Δ=0：before=%s after=%s（自洽，但撤销/换算通常应改变金额）"
              % (r["log_id"], r["动作"], r["改前金额"], r["改后金额"]))
    # SUSPECT 也要非零：可疑需要人看一眼，退出码 0 会被流水线当成没事
    return 0 if _res in ("PASS", "UNVER") else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    raise SystemExit(main())
