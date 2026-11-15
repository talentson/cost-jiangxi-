# -*- coding: utf-8 -*-
"""自测：VERIFIED_WITH_QUARANTINE 状态解禁且表尾声明隔离行数。

不碰真实库：临时造一份「城市列位校验.json」放进 fixture 目录，用 fixture 库跑 build + 表，
断言 ①状态被识别为 VERIFIED_WITH_QUARANTINE ②表尾出现「已隔离 … 行（…%）」
③不出现「待校验」字样。
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "tools", "engine"))
sys.path.insert(0, os.path.join(HERE, "tools", "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD    # noqa: E402

FIX = os.path.join(HERE, "out", "_fixture", "info_price_contract")
REG = os.path.join(FIX, "城市列位校验.json")
PERIOD, CITY = "2022-03", "景德镇"

res = []


def chk(n, ok, d=""):
    res.append((n, bool(ok), d))
    print("%-56s %s  %s" % (n, "PASS" if ok else "FAIL", d))


def main():
    if not os.path.isfile(os.path.join(FIX, "proj", "project.db")):
        print("fixture 未建，先跑 tools\\selftest_info_price_contract.py --reset")
        return 2
    import json
    with open(REG, "w", encoding="utf-8") as fh:
        json.dump({"periods": {PERIOD: {
            "status": "VERIFIED_WITH_QUARANTINE",
            "note": "离群分流完成，库内隔离 0.51%",
            "quarantined_rows": 1379, "quarantined_pct": 0.51,
            "hard_error_rows": 251, "unit_wrong_rows": 313,
            "seq_shift_rows": 246, "no_reason_rows": 98}}}, fh, ensure_ascii=False)
    old = IP.CITY_RELIABILITY_JSON
    try:
        IP.CITY_RELIABILITY_JSON = REG
        st, note = IP.city_reliability(PERIOD)
        chk("Q1 状态识别为 VERIFIED_WITH_QUARANTINE", st == "VERIFIED_WITH_QUARANTINE", st)
        rows, pct = IP.city_quarantine(PERIOD).get("rows"), IP.city_quarantine(PERIOD).get("pct")
        chk("Q2 隔离行数与比例可读", rows == 1379 and pct == 0.51,
            "%s 行 / %s%%" % (rows, pct))
        ip = IP.InfoPrice(os.path.join(FIX, "info_price.sqlite"))
        plan = GMD.build(db=os.path.join(FIX, "proj", "project.db"), ver="v2",
                         period=PERIOD, ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))
        plan.update(GMD.match_stats(plan))
        chk("Q3 该状态不阻断取价（仍有可算行）", len(plan["可算"]) > 0,
            "可算 %d 行" % len(plan["可算"]))
        from openpyxl import Workbook
        proj = {"name": "隔离声明自测"}
        wb = Workbook()
        GMD._sheet(wb, "表-05", proj, plan, PERIOD, "自测", "fixture", "v2", CITY, "ex_tax", None)
        a6 = str(wb.active["A6"].value)
        chk("Q4 表尾声明隔离行数/比例/分项",
            "已隔离" in a6 and "1379" in a6 and "0.51%" in a6 and "硬错误 251" in a6, a6[:110])
        chk("Q5 不挂「待校验」标", "待校验" not in a6, a6[:60])
    finally:
        IP.CITY_RELIABILITY_JSON = old
        if os.path.isfile(REG):
            os.remove(REG)
    bad = [n for n, ok, _d in res if not ok]
    print()
    print("QUARANTINE_STATE=%s (%d/%d)"
          % ("FAIL:" + ",".join(bad) if bad else "PASS", len(res) - len(bad), len(res)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
