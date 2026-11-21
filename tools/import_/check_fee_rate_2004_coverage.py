# -*- coding: utf-8 -*-
"""判据：轨交 7 专业 + 园林，必须在 fee_rate_2004 里**行行对得上**长表源。

为什么需要：长表里有值 ≠ 库里落了。Chief 2026-11-19 派工 ④：三族（轨交/园林养护/城市照明）
此前是「未验」。本判据把「已接入」变成可机检的事实，**缺行即红**，不是「有值就过」。

两侧口径：
  源   out\\fee_2004_gsp\\费率映射_长表.csv（2,705 行）+ 待核实格_占位行.csv（3 行）
  库   out\\gld_derived.sqlite → fee_rate_2004（2,708 行 = 2,705 + 3）
键按 (tax_method, bill_standard, specialty_id, ratio_key, cond) 比 —— **按专业 ID，不按名称**：
  同一专业 ID 1063 在两个计税文件里名称不同（带/不带顿号），按名称 join 会静默丢一个专业。

退出码：0 = 全对得上；1 = 有缺行/多行/值不一致/目标专业为 0 行。
用法：python tools\\import_\\check_fee_rate_2004_coverage.py
"""
import csv
import io
import os
import sqlite3
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
CSV_RATE = WS / "out" / "fee_2004_gsp" / "费率映射_长表.csv"
CSV_HOLD = WS / "out" / "fee_2004_gsp" / "待核实格_占位行.csv"
DB = WS / "out" / "gld_derived.sqlite"

# ④ 的目标：轨交 7 专业 + 园林
TARGET_IDS = {
    "4112": "暗挖工程",
    "4111": "明挖工程",
    "4113": "盾构工程",
    "4073": "轨道工程",
    "4072": "地铁安装工程",
    "4075": "桥涵工程",
    "4116": "轨交机械大型土石方工程",
    "5002": "园林工程",
}


def load_csv(path, with_status):
    rows = []
    if not path.is_file():
        return rows
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "tax": (r.get("计税") or "").strip(),
                "bill": (r.get("清单体系") or "").strip(),
                "sid": (r.get("专业ID") or "").strip(),
                "sname": (r.get("专业名") or "").strip(),
                "rk": (r.get("费率列") or "").strip(),
                "rn": (r.get("费率名") or "").strip(),
                "cond": (r.get("条件") or "").strip(),
                "rate": (r.get("费率") or "").strip(),
                "status": (r.get("状态") or "").strip() if with_status else "",
            })
    return rows


def key_of(tax, bill, sid, rk, cond):
    return (tax, bill, str(sid), rk, cond)


def num(s):
    try:
        return round(float(s), 6)
    except (TypeError, ValueError):
        return None


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="轨交 7 专业 + 园林 在 fee_rate_2004 的行级覆盖判据")
    ap.add_argument("--db", default=str(DB), help="被测派生库（默认 out\\gld_derived.sqlite）")
    args = ap.parse_args(argv)
    db_path = Path(args.db)

    if not db_path.is_file():
        print("FAIL 缺派生库：%s" % db_path)
        return 1
    src = load_csv(CSV_RATE, False) + load_csv(CSV_HOLD, True)
    if not src:
        print("FAIL 长表为空或不存在：%s" % CSV_RATE)
        return 1

    con = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    try:
        db = {}
        for tax, bill, sid, rk, cond, rate, status in con.execute(
                "select tax_method, bill_standard, specialty_id, ratio_key, cond, rate, status "
                "from fee_rate_2004"):
            db[key_of(tax, bill, sid, rk, cond)] = (rate, (status or "").strip())
    finally:
        con.close()

    # 只看目标专业
    src_t = [r for r in src if r["sid"] in TARGET_IDS]
    print("目标专业 %d 个 ｜ 源行 %d ｜ 库行 %d" % (len(TARGET_IDS), len(src_t), len(db)))

    miss, extra, bad, empty = [], [], [], []
    per_prof = {}
    seen = set()
    for r in src_t:
        k = key_of(r["tax"], r["bill"], r["sid"], r["rk"], r["cond"])
        seen.add(k)
        tag = "%s/%s/%s/%s" % (TARGET_IDS[r["sid"]], r["tax"], r["rk"], r["cond"])
        per_prof.setdefault(r["sid"], 0)
        per_prof[r["sid"]] += 1
        if k not in db:
            miss.append(tag)
            continue
        db_rate, db_status = db[k]
        if r["status"] == "待核实":
            if db_status != "待核实":
                bad.append("%s 库内状态应为「待核实」，实得 %r" % (tag, db_status))
            continue
        if num(r["rate"]) != num(db_rate):
            bad.append("%s 源=%s 库=%s" % (tag, r["rate"], db_rate))

    # 库里属于目标专业、但源里没有的键
    for k, (rate, status) in db.items():
        if str(k[2]) in TARGET_IDS and k not in seen:
            extra.append("%s/%s/%s/%s" % (TARGET_IDS[str(k[2])], k[0], k[3], k[4]))

    for sid, name in sorted(TARGET_IDS.items(), key=lambda x: x[0]):
        n = per_prof.get(sid, 0)
        flag = "OK  " if n > 0 else "缺行"
        print("  %-4s %-6s %-22s 源行=%d" % (flag, sid, name, n))
        if n == 0:
            empty.append(name)

    print()
    print("MISSING=%d EXTRA=%d MISMATCH=%d EMPTY_PROF=%d" % (len(miss), len(extra), len(bad), len(empty)))
    for lst, label in ((empty, "目标专业 0 行"), (miss, "库内缺行"), (extra, "库内多行"), (bad, "值/状态不一致")):
        for x in lst[:10]:
            print("  [%s] %s" % (label, x))
        if len(lst) > 10:
            print("  [%s] …其余 %d 条" % (label, len(lst) - 10))

    ok = not (miss or extra or bad or empty)
    print("FEE_RATE_2004_COVERAGE=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
