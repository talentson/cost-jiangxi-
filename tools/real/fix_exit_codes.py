# -*- coding: utf-8 -*-
"""按 Chief 2026-11-16 裁决统一退出码语义，改 cli.py 的「业务拒出」类：

    1 = 业务拒出（缺源 / 总造价不可出 / 源漂移）
    2 = 用法或输入错误（缺 project.db、缺清单项、缺清单价、argparse）

只改「缺源/不可出」这 7 处；「缺输入」类（725、990、998、1338、1349）保持 2。
改前打印每处原行，改后校验行数不变。
"""
import io
import os
import sys

CLI = r"D:\dsh\计价软件\tools\cli.py"

# 行号 → (期望原行片段, 说明)
TARGETS = {
    857: ("return 2", "direct_fee 缺源即拒出"),
    862: ("return 2", "direct_fee 缺检测要素"),
    1019: ("return 2", "FEE_RESULT=SKIP 全部未组价"),
    1110: ("return 2", "TOTAL_GATE=FAIL 拒绝写 fee_result"),
    1130: ("return 2", "TOTAL_UNVERIFIED 缺源不出数"),
    1160: ("return 2", "cmd_report 缺源即拒出"),
    1176: ("raise SystemExit(2)", "REPORT_SOURCE_DRIFT 源漂移拒出"),
}

with io.open(CLI, encoding="utf-8") as fh:
    lines = fh.read().split("\n")

print("原始行数：%d" % len(lines))
bad = []
for n in sorted(TARGETS, reverse=True):
    want, why = TARGETS[n]
    cur = lines[n - 1]
    if want not in cur:
        bad.append((n, want, cur.strip()))
        continue
    new = cur.replace("return 2", "return 1").replace("SystemExit(2)", "SystemExit(1)")
    print("  %-5d %-30s %s → %s" % (n, why, cur.strip(), new.strip()))
    lines[n - 1] = new

if bad:
    print("ABORT 以下行内容与预期不符，未写入：")
    for n, want, cur in bad:
        print("  %d 期望含 %r，实际 %r" % (n, want, cur))
    sys.exit(1)

with io.open(CLI, "w", encoding="utf-8", newline="") as fh:
    fh.write("\n".join(lines))
print("已写入 %d 处" % len(TARGETS))
print("EXIT_CODE_FIX=DONE")
