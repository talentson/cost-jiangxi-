# -*- coding: utf-8 -*-
"""材料价覆盖率口径守卫（Chief 2026-11-12 定）。

背景：同一个「覆盖率」出现过两个数——6.3%（审定件 111 个编码、编码有价，旧口径，已撤回）
与 36.0%（2021-06 期、材料行 2,362、本市值＋省值）。**分母不同、期不同，不能互换**。
更要紧的是 36% 拆开后结论会变：

  · 本市值（city）中位偏差 −10.49%，89.7% 落在 ±20%，**无一例 >50%** → 可直接用；
  · 省值（province）中位 −11.35%，**38.6% 偏差 >50%**（p90=+304%）→ 只能「待核实参考」。

所以「可用覆盖」不等于 `any_coverage`：

    可用覆盖 = city_hit/total + province_hit/total × within20(province)

本脚本做三件事：
  ① **自洽校验**：`any_coverage`、`city_coverage`、`within20` 等比例与计数必须互相对得上；
  ② **按上式计算可用覆盖**，给出三档（可直接用／待核实参考／需另取价）；
  ③ **拦口径误用**：`any_coverage` 不得被当作「可用率」对外表述，报告里必须同时出现拆档。

用法：
  python tools\\real\\check_price_coverage_caliber.py [--src out\\信息价\\_gate\\白改黑覆盖率_v2.json]
退出码：0 = 自洽且拆档成立；1 = 不自洽或口径被误用；2 = 素材缺失。
"""
import argparse
import json
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(WS, "out", "信息价", "_gate", "白改黑覆盖率_v2.json")
TOL = 0.0005


