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


def selftest(real_data_path):
    """三件事必须同时成立：
       ① 传错参数 → exit 2（Chief 2026-11-19 立规：参数没生效却给 PASS 比咬错对象更难发现）
       ② 子目量被 /5（模拟「单位系数除两次」）→ exit 1
       ③ 真实数据 → exit 0
    """
    import subprocess
    import tempfile
    from decimal import Decimal as _D

    me = os.path.abspath(__file__)
    py = sys.executable
    base = os.path.dirname(os.path.dirname(os.path.dirname(me)))

    def run(args):
        return subprocess.run([py, me] + args, capture_output=True, text=True,
                              cwd=base, env=dict(os.environ)).returncode

    fails = 0
    cases = []

    # ① 错参数三型
    cases.append(("错参数 --bogus", run(["--bogus"]), 2))
    cases.append(("错参数 位置参数（我今天踩的那个）",
                  run([r"_tmp\随便.json"]), 2))
    cases.append(("错参数 --data 缺值", run(["--data"]), 2))

    # ② 量被 /5
    tmpdir = tempfile.mkdtemp(prefix="t09_st_")
    try:
        obj = json.load(io.open(real_data_path, encoding="utf-8"))
        a0 = (obj["payload"]["core"]["analyses"] or [])[0]
        s0 = (a0.get("subs") or [])[0]
        s0["qty"] = str((_D(str(s0["qty"])) / _D("5")).quantize(_D("0.0001")))
        mut = os.path.join(tmpdir, "div5.json")
        io.open(mut, "w", encoding="utf-8").write(json.dumps(obj, ensure_ascii=False))
        cases.append(("子目量被 /5", run(["--data", mut]), 1))
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    # ③ 真数据
    cases.append(("真实数据", run([]), 0))

    print("=== 自测：错参数必须非 0；量错必须红；真数据必须绿 ===")
    for name, got, want in cases:
        ok = got == want
        fails += 0 if ok else 1
        print("  %-34s rc=%-2d 期望 %-2d %s" % (name, got, want, "✔" if ok else "✘"))
    print("\nT09_RECONCILE_SELFTEST=%s fail=%d" % ("PASS" if fails == 0 else "FAIL", fails))
    return 0 if fails == 0 else 1


def main(argv):
    path = DATA
    out_json = None
    # 严格解析（Chief 2026-11-19 立规）：不认识/缺值的参数必须 exit 2，
    # 不许静默忽略后照旧跑默认数据给出完整 PASS（今天真实踩到过）。
    from argv_strict import parse
    opt = parse(argv, {"--data": 1, "--json": 1, "--selftest": 0},
                usage="chk_t09_reconcile.py [--data PATH] [--json OUT] [--selftest]",
                prog="chk_t09_reconcile.py")
    if opt.get("--data"):
        path = opt["--data"]
    if opt.get("--json"):
        out_json = opt["--json"]
    if opt.get("--selftest"):
        return selftest(path)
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
    # 效力词（06 文档 §19）：本判据两侧同出 caliber_data.json，无外部锚。
    print("效力：自洽性检查（比较两侧同出 caliber_data.json）——"
          "能抓 payload 内部字段关系被改坏，不证明与源件一致。")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
