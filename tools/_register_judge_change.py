# -*- coding: utf-8 -*-
"""把 2026-11-13 08:53 的判据对齐登记进验收脚手架自测件（认领：计价引擎）。"""
import io
import os

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(WS, "out", "信息价", "_gate", "验收脚手架自测_20261112.md")

ADD = """

---

## 七、变更记录：2026-11-13 08:53 的判据对齐（**认领：计价引擎**）

**登记状态更正**：`tools\\verify_after_decision.py` 的 `JUDGE_VERSION` 表里原记
「2026-11-13.1（未登记，事后补记）」，现由计价引擎认领，应改为「引擎 · 表-05 终态对齐」。

| 项 | 内容 |
|---|---|
| 谁改的 | 计价引擎（本人），属其 `tools\\` 写域 |
| 什么时候 | 2026-11-13 08:53:13（同秒还改了 `tools\\info_price\\p6_batch_estimate.py`、`_gate\\表05修正预案_圆钉.md`、`_gate\\表05_归属修正待批.md`）；08:57 再改 `variant_no_roundnail.py` 等；09:18–09:19 跑 13 本表-05 全量重出作验证 |
| 改了什么 | ① `--ruby` 段 `EXPECT_RUBY`（撤圆钉：13 行 / 变体 12 行 / `PROVINCE 124,790.81`）→ `EXPECT_FINAL`（表-05 终态：9 行、9·0、`893,181.55` / `0.00`、五档 65、A10 exit 2）；② 新增「Σ明细价差 = CITY 合计」自洽断言；③ 删除变体类断言；④ 同批给 6 个会重跑旧口径的生成器插 `_archive_guard.guard()`，默认拒执行；⑤ `p6_batch_estimate.py` 的 13/74 = 17.6% 改 9/74；⑥ 两份待批 md 顶部加「已归档·口径已作废」横幅（不改正文数字） |
| 为什么改 | 2026-11-12 用户拍板**严格档**：4 条全省命中（电焊条 148795 p76 南昌、石屑 148821 p77 南昌、标准砖 149404 p87 九江、圆钉 150601 p122 萍乡）全部撤出，落地口径 9/74 = 12.162%、`PROVINCE 0.00`、五档 65。旧断言（13 行 / 124,790.81）在严格档下**必然失效**，属口径变更导致的判据对齐，不是放宽标准 |
| 旧断言去向 | 保留在 `--legacy`（标作废、不计入退出码）与脚本变更表第 2 行；未删除 |
| 改后复跑 | `--ruby` → `VERIFY_AFTER_DECISION=PASS pass=10 fail=0`（exit 0）；`--legacy` → `LEGACY_RESULT=DIVERGED（作废组 5 项，与旧口径不符 3 项；不影响退出码）`、exit 0；`T05_SOURCE_CHECK=PASS 6/0/0`；`CROSSSOURCE 6/6` |

**流程缺口（自我登记）**：改判据时未同步在当日自测件里登记，导致测试侧报「未认领」。
按团队例外处理——历史断言不删、只标作废；今后凡改验收脚本判据，须在同一轮把
「改了什么 / 为什么 / 谁 / 何时 / 复跑结果」写进本文件变更段。
"""

with io.open(P, encoding="utf-8") as fh:
    s = fh.read()
if "## 七、变更记录" not in s:
    with io.open(P, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(s.rstrip() + ADD)
    print("已写入变更段：", P)
else:
    print("已存在变更段，跳过")
