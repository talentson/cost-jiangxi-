# -*- coding: utf-8 -*-
"""重抽 NAS 配对并保留「项目特征原文」，供参考库与 AI 辅助使用。

输出 out/bill_quota_map_nas_feat.csv（清单编码, 定额编号, 定额名称, 含量, 项目特征, 来源文件）
只处理已转换好的 _tmp/nas_xlsx 缓存，不再调用 LibreOffice。
"""
from __future__ import annotations

import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
if WS not in sys.path:
    sys.path.insert(0, WS)

from tools.engine.extract_nas_pairs import pairs_with_feature_from_book  # noqa: E402

CACHE = os.path.join(WS, "_tmp", "nas_xlsx")
OUT = os.path.join(WS, "out", "bill_quota_map_nas_feat.csv")


def main() -> int:
    files = sorted(glob.glob(os.path.join(CACHE, "*.xlsx")))
    rows, seen = [], set()
    ok = 0
    for p in files:
        try:
            pairs = pairs_with_feature_from_book(p)
        except Exception:
            continue
        if not pairs:
            continue
        ok += 1
        for bill, quota, name, qty, feature in pairs:
            key = (bill, quota)
            if key in seen:
                continue
            seen.add(key)
            rows.append([bill, quota, name, str(qty), feature.replace("\n", " "), os.path.basename(p)])
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["清单编码", "定额编号", "定额名称", "含量", "项目特征", "来源文件"])
        w.writerows(rows)
    with_feat = sum(1 for r in rows if r[4].strip())
    print(f"书数(有配对)：{ok} 配对：{len(rows)} 带特征：{with_feat} -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
