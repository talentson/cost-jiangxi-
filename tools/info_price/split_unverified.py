# -*- coding: utf-8 -*-
"""UNVERIFIED 行分流：按「同页同段是否有单位」判断单位是 OCR 漏读还是源表真无。
分级：
  A 可高置信回填 —— 同页同段其他行有单位（说明单位列存在），只用本行同格 400dpi 复核后回填；
  B 源表疑似无单位 —— 同页同段没有任何行带单位；
  C 待核实 —— 该页只有本行或段内行数不足 3，无法判断。
输出：out\\信息价\\_gate\\<期>\\UNVERIFIED分流.csv + 控制台统计。
用法：python split_unverified.py 2021-06
"""
import csv, os, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")


def main():
    issue = sys.argv[1] if len(sys.argv) > 1 else "2021-06"
    src = os.path.join(CSV, issue + ".v10.csv")
    if not os.path.exists(src):
        print("NO_CSV", src); return 3
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    pages = defaultdict(list)
    for r in rows:
        pages[(int(r["页码"]), r.get("分节", ""))].append(r)
    out = []
    st = Counter()
    for r in rows:
        if r.get("单位状态") != "UNVERIFIED":
            continue
        key = (int(r["页码"]), r.get("分节", ""))
        seg = pages[key]
        with_unit = sum(1 for x in seg if x.get("单位"))
        if len(seg) >= 3 and with_unit >= max(1, len(seg) // 4):
            grade, reason = "A_可高置信回填", "同页同段 %d/%d 行有单位，本行同格 400dpi 复核后回填" % (with_unit, len(seg))
        elif len(seg) >= 3:
            grade, reason = "B_源表疑似无单位", "同页同段 %d 行中 0 行带单位" % len(seg)
        else:
            grade, reason = "C_待核实", "同页同段仅 %d 行，不足以判断" % len(seg)
        st[grade] += 1
        out.append(dict(期号=r["期号"], 页码=r["页码"], 序号=r["序号"], 材料名称=r["材料名称"],
                        规格型号=r["规格型号"], 城市=r["城市"], 价格=r["价格"], 分节=r.get("分节", ""),
                        备注=r.get("备注", ""), 分流=grade, 依据=reason))
    gdir = os.path.join(GATE, issue)
    os.makedirs(gdir, exist_ok=True)
    p = os.path.join(gdir, "UNVERIFIED分流.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()) if out else ["期号"])
        w.writeheader()
        w.writerows(out)
    tot = sum(st.values())
    print("%s UNVERIFIED %d 行" % (issue, tot))
    for k in ("A_可高置信回填", "B_源表疑似无单位", "C_待核实"):
        print("  %-16s %4d（%.1f%%）" % (k, st[k], 100.0 * st[k] / tot if tot else 0))
    print("->", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
