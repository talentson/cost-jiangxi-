# -*- coding: utf-8 -*-
"""退出码全链迁移到 1（Chief 2026-11-16 18:xx 裁决）。

语义分界（一处定义，全链一致）：
  1 = 业务拒出 = 结论不可出（缺源 / 冻结 / 挂起 / UNVERIFIED / FAIL 门禁不过）
  2 = 用法或输入错误（缺参数 / 缺素材文件 / 无清单 / 缺项目库）

本次改：a10_price_deviation.py、g9_from_level_map.py、report_t05_batch.py 的「结论不可出」分支；
        以及它们/其它工具的断言（gate_selftest、matrix_missing_source）。
保持 2：「素材缺失」「无清单项」「缺 project.db」这类输入缺失。
"""
import io
import os
import sys

WS = r"D:\dsh\计价软件"

# 文件 → [(行号, 期望原片段, 新片段, 说明)]
JOBS = {
    "tools/real/a10_price_deviation.py": [
        (335, "return 2 if frozen else 0", "return 1 if frozen else 0", "A10 冻结→业务拒出"),
    ],
    "tools/real/g9_from_level_map.py": [
        (105, "return 2", "return 1", "G9 挂起 SUSPENDED"),
        (109, "return 2", "return 1", "G9 缺映射→UNVERIFIED"),
        (118, "return 2", "return 1", "G9 取不到编码→UNVERIFIED"),
    ],
    "tools/real/report_t05_batch.py": [
        (256, "return 2", "return 1", "T05_BATCH=FAIL 门禁不过"),
    ],
    "tools/gate_selftest.py": [
        (153, "rc == 2", "rc == 1", "自测断言：TOTAL_UNVERIFIED"),
        (201, "rc == 2", "rc == 1", "自测断言：缺源即拒出"),
        (208, "rc == 2", "rc == 1", "自测断言：REPORT_SOURCE_DRIFT"),
    ],
    "tools/matrix_missing_source.py": [
        (55, "rc == 2", "rc == 1", "断言：TOTAL_UNVERIFIED"),
    ],
}

bad = []
plan = []
for rel, items in JOBS.items():
    p = os.path.join(WS, *rel.split("/"))
    if not os.path.exists(p):
        bad.append((rel, "文件不存在"))
        continue
    with io.open(p, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    for n, want, new, why in sorted(items, key=lambda x: -x[0]):
        cur = lines[n - 1]
        if want not in cur:
            bad.append((rel, "行 %d 期望含 %r，实际 %r" % (n, want, cur.strip())))
            continue
        plan.append((rel, n, cur.strip(), cur.replace(want, new).strip(), why))
        lines[n - 1] = cur.replace(want, new)
    with io.open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines))

for rel, n, old, new, why in plan:
    print("  %-38s %-5d %-22s %s → %s" % (rel, n, why, old, new))
print("共改 %d 处" % len(plan))
if bad:
    print("ABORT：")
    for x in bad:
        print("  %s" % (x,))
    sys.exit(1)
print("EXIT_CODE_MIGRATION=DONE")
