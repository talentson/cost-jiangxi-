# -*- coding: utf-8 -*-
"""勘探 数据库30.0 全目录，寻找「独立于定额册的中央材料库」（只读）。

子目 token 与索引 token 分属两个编码域，且 86% 子目 token 在本册任何文件里
都找不到定义 —— 强烈提示存在一份被各册共享的材料/人材机库。本脚本打印
目录树（限深）与关键文件尺寸，并统计各目录下 .Index/.dat 数量。
输出 _recon/db_tree.txt
"""
from __future__ import annotations

import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\Program Files\Glodon\数据库30.0"
OUT = r"D:\dsh\计价软件\_recon"
MAXDEPTH = 4


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    total_files = 0
    total_bytes = 0
    idx_cnt = 0
    dat_cnt = 0

    for dp, dns, fns in os.walk(ROOT):
        depth = dp[len(ROOT):].count(os.sep)
        if depth >= MAXDEPTH:
            dns[:] = []
        ind = "  " * depth
        nsub = len([d for d in dns])
        size_sum = 0
        for fn in fns:
            try:
                size_sum += os.path.getsize(os.path.join(dp, fn))
            except Exception:
                pass
        total_files += len(fns)
        total_bytes += size_sum
        idx_cnt += sum(1 for f in fns if f.lower().endswith(".index"))
        dat_cnt += sum(1 for f in fns if f.lower().endswith(".dat"))
        if depth <= MAXDEPTH:
            p("%s%s/  (%d 文件, %d 子目录, %.1f MB)"
              % (ind, os.path.basename(dp) or dp, len(fns), nsub, size_sum / 1048576))

    p("\n合计 %d 文件 %.1f MB；.Index %d 个，.dat %d 个"
      % (total_files, total_bytes / 1048576, idx_cnt, dat_cnt))

    # 列出所有顶层目录，便于判断是否有共享库
    p("\n顶层目录：")
    for d in sorted(os.listdir(ROOT)):
        fp = os.path.join(ROOT, d)
        p("  %s%s" % (d, "/" if os.path.isdir(fp) else ""))

    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "db_tree.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