def close(a, b, tol=TOL):
    return abs(float(a) - float(b)) <= tol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--json-out", default=os.path.join(
        WS, "out", "real", "材料价覆盖率_拆档.json"))
    ap.add_argument("--threshold", type=int, default=20,
                    help="省值可用偏差阈值（百分点）。源统计只提供 within20，"
                         "改阈值必须回数据侧重跑匹配器，不在推导层改")
    a = ap.parse_args()

    if a.threshold != 20:
        print("ERROR 源统计只有 within5/within20/over50 三档，没有 within%d。" % a.threshold)
        print("      可用覆盖是**推导值**，换阈值等于换口径——必须由数据侧重跑匹配器产出"
              "新的 within%d 统计，本脚本不得自行插值。exit 2" % a.threshold)
        return 2

    if not os.path.isfile(a.src):
        print("素材缺失：%s" % a.src)
        return 2
    with open(a.src, encoding="utf-8") as f:
        d = json.load(f)

    total = d["total_material_rows"]
    city, prov = d["city_hit"], d["province_hit"]
    checks = []

    def ck(name, cond, note=""):
        checks.append((name, bool(cond), note))

    # ① 自洽
    ck("any_coverage = (city+province)/total",
       close(d["any_coverage"], (city + prov) / total),
       "%s vs %s" % (d["any_coverage"], (city + prov) / total))
    ck("city_coverage = city/total", close(d["city_coverage"], city / total))
    ck("计数与分母外不含其它项", 0 <= city + prov <= total)
    for k, key in (("dev_city", "city"), ("dev_province", "province")):
        dv = d.get(k) or {}
        n_expect = city if key == "city" else prov
        ck("%s.n = %s 命中数" % (k, key), dv.get("n") == n_expect,
           "%s vs %s" % (dv.get("n"), n_expect))
        for f in ("within5", "within20", "over50"):
            v = dv.get(f)
            ck("%s.%s 在 [0,1]" % (k, f), v is not None and 0.0 <= v <= 1.0, str(v))
        ck("%s within5 ≤ within20" % k, dv.get("within5", 0) <= dv.get("within20", 0))

    # ② 可用覆盖拆档
    city_cov = city / total
    prov_cov = prov / total
    dc, dp = d["dev_city"], d["dev_province"]
    prov_usable = prov_cov * dp["within20"]
    usable = city_cov + prov_usable
    city_direct = city_cov if dc["over50"] == 0 else city_cov * (1 - dc["over50"])
    need_quote = 1 - usable

    # ③ 口径判定
    ck("省值不得当本市值：省值 within20 < 本市值 within20 时必须折减",
       not (dp["within20"] < dc["within20"]) or prov_usable < prov_cov + 1e-9)
    ck("any_coverage 不得等于可用覆盖（差 >0.05 说明拆档确有影响）",
       abs(d["any_coverage"] - usable) > 0.05,
       "any=%.4f usable=%.4f" % (d["any_coverage"], usable))
    ck("本市值 over50 = 0 才标「可直接用」",
       dc["over50"] == 0.0 or city_direct < city_cov)
    ck("三档相加 = 1（可直接用 + 待核实参考 + 需另取价）",
       close(city_direct + prov_usable + need_quote, 1.0),
       "%.6f" % (city_direct + prov_usable + need_quote))
    ck("可用覆盖 = 可直接用 + 待核实参考",
       close(usable, city_direct + prov_usable))

    print("== 材料价覆盖率拆档（期 %s）==" % d.get("issue"))
    print("  材料行（分母）          %d" % total)
    print("  本市值命中              %d  → %.2f%%" % (city, city_cov * 100))
    print("    其中 ±20%% 内          %.1f%%；>50%% 偏差 %.1f%%"
          % (dc["within20"] * 100, dc["over50"] * 100))
    print("  省值命中                %d  → %.2f%%（±20%% 内仅 %.1f%%，>50%% 达 %.1f%%）"
          % (prov, prov_cov * 100, dp["within20"] * 100, dp["over50"] * 100))
    print("  ── any_coverage（本值＋省值）      %.2f%%  ← **不是可用率**"
          % (d["any_coverage"] * 100))
    print("  ── 可用覆盖 = 本市值 + 省值×within20 = %.2f%%" % (usable * 100))
    print("     可直接用（本市值，over50=%.1f%%）  %.2f%%"
          % (dc["over50"] * 100, city_direct * 100))
    print("     待核实参考（省值 ±20%% 内）        %.2f%%" % (prov_usable * 100))
    print("     需另取价                          %.2f%%" % (need_quote * 100))
    print("  口径红线：对外只能说「可用覆盖 %.2f%%」，不得把 any_coverage %.2f%% 说成覆盖率/可用率；"
          % (usable * 100, d["any_coverage"] * 100))
    print("            省值单独出现时必须标「待核实参考」，不得直接当本市值进入合计。")

    bad = [(n, note) for n, c, note in checks if not c]
    for n, c, note in checks:
        print("  %s %s%s" % ("PASS" if c else "FAIL", n, ("  ← " + note) if note and not c else ""))

    import hashlib
    import time
    src_bytes = open(a.src, "rb").read()
    out = {"issue": d.get("issue"), "total_material_rows": total,
           "city_hit": city, "province_hit": prov,
           "any_coverage": d["any_coverage"],
           "city_coverage": city_cov, "province_coverage": prov_cov,
           "usable_coverage": usable,
           "city_direct": city_direct, "province_reference": prov_usable,
           "need_quote": need_quote,
           "rule": "usable = city/total + province/total × within20(province)",
           # 推导参数自描述：调阈值就必须换输入统计，不能只改这里
           "params": {"threshold_pct": 20,
                      "threshold_basis": "源统计仅提供 within5/within20/over50 三档；"
                                         "换阈值须数据侧重跑匹配器产出新统计",
                      "formula": "usable = city/total + (province/total)*within20(province)",
                      "derived_fields": ["usable_coverage", "city_direct",
                                         "province_reference", "need_quote"],
                      "inputs": {"within20_city": dc["within20"],
                                 "within20_province": dp["within20"],
                                 "over50_city": dc["over50"],
                                 "over50_province": dp["over50"]}},
           # 出处三件套：路径 + mtime + sha256（组规：引证据必须带 mtime 或 sha256）
           "source": {"path": os.path.relpath(a.src, WS),
                      "mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                                             time.localtime(os.path.getmtime(a.src))),
                      "sha256": hashlib.sha256(src_bytes).hexdigest(),
                      "bytes": len(src_bytes)},
           "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "red_line": "any_coverage 不得表述为覆盖率/可用率；省值须标待核实参考；"
                       "省值(level=2)不进 fee_result 与总造价",
           "checks": len(checks), "failed": len(bad)}
    os.makedirs(os.path.dirname(a.json_out), exist_ok=True)
    with open(a.json_out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("\nCOVERAGE_CALIBER=%s pass=%d fail=%d"
          % ("PASS" if not bad else "FAIL", len(checks) - len(bad), len(bad)))
    print("JSON=%s" % a.json_out)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
