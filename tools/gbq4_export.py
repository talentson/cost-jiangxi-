# -*- coding: utf-8 -*-
"""静默导出 GBQ4.0 / 已导出件中的表-09 工程量清单综合单价分析表。

不启动 GBQ4、Excel、LibreOffice，不导出全套报表，不编造定额或金额。

用法：
  python tools/gbq4_export.py <输入.GBQ4|.xls|.xlsx> --out <表-09.xlsx>
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.import_.gbq4_table09 import Table09Error, export_table09


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="静默导出表-09 工程量清单综合单价分析表（无界面）",
    )
    parser.add_argument("src", help="GBQ4 工程文件或已导出的 xls/xlsx")
    parser.add_argument("--out", required=True, help="输出 xlsx 路径")
    args = parser.parse_args(argv)
    try:
        result = export_table09(args.src, args.out)
    except Table09Error as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(
        "EXPORT_TABLE09 src=%s sheet=%s out=%s bills=%s quotas=%s"
        % (
            args.src,
            result.sheet_title,
            result.output_path,
            result.n_bill_codes,
            result.n_quota_nos,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
