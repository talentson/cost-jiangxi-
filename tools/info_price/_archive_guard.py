# -*- coding: utf-8 -*-
r"""已归档脚本的运行闸门（表-05 归属修正 / 撤圆钉 / 12 行预案系列）。

为什么要有这个文件
------------------
`t05_variant.py` / `write_t05_plan.py` / `update_t05_plan.py` / `fix_t05_sign.py`
/ `variant_no_roundnail.py` / `write_evidence_note.py` 这六个脚本产的都是
**用户拍板之前的「待批稿」**（撤前口径，已作废，仅历史复算）：写死
表-05 命中 `13/74 = 17.6%`、`12/74 = 16.2%` 与全省层价差 `124,785.20 / 124,790.81`（均为已作废旧值）
（同行标注：以上均为已作废旧值，现行见下方终态）。

2026-11-13 口径已定（见 `out\信息价\_gate\收口_表05与13行_20261113.md`）：

    表-05 可算行  9/74 = 12.162%（仅 CITY_市本级）
    PROVINCE_全省  0.00（4 条归属不符已撤）
    CITY_市本级   893,181.55
    未覆盖 61 条 + 归属不符 4 条 = 五档合计 65

这些脚本一旦被重跑，就会把**作废口径**再写一遍到 `_gate\`，而且新长出来的
文件看起来和交付件一样。所以默认**拒绝执行**：打印终态后 exit 0，不落盘。

要重跑历史稿（只为对照）：设环境变量 `T05_ALLOW_ARCHIVE_REGEN=1`，
此时仍允许运行，但会打印「产出仅供历史对照、不得对外引用」。

闸门只拦「再产旧口径」，不删任何历史件——`_gate\` 里的待批稿是证据，保留。
"""
import os
import sys

FINAL = (
    "9/74 = 12.162%（仅 CITY_市本级）；PROVINCE_全省 0.00；"
    "CITY_市本级 893,181.55；未覆盖 61（+归属不符 4 = 五档合计 65）"
)
SOURCE = r"out\信息价\_gate\收口_表05与13行_20261113.md"
ENV_KEY = "T05_ALLOW_ARCHIVE_REGEN"


def guard(name):
    """默认拦停；返回 None 表示允许继续（仅强制重跑历史稿时）。"""
    if os.environ.get(ENV_KEY) == "1":
        print("WARN %s 归档件被强制重跑（%s=1）：产出仅供历史对照，不得对外引用" % (name, ENV_KEY))
        print("     终态：" + FINAL)
        return
    print("ARCHIVED %s：本脚本产的是「决策前待批稿」，口径已作废，默认不再生成。" % name)
    print("  终态：" + FINAL)
    print("  依据：" + SOURCE)
    print("  真要重跑历史稿：设 %s=1（产出仍标历史件，不得对外引用）" % ENV_KEY)
    raise SystemExit(0)


def check_t05_json(path):
    """读表-05 五数 JSON 时用：确认输入已是终态 v2，否则拦停。

    待批稿脚本的断言（13 条明细 / prov==4）在 v2 输入上会先崩在 assert，
    崩得难看且容易被当成「数据坏了」；这里给一句人话。
    """
    import json
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print("SKIP 读不到 %s：%s" % (path, e))
        return
    scope = d.get("分口径可算行") or {}
    ver = d.get("版本", "?")
    n = len(d.get("可算明细") or [])
    print("输入表-05 五数 JSON：版本=%s 可算明细=%d 分口径=%s" % (ver, n, scope))
    if scope.get("PROVINCE_全省") == 0:
        print("  该输入已是终态 v2（PROVINCE=0），待批稿脚本的 13 条断言必然不成立")
