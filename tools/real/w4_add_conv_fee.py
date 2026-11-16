# -*- coding: utf-8 -*-
r"""在 out\_验收\W4_两行取费 上挂一条**真实规则**换算并再跑一次 fee，产出 id=4。

为什么不能沿用 A6-29：A6-29 / A6-157 在 std_conv_struct 里命中 0 条规则
（tools\real\find_conv_rules.py 实测），拿它们「挂真实换算」不存在对象。
也不能用数据侧举例的 9-14：它的编号只出现在 sjms_quota.quota 的「编号2」列，
quota_lib 按「编号」查 → 取不到基价 → apply-conv 判 NO_X_ITEM（实测）。
改用交集里的 2-120 石望柱安装：std_conv_struct 有真实规则「遇斜面且坡度大于30％ 人工*1.1」，
且 sz2006 有基价（人工 96.82 / 材料 1228.94 / 机械 178.3，单位系数 1）。
（交集清单：tools\real\find_conv_price_intersection.py → 1,667 个）

步骤（每步贴原文输出）：
 0 重跑 proof_two_fee_rows.py 重建夹具（得 id=2 / id=3 这一对）
 1 set-composition  钢梯组价 A6-29:1|2-120:1（引入有真实规则的子目）
 2 apply-conv       2-120 挂真实规则 人工*1.1
 3 fee              行 id=4
判据（本脚本自算，不读自报）：
 - subs[2-120].traces 里有「系数换算」项，且 后 = 前 × 系数
 - cost_split 人工 delta == 人工before × (coef−1)
 - id=4 的 last_log_id 非空
用法：python tools\real\w4_add_conv_fee.py
"""
import json
import os
import subprocess
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")
D = os.path.join(WS, "out", "_验收", "W4_两行取费")
SERIES = "江西2017序列定额"
BOOK = "江西省园林绿化工程消耗量定额及统一基价表(2023)"
QUOTA = "2-120"


def Dc(x):
    if x in (None, ""):
        return None
    return Decimal(str(x).strip().replace(",", ""))


def q2(x):
    """引擎分项保留 2 位（四舍五入）：96.82×1.1=106.502 → 106.50。
    判据必须按同一口径比，否则「后 = 前×系数」永远判红（这是取整，不是算错）。
    """
    return None if x is None else x.quantize(Decimal("0.01"), rounding="ROUND_HALF_UP")


def run(*args):
    print("  $ python tools\\cli.py %s" % " ".join(args))
    r = subprocess.run([PY, CLI] + list(args), cwd=WS, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    for ln in ((r.stdout or "") + (r.stderr or "")).strip().splitlines():
        print("    | " + ln)
    print("    rc=%s" % r.returncode)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


print("=" * 78)
print("RUN_AT=%s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

print("⓪ 重建夹具（得 id=2 / id=3 这一对，避免在上次失败的库上叠改）")
r0 = subprocess.run([PY, os.path.join(WS, "tools", "real", "proof_two_fee_rows.py")],
                    cwd=WS, capture_output=True, text=True, encoding="utf-8", errors="replace")
for ln in (r0.stdout or "").strip().splitlines():
    if "PROOF_TWO_FEE_ROWS" in ln or "id=" in ln:
        print("    | " + ln)
print("    rc=%s" % r0.returncode)

print("① 组价加入 %s（有真实换算规则的子目）" % QUOTA)
run("set-composition", "--dir", D, "--code", "010606008001",
    "--comps", "A6-29:1|%s:1" % QUOTA)

print("② 给 %s 挂真实标准换算（人工×1.1）" % QUOTA)
rc, out = run("apply-conv", "--dir", D, "--code", "010606008001", "--quota", QUOTA,
              "--series", SERIES, "--book", BOOK)
if rc != 0:
    print("APPLY_CONV_FAILED rc=%s" % rc)

print("③ 再跑一次 fee（应产生 id=4）")
rc, out = run("fee", "--dir", D, "--regime", "2013")

import sqlite3                                            # noqa: E402
con = sqlite3.connect(os.path.join(D, "project.db"))
con.row_factory = sqlite3.Row
rows = con.execute("select id,total,last_log_id,payload from fee_result order by id").fetchall()
print("=" * 78)
print("fee_result 共 %d 行" % len(rows))
target = None
for r in rows:
    print("  id=%s total=%s last_log_id=%s" % (r["id"], r["total"], r["last_log_id"]))
    if r["last_log_id"] is not None:
        target = r
if target is None:
    print("W4_CONV_FEE=FAIL 没有带 last_log_id 的行")
    raise SystemExit(1)

p = json.loads(target["payload"])
print("-" * 78)
print("最新行 id=%s 的 subs：" % target["id"])
conv_ok = False
split_ok = False
for it in (p.get("items") or []):
    for sb in (it.get("subs") or []):
        tr = sb.get("traces") or []
        conv = [t for t in tr if str(t.get("类型", "")).find("换算") >= 0 and t.get("前")]
        cs = sb.get("cost_split") or {}
        labor = cs.get("人工") or {}
        print("  子目 %s up=%s 轨迹=%d 条 换算轨迹=%d 条"
              % (sb.get("quota"), sb.get("unit_price"), len(tr), len(conv)))
        for t in conv:
            print("     %s" % json.dumps(t, ensure_ascii=False))
        if conv:
            conv_ok = True
            k = Dc(conv[0].get("系数"))
            bef, aft = Dc(conv[0].get("前")), Dc(conv[0].get("后"))
            exp_after = q2(bef * k) if (bef is not None and k is not None) else None
            print("     后=%s 前×系数=%s（按分项 2 位）相等=%s"
                  % (aft, exp_after, aft == exp_after))
            conv_ok = conv_ok and (aft == exp_after)
        if labor.get("delta") is not None:
            lb, ld = Dc(labor.get("before")), Dc(labor.get("delta"))
            k = Dc((conv[0].get("系数") if conv else None))
            if lb is not None and ld is not None and k is not None:
                exp = q2(lb * (k - 1))
                split_ok = (ld == exp)
                print("     人工 %s → %s Δ=%s 期望=%s×(k−1) 按2位=%s 相等=%s"
                      % (labor.get("before"), labor.get("after"), ld, lb, exp, split_ok))
print("-" * 78)
logs = con.execute("select id,action,target,payload from operation_log where id>3 order by id").fetchall()
print("区间 (3,%s] 日志 %d 条：" % (target["last_log_id"], len(logs)))
for lg in logs:
    pl = json.loads(lg["payload"] or "{}")
    imp = pl.get("impact") or {}
    print("  #%s %s %s source=%s delta=%s reason=%s"
          % (lg["id"], lg["action"], lg["target"], imp.get("source"),
             imp.get("delta_amount"), imp.get("reason_code")))
con.close()
print("W4_CONV_FEE=%s 换算轨迹=%s 人工Δ==人工×(k−1)=%s"
      % ("PASS" if (conv_ok and split_ok) else "FAIL", conv_ok, split_ok))
print("=" * 78)
sys.exit(0 if (conv_ok and split_ok) else 1)
