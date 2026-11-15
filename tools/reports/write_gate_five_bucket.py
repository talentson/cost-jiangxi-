# -*- coding: utf-8 -*-
"""写 `_gate\\表05_合盛路_未覆盖五档.json`（汇总件，路径不变，形状升到 v2）。

为什么单独一个脚本：这份汇总件原先由三个脚本各写一份、各用各的分类，
条数与桶名互相打架（65 / 64 / 63）。现在统一为：
  · 归位函数只认 `gen_material_diff.bucket_of`（与逐本出件同源），
  · 版本只认 `gen_material_diff.BUCKET_TABLE_VERSION`，
  · 数据只认**本批**表-05 产物（不重算、不重跑 build，避免又造一个批次）。

形状（v2）：顶层保留 `状态词分布`（状态词→条数，便于对照逐本件）+ `五档`（桶→条数/动作/材料）
+ 版本/依据/可算/合计。旧件是扁平「桶名→条数」，读旧形状的下游若按 `d.items()` 迭代，
需要改成读 `d["五档"]`——这一条已写进报告，由各读方确认。

用法：
  python tools\\reports\\write_gate_five_bucket.py            # 只打印，不写
  python tools\\reports\\write_gate_five_bucket.py --write    # 写 _gate（路径不变）
"""

import hashlib
import io
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import gen_material_diff as G  # noqa: E402

SRC = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out",
                   "表-05_主要材料及价差_合盛路.json")
GATE = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_未覆盖五档.json")
MARKER = os.path.join(WS, "out", "reports", "表05_批次标记.json")


def main(argv):
    d = json.load(io.open(SRC, encoding="utf-8"))
    rows = d.get("行") or []
    # 与 bucket_stats 同一过滤：只收「未覆盖状态词」的行（可算/无用量/非材料不进五档）
    UNCOVERED = (G.NO_PI, G.NO_CITY_PRICE, G.NO_CITY_TIER, G.CALIBER_PENDING,
                 G.VARIETY_PENDING, G.UNIT_MISMATCH, G.NO_UNIT, G.MULTI_PRICE,
                 G.SCOPE_BLOCK_STATUS, G.SPEC_TIER_MISMATCH, G.TIER_INCOMPARABLE)
    need = [r for r in rows
            if r.get("status") in UNCOVERED
            and G.classify_reason(r.get("reason")) != "无用量·不计"
            and r.get("status") != G.NON_MATERIAL]
    groups, stat = {}, Counter()
    for r in need:
        b = G.bucket_of(r)
        g = groups.setdefault(b, {"条数": 0, "下一步动作": G.BUCKET_ACTION.get(b, ""),
                                  "材料": []})
        g["条数"] += 1
        if len(g["材料"]) < 40:
            g["材料"].append("%s(%s)" % (r.get("name"), r.get("unit")))
        stat[r.get("status") or ""] += 1
    total = sum(g["条数"] for g in groups.values())
    ok = len([r for r in rows if r.get("info_price") not in (None, "", 0)])
    run_id = None
    if os.path.exists(MARKER):
        try:
            m = json.load(io.open(MARKER, encoding="utf-8"))
            run_id = m.get("run_id") or (m.get("批次状态") or {}).get("run_id")
        except Exception:
            run_id = None
    out = {
        "未覆盖五档版本": G.BUCKET_TABLE_VERSION,
        "覆盖范围": "仅 合盛路 一本；其余 12 本五档未纳入本件（界面接口只读本文件）。"
                    "%d + %d = %d 是本表需计价行数，不是 13 本合计" % (total, ok, total + ok),
        "依据产物": {"文件": os.path.basename(SRC),
                   "sha8": hashlib.sha256(open(SRC, "rb").read()).hexdigest()[:8],
                   "run_id": run_id,
                   "mtime": __import__("time").strftime(
                       "%Y-%m-%d %H:%M:%S",
                       __import__("time").localtime(os.path.getmtime(SRC)))},
        # ---- 兼容键：加键不删键（Chief 2026-11-14）----
        # verify_after_decision.py:162 把 `未覆盖五档` 当 list、逐项取 x["档"]；
        # 删掉这个键会让它拿到空列表 → chk 静默失效，比改形状更隐蔽。
        "未覆盖五档": [{"档": b["档"], "原档": b.get("原档"), "条数": b["条数"],
                     "占比": b.get("占比"), "下一步动作": b.get("下一步动作")}
                    for b in G.bucket_stats({"rows": rows})],
        "五档": groups,
        "状态词分布": dict(stat.most_common()),
        "可算": ok,
        "合计": total,
        "_deprecated": {
            "未覆盖五档": "v2 起以 五档 / 状态词分布 为准；本键为兼容保留。"
                        "待迁移读方：tools\\verify_after_decision.py —— 它读的是**本锚件**"
                        "（out\\信息价\\_gate\\表05_合盛路_五个数.json）里的同名兼容键，"
                        "不是逐本表-05 JSON；锚件现已提供 五档 / 状态词分布，迁移可做。"
                        "注：tools\\unmatched_summary.py **不是读方而是写方**，"
                        "2026-11-14 已改为不再写 _gate 路径，故不在本名单。",
            "说明": "加键不删键：删键会让按旧键读的代码静默拿到空列表，"
                  "既不报错也不红——比改形状更隐蔽。",
        },
    }
    print("五档合计=%d 可算=%d 校验=%s" % (total, ok, total + ok == d.get("需计价行")))
    for k, v in sorted(groups.items(), key=lambda x: -x[1]["条数"]):
        print("  %-22s %3d" % (k, v["条数"]))
    print("版本:", G.BUCKET_TABLE_VERSION[:34], "…")
    print("依据:", out["依据产物"])
    if "--write" in argv:
        os.makedirs(os.path.dirname(GATE), exist_ok=True)
        bak = GATE + ".bak_" + __import__("time").strftime("%Y%m%d%H%M%S")
        if os.path.exists(GATE):
            os.replace(GATE, bak)
            print("旧件备份:", os.path.basename(bak))
        io.open(GATE, "w", encoding="utf-8").write(
            json.dumps(out, ensure_ascii=False, indent=2))
        print("已写:", GATE)
    else:
        print("（dry-run，未写盘；加 --write 才写）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
