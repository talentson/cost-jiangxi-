# -*- coding: utf-8 -*-
"""最终口径：五个数 + 未覆盖五档归因 + 分口径 + 性能，落 gate JSON 与报告。"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "engine"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import info_price as IP  # noqa: E402
import gen_material_diff as G  # noqa: E402

PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
PERIOD, CITY = "2021-06", "景德镇"

ip = IP.InfoPrice()
t0 = time.time()
plan = G.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD, ip=ip,
               city=CITY, scopes=("CITY", "PROVINCE"))
t_build = time.time() - t0
plan.update(G.match_stats(plan))
buckets = G.bucket_stats(plan)
# 五档 dict + 状态词分布：让读本锚件的代码能迁到新键（测试 2026-11-14 要求）。
# 兼容键 `未覆盖五档` 仍保留；两个新键与它同源（同一 bucket_of / 同一过滤），不是另算一套。
_UNCOVERED = (G.NO_PI, G.NO_CITY_PRICE, G.NO_CITY_TIER, G.CALIBER_PENDING,
              G.VARIETY_PENDING, G.UNIT_MISMATCH, G.NO_UNIT, G.MULTI_PRICE,
              G.SCOPE_BLOCK_STATUS, G.SPEC_TIER_MISMATCH, G.TIER_INCOMPARABLE)
_need = [r for r in plan["rows"]
         if r.get("status") in _UNCOVERED
         and G.classify_reason(r.get("reason")) != "无用量·不计"
         and r.get("status") != G.NON_MATERIAL]
_buckets = {}
_stat = {}
for _r in _need:
    _b = G.bucket_of(_r)
    _buckets.setdefault(_b, {"条数": 0, "下一步动作": G.BUCKET_ACTION.get(_b, "")})["条数"] += 1
    _stat[_r.get("status") or ""] = _stat.get(_r.get("status") or "", 0) + 1

con = ip._con()
n_pool = con.execute("select count(*) from info_price where issue=? and city=? "
                     "and price_scope like 'CITY%'", (PERIOD, CITY)).fetchone()[0]
n_ver = con.execute("select count(*) from info_price where issue=? and city=? "
                    "and price_scope like 'CITY%' and usable=1",
                    (PERIOD, CITY)).fetchone()[0]
meta = {k: v for k, v in con.execute("select key, value from info_meta")}
con.close()

ok = plan["可算"]
city_hits = [r for r in ok if str(r.get("info_scope") or "").startswith("CITY_")]
prov_hits = [r for r in ok if r not in city_hits]
conv = [r for r in ok if (r.get("convert") or {}).get("factor") not in (None, 1.0)]

rep = {
    "期间": PERIOD, "城市": CITY, "版本": "v2",
    "五个数": {
        "市本级命中行(池)": n_pool,
        "市本级可用行(usable=1)": n_ver,
        "市本级进池行(单位合格)": plan.get("市本级池行数"),
        "覆盖材料种数": len({r["name"] for r in ok}),
        "换算命中条数": len(conv),
        "未覆盖清单条数": plan.get("未匹配行"),
        "表05可算行数": len(ok),
    },
    "分口径可算行": {"CITY_市本级": len(city_hits), "PROVINCE_全省": len(prov_hits)},
    "匹配统计": {k: plan[k] for k in ("需计价行", "已匹配行", "未匹配行",
                                    "无用量行", "非材料项行", "本表匹配率")},
    "分口径价差合计": plan.get("分口径价差合计"),
    "未覆盖五档": buckets,
    # 五档表版本随件走（Chief 2026-11-14）：桶名与条数动过必须能查到何时动的。
    # 唯一来源是 gen_material_diff.BUCKET_TABLE_VERSION（本文件别名 G），不在本脚本另写字符串。
    "未覆盖五档版本": G.BUCKET_TABLE_VERSION,
    # 新键（测试可据此迁移；与兼容键同源，两者条数必须相等）
    "五档": _buckets,
    "状态词分布": dict(sorted(_stat.items(), key=lambda x: -x[1])),
    # 锚件同批（Chief 2026-11-14）：本件是 verify_after_decision 的锚，
    # 必须自报"依据哪一份逐本产物、哪一批"，否则锚件与断言会一起停在旧批而全绿。
    "依据产物": None,
    "性能": {"build耗时s": round(t_build, 2), "LCS调用次数": IP.InfoPrice.LCS_CALLS},
    "info_meta": meta,
    "可算明细": [{"材料": r["name"], "单位": r["unit"], "定额价": r["budget_price"],
                  "信息价": r["info_price"], "价差单价": r["diff_price"],
                  "价差合计": r["diff_amount"], "口径": r.get("info_scope"),
                  "命中": (r.get("matched_by") or "")} for r in ok],
}
out = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
os.makedirs(os.path.dirname(out), exist_ok=True)

# 依据产物：本件是 verify_after_decision 的锚，必须写清"依据哪一份逐本产物、哪一批"。
# 取不到 run_id 就写 None 并注明——**不写 time.time()**：那是"我什么时候写的"，不是"它属于哪批"。
_src = os.path.join(PROJ, "out", "表-05_主要材料及价差_合盛路.json")
_run_id = None
_mk = os.path.join(WS, "out", "reports", "表05_批次标记.json")
try:
    import hashlib as _h
    _m = json.load(open(_mk, encoding="utf-8"))
    _run_id = _m.get("run_id") or (_m.get("批次状态") or {}).get("run_id")
    rep["依据产物"] = {
        "文件": os.path.basename(_src),
        "sha8": _h.sha256(open(_src, "rb").read()).hexdigest()[:8],
        "run_id": _run_id,
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S",
                               time.localtime(os.path.getmtime(_src))),
    }
except Exception as e:
    rep["依据产物"] = {"run_id": None, "原因": "取不到批次标记或依据产物：%s" % e}

with open(out, "w", encoding="utf-8") as fh:
    json.dump(rep, fh, ensure_ascii=False, indent=2)

print(json.dumps(rep["五个数"], ensure_ascii=False))
print(json.dumps(rep["分口径可算行"], ensure_ascii=False))
print(json.dumps(rep["匹配统计"], ensure_ascii=False))
print(json.dumps(rep["分口径价差合计"], ensure_ascii=False))
print("五档：")
for b in buckets:
    print("  %-8s 条数 %-3s 用量加权金额 %-14s 占比 %s"
          % (b["档"], b["条数"], b["用量加权金额"], b["占比"]))
print("性能", rep["性能"])
print("→", out)
