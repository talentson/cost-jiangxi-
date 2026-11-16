# -*- coding: utf-8 -*-
"""表-09 行级对账：小计 ÷ 清单工程量 是否等于表-08 的「综合单价」。

★ 归因更正（2026-11-16，Chief 核出）：
  前一版本脚本把 `subs[].up.金额` 当成**子目合价**求和，于是小计印成 443.84，
  而正确的小计是 443.84 × 3.00（子目数量）= 1,331.52。`up.金额` 是**子目综合单价**
  （每定额单位），它正好等于 人工费+材料费+机械费+管理费+附加税+利润。
  所以当时"小计÷清单量 与 综合单价 不闭合"不是数据缺陷，是**出件把单价当合价求和**。
  本脚本自此只按「单价 × 子目数量」求和，判据不再对错的东西出示"数据不闭合"。

判据（两条，尺子与表-09 件内一致）：
  ① 单价口径：|Σ(子目单价 × 子目数量) ÷ 清单工程量 − 表-08 综合单价| ≤ 0.01
  ② 合价口径：Σ(子目单价 × 子目数量) 与 综合单价 × 清单工程量 的差，只作**取整累积**参考，
     不判红（子目单价两位小数乘数量后必然有几毛的漂移）。

退出码：0 全部一致 / 1 存在差额（单价口径超容差） / 2 数据缺失或用法错误。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\chk_t09_reconcile.py
  （可选 --json out\\qa\\表09_对账.json 落盘）
"""

import io
import json
import os
import sys
from decimal import Decimal as D, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(WS, "out", "reports", "caliber", "caliber_data.json")
TOL = D("0.01")


def q2(v):
    return D(str(v)).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def main(argv):
    path = DATA
    out_json = None
    if "--data" in argv:
        path = argv[argv.index("--data") + 1]
    if "--json" in argv:
        out_json = argv[argv.index("--json") + 1]
    if not os.path.exists(path):
        print("MISSING %s（先跑 gen_caliber_reports.py）" % path)
        return 2
    obj = json.load(io.open(path, encoding="utf-8"))
    core = (obj.get("payload") or {}).get("core") or {}
    items = {x.get("code"): x for x in (core.get("items") or [])}
    analyses = core.get("analyses") or []
    if not analyses:
        print("NO_DATA payload.core.analyses 为空")
        return 2

    rows, bad, max_drift = [], 0, D("0")
    for a in analyses:
        code = a.get("code")
        it = items.get(code) or {}
        # 小计＝Σ(子目单价 × 子目数量)：单价是 per 定额单位，必须乘子目量才有量纲
        tot = sum((D(str((s.get("up") or {}).get("金额") or "0"))
                   * D(str(s.get("qty") or "0"))
                   for s in (a.get("subs") or [])), D("0"))
        tot = q2(tot)
        qty = D(str(it.get("qty") or "0"))
        up = D(str(it.get("unit_price") or "0"))
        if not qty:
            rows.append({"code": code, "name": a.get("name"), "小计": str(tot),
                         "清单量": "0", "小计除量": None, "源综合单价": str(q2(up)),
                         "差": None, "清单合价": None, "合价差": None,
                         "判定": "无工程量·不可核"})
            continue
        derived = q2(tot / qty)
        diff = q2(derived - up)
        list_total = q2(up * qty)
        drift = q2(tot - list_total)
        if abs(drift) > max_drift:
            max_drift = abs(drift)
        ok = abs(diff) <= TOL
        if not ok:
            bad += 1
        rows.append({"code": code, "name": a.get("name"), "小计": str(tot),
                     "清单量": str(qty), "小计除量": str(derived),
                     "源综合单价": str(q2(up)), "差": str(diff),
                     "清单合价": str(list_total), "合价差": str(drift),
                     "判定": "一致" if ok else "差额"})

    print("表-09 行级对账（Σ(子目单价×子目量) ÷ 清单量  vs  表-08 综合单价，容差 %s）" % TOL)
    print("  数据：%s（hash=%s）" % (os.path.relpath(path, WS), obj.get("source_hash")))
    print("  %-13s %10s %9s %9s %9s %7s %10s %8s  %s"
          % ("清单编码", "小计", "清单量", "小计÷量", "源单价", "差", "清单合价", "合价差", "判定"))
    for r in rows:
        print("  %-13s %10s %9s %9s %9s %7s %10s %8s  %s"
              % (r["code"], r["小计"], r["清单量"], r["小计除量"], r["源综合单价"],
                 r["差"], r["清单合价"], r["合价差"], r["判定"]))
    print("  合价口径最大漂移（取整累积，仅供参考）：%s 元" % q2(max_drift))
    if out_json:
        d = os.path.dirname(out_json)
        if d:
            os.makedirs(d, exist_ok=True)
        io.open(out_json, "w", encoding="utf-8").write(
            json.dumps({"data": path, "hash": obj.get("source_hash"),
                        "tol": str(TOL), "rows": rows, "bad": bad,
                        "max_drift": str(q2(max_drift))},
                       ensure_ascii=False, indent=1))
    print("T09_RECONCILE=%s 行=%d 差额行=%d"
          % ("PASS" if not bad else "FAIL", len(rows), bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
