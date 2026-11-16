# -*- coding: utf-8 -*-
"""p5_from_project.py 退出码分类（与 cli.py 同一语义）：

    1 = 业务拒出（缺源 / 混口径要素缺 / 未计价子目 / 总造价不可出）
    2 = 用法或输入错误（无清单项、既无组价也无清单价）
保留 604（无清单项）与 627（既无组价也无清单价）为 2，其余 6 处改 1。
"""
import io
import sys

P = r"D:\dsh\计价软件\tools\interface\p5_from_project.py"
TO_ONE = [631, 635, 640, 651, 660, 668]
KEEP_TWO = [604, 627]

with io.open(P, encoding="utf-8") as fh:
    lines = fh.read().split("\n")
print("原始行数：%d" % len(lines))

bad = []
for n in sorted(TO_ONE, reverse=True):
    cur = lines[n - 1]
    if "SystemExit(2)" not in cur:
        bad.append((n, cur.strip()))
        continue
    print("  %-5d %s → %s" % (n, cur.strip(), cur.replace("SystemExit(2)", "SystemExit(1)").strip()))
    lines[n - 1] = cur.replace("SystemExit(2)", "SystemExit(1)")

if bad:
    print("ABORT 与预期不符：%s" % bad)
    sys.exit(1)

with io.open(P, "w", encoding="utf-8", newline="") as fh:
    fh.write("\n".join(lines))

print("保留 2 的（输入缺失）：%s" % KEEP_TWO)
print("EXIT_CODE_P5=DONE")
