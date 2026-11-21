# -*- coding: utf-8 -*-
r"""去掉 (清单,定额) 去重前的前置核查：会不会把变体表页读两遍（只读）。

背景（外援 2026-11-19）：「刷两遍漆」= 同一条定额挂两次，去重会少算钱。
但抽取器的去重写在 `pairs_from_book` 里，去掉之前必须先确认它没有把
「含风险/不含风险」两个变体表页都读进来——那样一去掉就会整体翻倍。

用法：python tools\real\probe_pair_duplicates.py
"""
import os
import sys
from collections import Counter

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
import openpyxl                                              # noqa: E402

from tools.engine import extract_nas_pairs as ENP            # noqa: E402

CANDIDATES = [
    os.path.join(WS, "_tmp", "lo_out", "建筑工程.xlsx"),
    os.path.join(WS, "_tmp", "nas_xlsx", "建筑工程.xlsx"),
]


def main() -> int:
    for path in CANDIDATES:
        if not os.path.isfile(path):
            print("缺文件：%s" % path)
            continue
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            hits = ENP._iter_fb11_sheets(wb)
            print("== %s" % os.path.basename(path))
            print("   命中表页 %d 张" % len(hits))
            for ws in hits:
                print("      %s" % ws.title)

            # 原始扫描（**不去重**），统计重复次数
            raw = []
            for ws in hits:
                cur, feat = "", ""
                for row in ws.iter_rows(values_only=True):
                    if not row or len(row) < 6:
                        continue
                    code = ENP._cell_text(row[1])
                    if not code:
                        continue
                    if ENP.BILL_CODE_RE.fullmatch(code):
                        cur = code
                        continue
                    if not cur:
                        continue
                    quota = ENP._norm_label(code).upper()
                    if not ENP.QUOTA_NO_RE.fullmatch(quota):
                        continue
                    name = ENP._cell_text(row[2]) if len(row) > 2 else ""
                    if ENP._is_skip_name(name):
                        continue
                    raw.append((cur, quota))
            c = Counter(raw)
            dup = {k: v for k, v in c.items() if v > 1}
            print("   原始配对 %d 条 ｜ 去重后 %d 条 ｜ 重复编号组 %d"
                  % (len(raw), len(c), len(dup)))
            for k, v in list(dup.items())[:8]:
                print("      %s ×%d" % (k, v))
        finally:
            wb.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
