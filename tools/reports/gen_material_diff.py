# -*- coding: utf-8 -*-
"""表-05 主要材料及价差——**价差基准＝工程同期省信息价**（2026-11-11 Chief 改口径）。

旧口径（作废）：价差基准用 sjms 2011 价 / 样例输入价。新口径：
  · 定额价（预算价）= `resource_version.budget_price`＝**定额基期价**（数据字典已定）；
  · 信息价 = **工程同期省信息价**（`info_price` 库，level=1），期号必须完全相等；
  · 无同期匹配 → 价差列写「无同期信息价·待核实」，**不进合计**，不跨期、不取中位、不编造；
  · 期号写进表头（如「2021年第6期」），并写进 JSON 留痕。

工程期次来源（三条，按序）：
  1) `--period 2021-06`；
  2) `out\\info_price\\工程期次.json`（工程名/路名 → 期间，人工登记，含来源说明）；
  3) 都没有 → 期号未定：全表「无同期信息价·待核实」，表头写明原因。

用法：
  python tools\\reports\\gen_material_diff.py --dir out\\projects\\real\\白改黑-合盛路
  python tools\\reports\\gen_material_diff.py --all          # 13 路批量
  python tools\\reports\\gen_material_diff.py --dir <proj> --period 2021-06 --no-pdf
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

import info_price as IP  # noqa: E402
import match_diag as MD  # noqa: E402
import price_period as PP  # noqa: E402

PROJ_ROOT = os.path.join(WS, "out", "projects", "real")
PERIOD_REG = os.path.join(WS, "out", "info_price", "工程期次.json")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
SOFFICE_COM = r"C:\Program Files\LibreOffice\program\soffice.com"
PROFILE = os.environ.get("JXJIA_LO_PROFILE") or os.path.join(WS, "_lo_profile_report")
TEMP = os.environ.get("JXJIA_TEMP") or os.path.join(WS, "_tmp")

NO_PI = "无同期信息价·待核实"
# 库里能查到同品目行、但规格档对不上 → 必须单独成状态（Chief 2026-11-14 组规）：
# 「无同期信息价」只许用于该期该口径池里**一行都没有**；否则同一句话会盖住三种病，永远无人核对
# （铁件(综合) 整词闸、镀锌铁丝(综合) 规格档、抗裂贴 倍数闸都曾被写成这一句）。
SPEC_TIER_MISMATCH = "规格档不符·非无价"
# 库里有同品目行、但工程侧没有规格可对（或库内多档）→ 档位不可比。
# 与「无同期信息价」的区别：**库里有货**，只是没法判；必须带 info_id + 该行 spec（Chief 2026-11-14）
TIER_INCOMPARABLE = "档位不可比"


def same_item_rows(ip, period, name, city, limit=6):
    """回库找同品目行（剥 `(综合)` 后名称归一相等），只读，用于把「品目不同」纠正成「档位不可比」。"""
    try:
        con = ip._con()
        rows = con.execute(
            "select id,name,spec,unit,price,city,price_scope from info_price"
            " where period=? and price is not null and price>0"
            "   and (usable is null or usable=1)", (period,)).fetchall()
    except Exception:
        return []
    key = IP.norm(IP.strip_comprehensive(IP.norm(name)))
    out = []
    for r in rows:
        d = dict(r) if not isinstance(r, dict) else r
        if IP.norm(IP.strip_comprehensive(IP.norm(d.get("name")))) != key:
            continue
        ps = str(d.get("price_scope") or "")
        if ps == "PROVINCE_全省" or (ps.startswith("CITY") and d.get("city") == city):
            out.append(d)
    out.sort(key=lambda x: (str(x.get("spec") or ""), str(x.get("id"))))
    return out[:limit]
NO_UNIT = "单位待核实（UNVERIFIED）"
# 单位系推断的 unit_src 取值（契约文件同源；新增取值须同步改契约与门禁）
INFER_SRC = ("推断", "量级校正")
# 单位换算（同量纲/量级，带 convert.factor）——与「推断」分列：
# 换算行必须能被 K 那一句看见，否则表头印「单位推断 0 行」会被读成「没有任何单位换算」（TQ-06）。
CONV_SRC = "换算"
# 单位未变、无需换算（契约 2026-11-13 加入；空串只代表「当时没记」，不代表没有换算）
UNIT_SRC_ORIG = "原值"
# 未取价行：没有单位匹配这件事，写「不适用」而不是留空，也不是「原值」
# （「原值」＝取过价且单位未变，用它会把「没取价」伪装成「取过价」。Chief 2026-11-13 定 (b)）
UNIT_SRC_NA = "不适用"
NON_MATERIAL = "非材料项·不计"
MULTI_PRICE = "本市多价待择"
# 候选全在外市或异品目 → 本市根本没有这一档，直接判未匹配，不再挂「待择价」等人来挑
# （Chief 2026-11-13：待择价 暗示「都成立只差挑一个」，与实际不符）
NO_CITY_TIER = "本市无该档"
# 省价行单位与项目单位不符（草袋 m2 vs 个）：不是「本市无价」，也不是「单位待核实」，
# 是「有行但换不了」。单独成状态，免得读者按「本市无该档」转身就走（Chief 2026-11-14）。
UNIT_MISMATCH = "省价单位不符（待核实）"
CALIBER_PENDING = "体积/口径待核实"
VARIETY_PENDING = "本市无该档·单位不符（待核实）"
NO_CITY_PRICE = "无市本级价"
NO_CITY_PRICE_NOTE = "景德镇市本级无同期价，未使用县区价或全省价替代"
# 降级登记：数据缺失类才登记（程序错误类直接 raise）
DEGRADATIONS = []
ASPHALT_GAP = ("AC-13C/AC-20C 因信息价未给粒径档位，本期不参与价差（档位映射待核实）")


def degrade(code, where, count=1, sample=None):
    DEGRADATIONS.append({"code": code, "where": where, "count": count,
                         "sample": sample})
# 数据侧确认品种前，这些材料一律不进合计（不同 key、不合并、不择价）
VARIETY_HOLD = {"生石灰"}
# ⚠ 说明文字**不许复述会变的库内事实**（2026-11-14 教训）：
#   原写法把「库内两条均标景德镇」抄进常量，城市回填后立刻变成假话，且重出只会原样再生成
#   （不是"重出就归零"那一类）。今天两次栽在同一处（南昌单市表、生石灰景德镇）。
#   现在一律现查库：本市几行 / 省价几行（id、页、价）/ 其他市县价区间；
#   查不到就写"以库内查询为准"，绝不断言。
VARIETY_HOLD_FALLBACK = "以库内查询为准（info_id 见行内 source_id）；确认前不合并、不择价、不进合计"


def variety_hold_note(name, city, period, unit=None):
    """生成「为什么不进合计」的现查说明（生石灰这类）。

    Chief 2026-11-14 定：写三条——本市无该档；省价**可用**仅 1 行（id/页/价/单位）；
    项目单位与省价单位不符时写明「属单位不符、不是价差问题」。**不许写「同物异条」**。
    """
    try:
        db = IP.find_db()
        con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    except Exception:
        return VARIETY_HOLD_FALLBACK
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(info_price)")]
        where = ["issue=?", "name=?"]
        if "unit_status" in cols:
            where.append("unit_status='VERIFIED'")
        if "usable" in cols:
            where.append("usable=1")
        rows = [dict(zip(["id", "page", "city", "price", "unit"], r))
                for r in con.execute("select id,page,city,price,unit from info_price "
                                     "where %s" % " and ".join(where), (period, name))]
        con.close()
    except Exception:
        try:
            con.close()
        except Exception:
            pass
        return VARIETY_HOLD_FALLBACK
    if not rows:
        return VARIETY_HOLD_FALLBACK

    def n(x):
        return IP.norm(x or "")

    local = [r for r in rows if n(city) and n(r.get("city")) == n(city)]
    prov = [r for r in rows if n(r.get("city")) == n("全省")]
    other = [r for r in rows if r not in local and r not in prov]
    parts = []
    if local:
        ps = sorted(float(r["price"]) for r in local)
        parts.append("本市 %s %d 行（%.2f–%.2f）" % (city, len(local), ps[0], ps[-1]))
    else:
        parts.append("本市无该档（%s 0 行）" % (city or "本市"))
    if prov:
        r0 = min(prov, key=lambda r: float(r["price"]))
        parts.append("省价可用仅 %d 行 %.2f/%s（id=%s p%s）"
                     % (len(prov), float(r0["price"]), r0.get("unit") or "?",
                        r0["id"], r0.get("page")))
        # 单位不符要写明「不是价差问题」，否则读者会去追 240 与预算价的倍数
        pu = str(r0.get("unit") or "")
        if unit and pu and IP.unit_norm(unit) != IP.unit_norm(pu):
            parts.append("项目单位 %s 与省价单位 %s 不符，属单位不符、不是价差问题"
                         % (unit, pu))
    else:
        parts.append("省价 0 行")
    if other:
        ps = sorted(float(r["price"]) for r in other)
        parts.append("其他市县 %d 行 %.2f–%.2f" % (len(other), ps[0], ps[-1]))
    return "；".join(parts) + "；确认前不合并、不择价、不进合计"


VARIETY_HOLD_NOTE = {}      # 保留空表兼容旧引用；实值一律走 variety_hold_note()
# 口径已核实、允许进价差（只加注、不做高估/低估定性）
CALIBER_JUDGED = {
    "砂子(中粗砂)": "信息价含 30km 以内运费（2021-06 p88 原句）；松方/压实全期无此字样，不作换算依据",
}
RATIO_LIMIT = Decimal("3")      # 基期价与信息价相差 >3 倍 → 先判口径
# 2021-06 分市表城市归属有解析 bug（数据侧在修）：暂停取分市价，只出全省价
CITY_SUSPENDED = set()      # 修正库已入库（2026-11-11 15:37），恢复生成
SUSPEND_NOTE = "分市价口径修正中，本表仅全省价参考；分市价列「待修正库」"
SEL_REG = os.path.join(WS, "out", "info_price", "择价登记.csv")
DECL = ("本表为**定额基期价与同期信息价的价差**，不是审减金额，不得与审核报告审减额相加")
SUSPECT_FAMILY_KEYS = ("石油沥青", "乳化沥青", "改性沥青", "煤焦沥青")
LEVEL1_SUSPEND_NOTE = "level1 取价依据受 v2 匹配器缺陷影响（挂起中，等 pool_level_map_v3）"


REASON_MAP = (
    ("沥青族", "沥青族排除"),
    ("UNVERIFIED", "单位待核实"),
    ("计量单位不一致", "单位不符"),
    ("规格", "规格不符"),
    ("无同名材料", "无此材料"),
    ("无匹配材料", "无此材料"),
    ("无可算价格行", "无此材料"),
    ("无用量", "无用量·不计"),
    ("工程量为空", "无用量·不计"),
    ("无定额价", "无定额价"),
)


def classify_reason(reason):
    r = str(reason or "")
    for key, tag in REASON_MAP:
        if key in r:
            return tag
    return "其他"


# 未覆盖五档（固定枚举，只「别名缺失」值得补，其余补了也没用）
BUCKETS = ("归属不符", "无市本级价", "别名缺失", "规格档不符", "单位跨量纲", "品目不同")
# 五档表版本（Chief 2026-11-14：条数动了必须能查到什么时候动的；这是对外引用过的件）
BUCKET_TABLE_VERSION = (
    "v2·2026-11-14：新增档「单位跨量纲」，收纳「有省价行但单位不符」三条"
    "（生石灰 kg↔t、草袋 m2↔个、粉煤灰 t↔m3），从「无市本级价」移出。"
    "**现行恒等式：五档合计 63 + 可算 11 = 74**（合盛路实测）。"
    "旧式「62+3=65=74−9」已失效——石屑解除 SCOPE_BLOCK_IDS 后进可算，"
    "可算 10→11、未覆盖 65→63；引用旧式前先看批次。"
    "v1 为 2026-11-13 版（三档合一）。")
# 严格档（2026-11-12 用户拍板）：以下来源行经核对为**市价/县市价**，不是全省价，全部撤出
# PROVINCE_全省，标 归属不符·非景德镇口径，不进可算、不进合计。
# **依据必须与证据一致**（Chief 2026-11-14 回原图核出两条写反）：
#   p76/p77 页首分别是「六、油漆、化工五金及其它」续页与章节「市政材料」，**都没有城市名**，
#   这两行是全省口径价，不能写「某某单市表」；只有 p87 页标题确为九江新增地材表。
# 措辞纪律：凡写「页标题为××市」，该页必须在 `_gate\页面属性_页标题人工核.csv` 里查得到。
SCOPE_BLOCK_IDS = {
    "148795": "电焊条 L-60 φ3.2 —— 全省口径价（p76 页首为「六、油漆、化工五金及其它」续页，无城市名）",
    # 石屑（148821）**2026-11-14 撤出本表**：p77 页首是章节「市政材料」，无城市名，它是全省口径价，
    # 与棉纱头/氧气同形态。按两条判据（同单位同档 ∧ 基期价倍数 ≤3）应走省价兜底：
    # 基期 67.93、省价除税 125.6637 → 1.85 倍过闸；预登记 PROVINCE +74,387.48（11 本）。
    # 只删这一条，另三条（电焊条 148795、标准砖 149404、圆钉 150601）证据是页标题带市名，维持撤出。
    "149404": "标准砖 240×115×53 —— 页标题为九江市新增部分地材表（p87 已回原图核）",
    "150601": "圆钉 —— 页标题为萍乡市新增部分地材（p122 已回原图核）",
}
SCOPE_BLOCK_STATUS = "归属不符·非景德镇口径"
# 每档对应的**下一步动作**：分类的意义是告诉你下一步做什么，不是给个百分比好看
BUCKET_ACTION = {
    "归属不符": "撤（归属不符·非本地口径，须重找本市价）",
    "无市本级价": "不配（数据事实，市本级确无此价）",
    "别名缺失": "补别名（带依据+证据行）",
    "规格档不符": "补规格档（信息价未分档则维持不配）",
    "单位跨量纲": "单位不可换算（需密度/厚度依据，未登记不配）",
    "品目不同": "不配（真品目不同）",
}
# 「品目不同」档抽检 7/10 < 80%，结论不成立 → 产物里一律写「未定性·待核」
BUCKET_UNVERIFIED = {"品目不同": "品目不同·未定性（抽检 7/10）"}
BUCKET_NO_CONCLUSION = "品目不同"


def bucket_of(item):
    """把一条未覆盖材料归到五档之一。判据只用已留痕的 原因/差异点，不另猜。"""
    st = item.get("status") or ""
    cause = str(item.get("原因") or "")
    diff = str(item.get("差异点") or "")
    if st == SCOPE_BLOCK_STATUS:
        return "归属不符"
    # 「单位不符」≠「本市无价」（Chief 2026-11-14 定）：前者要换算/换口径（kg↔t、个↔m²），
    # 后者要补数据（信息价根本没登）。混一档会让读者以为"景德镇没登生石灰"，
    # 而实际是"登了 240 元/t，但项目按 kg 要"。三条：生石灰、草袋、粉煤灰。
    # 只按**状态词**归位，不用 reason 里出现「单位不符」当条件：
    # 实测那样会把「无同期信息价」里带该字样的行也拉进来（合盛路 3 条变 5 条），
    # 档位必须由状态决定，不能由说明文字决定。
    if st in (VARIETY_PENDING, UNIT_MISMATCH):
        return "单位跨量纲"
    # 第三处错位（2026-11-14 五档审计查出）：「档位不可比」原来落到「品目不同」，
    # 而它讲的是规格档（克重/标号/直径）不可比，处置是补规格档，不是判品目不同。
    if st == TIER_INCOMPARABLE:
        return "规格档不符"
    if st == NO_CITY_PRICE or diff.startswith("无市本级"):
        return "无市本级价"
    if not item.get("nearest") and not cause and not diff:
        # 池内连一个候选都没有 → 不是「别名没登记」，是确实没有这个材料
        return "无市本级价"
    if MD.R_NONMAT in cause or "非材料" in cause:
        return "品目不同"
    if "沥青族" in cause:
        return "品目不同"
    if "品目不同" in cause or MD.R_DIFF_ITEM in cause:
        return "品目不同"
    if MD.R_SPEC in cause or "规格档" in cause:
        return "规格档不符"
    if getattr(MD, "R_UNIT", "单位需换算") in cause:
        # 单位能换却没配别名/推导式 → 属别名缺失；跨量纲的才单列
        return "别名缺失"
    if "单位不可换算" in cause or "不可换算" in diff:
        return "单位跨量纲"
    if "信息价确无此项" in cause:
        return "无市本级价"
    if item.get("nearest") and MD.tiers(item.get("nearest") or "") \
            and MD.tiers(item.get("name") or "") \
            and not (MD.tiers(item.get("nearest") or "") & MD.tiers(item.get("name") or "")):
        # 同物但档位（克重/标号/直径）不可比 → 规格档不符，不是品目不同
        return "规格档不符"
    return "别名缺失"


def bucket_stats(plan):
    """未覆盖按五档分类：条数 + 用量加权金额 + 占需计价材料费比例。"""
    plan["未覆盖五档版本"] = BUCKET_TABLE_VERSION
    rows = plan["rows"]
    need = [r for r in rows
            if classify_reason(r.get("reason")) != "无用量·不计"
            and r["status"] != NON_MATERIAL]
    base = sum(abs(D(r["qty"]) * D(r["budget_price"]))
               for r in need if r["qty"] and r["budget_price"])
    out = {b: {"条数": 0, "用量加权金额": Decimal("0")} for b in BUCKETS}
    for r in need:
        if r["status"] not in (NO_PI, NO_CITY_PRICE, NO_CITY_TIER, CALIBER_PENDING,
                               VARIETY_PENDING, UNIT_MISMATCH, NO_UNIT, MULTI_PRICE,
                               SCOPE_BLOCK_STATUS,
                               SPEC_TIER_MISMATCH, TIER_INCOMPARABLE):
            continue
        b = bucket_of(r)
        out[b]["条数"] += 1
        if r["qty"] and r["budget_price"]:
            out[b]["用量加权金额"] += abs(D(r["qty"]) * D(r["budget_price"]))
    res = []
    for b in BUCKETS:
        amt = out[b]["用量加权金额"]
        res.append({"档": BUCKET_UNVERIFIED.get(b, b), "原档": b,
                    "条数": out[b]["条数"],
                    "用量加权金额": str(m2(amt)),
                    "占比": ("%.1f%%" % (100.0 * float(amt) / float(base))) if base else "-",
                    "下一步动作": BUCKET_ACTION[b],
                    "结论": ("不作结论（抽检 7/10 < 80%）" if b in BUCKET_UNVERIFIED else "可用")})
    res.append({"档": "合计", "原档": "合计",
                "条数": sum(x["条数"] for x in res),
                "用量加权金额": str(m2(sum(out[b]["用量加权金额"] for b in BUCKETS))),
                "占比": "100.0%" if base else "-", "下一步动作": "-", "结论": "-"})
    return res


def rate_lines(plan):
    """匹配率必须拆三行：市本级可用 / 全省仅参考 / 合计展示（不可混用）。"""
    need = plan.get("需计价行") or 0
    if not need:
        return {}
    ok = plan["可算"]
    n_city = len([r for r in ok if str(r.get("info_scope") or "").startswith("CITY_")])
    n_prov = len(ok) - n_city
    return {
        "市本级命中": n_city,
        "市本级匹配率": round(100.0 * n_city / need, 1),
        "全省参考": n_prov,
        "全省参考率": round(100.0 * n_prov / need, 1),
        "合计展示": len(ok),
        "合计展示率": round(100.0 * len(ok) / need, 1),
        "需计价行": need,
    }


def rate_text(plan):
    r = rate_lines(plan)
    if not r:
        return ""
    return ("匹配率分列：市本级命中 %d/%d = %.1f%%（唯一可用于 A10 的口径）；"
            "全省价参考 %d/%d = %.1f%%（非分市价·不可替代）；"
            "合计展示 %d/%d = %.1f%%（仅供了解匹配进度，不作认定口径）"
            % (r["市本级命中"], r["需计价行"], r["市本级匹配率"],
               r["全省参考"], r["需计价行"], r["全省参考率"],
               r["合计展示"], r["需计价行"], r["合计展示率"]))


def scope_layer_suspects(ok_rows):
    """全省层命中行的页属性护栏（只登记、不改数）。

    `_gate\\L3L4_列名城市映射.csv` 给出「页 → 该页表属性（全省表 / 某市单市表 / 县市表）」。
    命中行标 `PROVINCE_全省` 但所在页被列为**非全省表** → 记入 SCOPE_SUSPECT（说明该行
    可能是"萍乡价当全省价"），不进合计、不改金额，等人工拍板。
    映射文件不存在 → 返回 SKIP 说明，不猜。
    """
    import csv as _csv
    mapf = os.path.join(WS, "out", "信息价", "_gate", "L3L4_列名城市映射.csv")
    if not os.path.isfile(mapf):
        return [], ["缺 L3L4_列名城市映射.csv，分层页属性校验 SKIP"]
    verdict = {}
    with open(mapf, encoding="utf-8-sig", newline="") as fh:
        for e in _csv.DictReader(fh):
            page = str(e.get("页") or e.get("page") or "").strip()
            per = str(e.get("期次") or "").strip()
            v = str(e.get("判定") or "").strip().upper()
            if page:
                verdict[(per, page)] = v
    # 只有明确判为「城市表 / 县市表」的页才拦；UNKNOWN（无 OCR 词流）无据可判 → 跳过不登记
    CITY_VERDICTS = ("CITY", "CITY_TABLE", "单市表", "县市表", "县区表", "城市表")
    judged = [v for v in verdict.values() if v and v != "UNKNOWN"]
    if not judged:
        return [], ["L3L4 映射表判定全为 UNKNOWN（无 OCR 词流），分层页属性校验 SKIP"]
    out = []
    for r in ok_rows:
        src = str(r.get("source_line") or "")
        if "PROVINCE_全省" not in src:
            continue
        m = __import__("re").search(r"期次=(\S+?)｜p(\d+)｜", src)
        if not m:
            continue
        per, page = m.group(1), m.group(2)
        v = verdict.get((per, page)) or verdict.get(("", page)) or ""
        if v in CITY_VERDICTS:
            out.append({"material": r["name"], "unit": r["unit"],
                        "source_line": src, "page": page, "page_kind": v,
                        "note": "全省层命中但该页判为城市表，疑似错归因；只登记不改数"})
    return out, []


def unit_inferred_summary(plan):
    """K = 单位系推断行数。契约见 tools\\reports\\template\\表-05_第三句K_取值契约.md。

    判定以 unit_src∈{推断,量级校正} 为主、unit_inferred 作冗余；
    两者字段都不存在时 has_field=False，报表写「待填」而不是 0——
    K=0 与「没产出」是两件事，写成同一个 0 会被读成「验过了没有推断行」。
    """
    rows = plan.get("可算") or []
    all_rows = rows + list(plan.get("rows") or [])
    has_field = any(("unit_src" in r) or ("unit_inferred" in r) for r in all_rows)
    detail = []
    conv_detail = []
    for r in rows:
        src = str(r.get("unit_src") or "").strip()
        if src in INFER_SRC or r.get("unit_inferred") is True:
            detail.append({"材料": r.get("name"), "源单位": r.get("unit"),
                           "取值单位": r.get("info_unit") or "",
                           "unit_src": src or "推断",
                           "族": r.get("family") or "",
                           "依据": r.get("basis_note") or r.get("matched_by") or ""})
        fac = (r.get("convert") or {}).get("factor")
        if fac not in (None, 1.0):
            conv_detail.append({"材料": r.get("name"), "源单位": r.get("unit"),
                                "信息价单位": r.get("info_unit") or "",
                                "系数": fac,
                                "unit_src": src or "", "status": r.get("status"),
                                "依据": r.get("basis_note") or ""})
    return {"K": len(detail),
            "换算行数": len(conv_detail),
            "口径": "已取价 且 经 unit_norm 归一 且 unit_src∈{推断,量级校正}",
            "换算口径": "status=可算（换算）且 convert.factor≠1（如 t→kg ×0.001），"
                        "与 K 分列、不并入 K，但抬头必须同时印出来",
            "明细": detail, "换算明细": conv_detail,
            "has_field": has_field, "可算行数": len(rows)}


def write_scope_suspects(rows, period):
    """写 `_gate\\SCOPE_SUSPECT.csv`（可为空表，但头必须有）。"""
    import csv as _csv
    fp = os.path.join(WS, "out", "信息价", "_gate", "SCOPE_SUSPECT.csv")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    head = ["期次", "材料", "单位", "source_id", "source_line", "page", "page_kind",
            "判定", "登记时间", "处理"]
    exist = os.path.isfile(fp)
    seen = set()
    if exist:
        with open(fp, encoding="utf-8-sig", newline="") as fh:
            for e in _csv.DictReader(fh):
                seen.add((str(e.get("期次") or ""), str(e.get("source_id") or "")))
    with open(fp, "a", encoding="utf-8-sig", newline="") as fh:
        w = _csv.writer(fh)
        if not exist:
            w.writerow(head)
        for e in rows:
            sid = ""
            mm = __import__("re").search(r"id=(\d+)", e["source_line"] or "")
            if mm:
                sid = mm.group(1)
            if (period, sid) in seen:      # 幂等：同一期同一来源行只登记一次
                continue
            seen.add((period, sid))
            w.writerow([period, e["material"], e["unit"], sid, e["source_line"],
                        e["page"], e["page_kind"], "SCOPE_SUSPECT 待批",
                        __import__("datetime").date.today().isoformat(), "未处理"])
    return fp


def match_stats(plan):
    """分母 = 有用量且需计价的材料行；「无用量·不计」「非材料项·不计」都不进分母。"""
    rows = plan["rows"]
    no_qty = [r for r in rows if classify_reason(r.get("reason")) == "无用量·不计"]
    nonmat = [r for r in rows if r["status"] == NON_MATERIAL]
    need = [r for r in rows if r not in no_qty and r not in nonmat]
    ok = [r for r in rows if r["status"] in ("可算", "可算（换算）")]
    miss = [r for r in need if r["status"] in (NO_PI, SCOPE_BLOCK_STATUS, NO_CITY_TIER,
                                               SPEC_TIER_MISMATCH, TIER_INCOMPARABLE)]
    return {"需计价行": len(need), "已匹配行": len(ok), "未匹配行": len(miss),
            "无用量行": len(no_qty), "非材料项行": len(nonmat),
            "本表匹配率": round(100.0 * len(ok) / len(need), 1) if need else 0.0}


def write_sel_register(plan, proj):
    """同规格多价 → 择价登记表（人工填选中行；未登记不许进合计）。"""
    rows = [r for r in plan["rows"] if r["status"] == MULTI_PRICE]
    path = SEL_REG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    header = ["材料键", "选中行id", "城市", "期号", "页码", "选中价", "理由", "登记人", "日期"]
    exist = os.path.isfile(path)
    with open(path, "a", encoding="utf-8-sig", newline="") as f:
        import csv as _csv
        w = _csv.writer(f)
        if not exist:
            w.writerow(header)
        for r in rows:
            for c in (r.get("候选") or [])[:1]:
                w.writerow(["%s|%s|%s" % (r["name"], r["spec"], r["unit"]), "",
                            (c.get("price_scope") or ""), ip_label(r), c.get("page") or "",
                            "", "待人工择价（同期同规格多条不同价）", "", ""])


def ip_label(r):
    return r.get("info_period_label") or ""


def _meta_value(plan, key):
    """从库 `info_meta` 读口径说明（表头②不允许手写期数）。"""
    v = (plan.get("info_meta") or {}).get(key)
    if v:
        return v
    try:
        con = sqlite3.connect("file:%s?mode=ro"
                              % IP.find_db().replace("\\", "/"), uri=True)
        row = con.execute("select value from info_meta where key=?", (key,)).fetchone()
        con.close()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def write_unmatched_csv(plan, outdir, name):
    """附表：未匹配材料逐行（名称/规格/单位/项目用量/原因）。"""
    import csv as _csv
    fp = os.path.join(outdir, "表-05_未匹配材料_%s.csv" % name)
    with open(fp, "w", encoding="utf-8-sig", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["名称", "规格", "单位", "项目用量", "原因",
                    "nearest", "nearest_spec", "nearest_unit", "差异点",
                    "归因档", "下一步动作"])
        for r in plan["rows"]:
            if r["status"] in ("可算", "可算（换算）"):
                continue
            # 只列「需计价」行：无用量 / 非材料项在分母之外，不进未覆盖清单
            if r["status"] in (NON_MATERIAL, "无用量·不计"):
                continue
            if classify_reason(r.get("reason")) == "无用量·不计":
                continue
            why = r.get("原因") or classify_reason(r.get("reason"))
            b = bucket_of(r)
            w.writerow([r["name"], r["spec"], r["unit"], r["qty"], why,
                        r.get("nearest") or "", r.get("nearest_spec") or "",
                        r.get("nearest_unit") or "", r.get("差异点") or "",
                        BUCKET_UNVERIFIED.get(b, b), BUCKET_ACTION[b]])
    return fp


def asphalt_raw(name):
    """原材料沥青族：含「沥青」但不是「沥青混凝土」（成品）。"""
    n = str(name or "")
    return "沥青" in n and "沥青混凝土" not in n
MAT_KINDS = ("材料", "主材")
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def D(x):
    return Decimal(str(x))


def m2(x):
    return D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def city_for(proj_row, cli_city=None):
    """工程所在设区市：命令行 > 工程期次登记的 city > None（未定，不猜）。"""
    if cli_city:
        return cli_city, "命令行 --city 指定"
    if os.path.isfile(PERIOD_REG):
        try:
            reg = json.load(open(PERIOD_REG, encoding="utf-8"))
        except ValueError:
            reg = {}
        for key in (proj_row["name"], proj_row["road"], proj_row["project_name"]):
            if key and key in reg and reg[key].get("city"):
                return reg[key]["city"], "工程期次登记"
    return None, "未登记工程所在城市"


def period_for(proj_row, cli_period=None):
    """返回 (period, 期号展示, 来源说明)。查不到返回 (None, '期号未定', 原因)。"""
    if cli_period:
        reg = PP.find(cli_period)
        return (cli_period, (reg or {}).get("period_label") or cli_period,
                "命令行 --period 指定")
    if os.path.isfile(PERIOD_REG):
        try:
            reg = json.load(open(PERIOD_REG, encoding="utf-8"))
        except ValueError:
            reg = {}
        for key in (proj_row["name"], proj_row["road"], proj_row["project_name"]):
            if key and key in reg:
                e = reg[key]
                p = e["period"]
                lab = e.get("period_label") or (PP.find(p) or {}).get("period_label") or p
                return p, lab, e.get("source") or "工程期次登记"
    return None, "期号未定", "未登记工程期次（--period 或 out\\info_price\\工程期次.json）"


def load_rows(db, ver):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    kinds = ",".join("'%s'" % k for k in MAT_KINDS)
    try:
        rows = [dict(r) for r in con.execute(
            "select code,name,spec,unit,qty,budget_price,market_price,kind from resource_version"
            " where ver=? and kind in (%s) order by rowid" % kinds, (ver,))]
    except sqlite3.OperationalError:
        rows = []          # 项目级库无 resource_version：合法结论，但必须登记
        degrade("NO_RESOURCE_VERSION", "gen_material_diff.load_rows")
    con.close()
    return rows


def ambiguous(ip, period, name, unit, city, spec=""):
    """同**口径层内**同规格同单位多条不同价 → 需人工择价。

    跨层的价差不是多价，是优先级问题：先取 `CITY_市本级`，层内多条才算待择价；
    市本级没有才看 `PROVINCE_全省`（仅参考）。把两层混在一起判会把
    「市本级 7.57 + 全省 7.83」误报成同规格多价（柴油就是这样被挡掉的）。
    """
    cands = ip.candidates(period, name, city=city, limit=5000, min_lcs=0.0)
    # 程序错误直接抛：这里返回空等于「没有多价」，方向危险
    def _spec_eq(c):
        a, b = MD.specnorm(spec), MD.specnorm(c.get("spec") or c.get("name") or "")
        ta, tb = MD.tiers(spec or name), MD.tiers(c.get("spec") or c.get("name") or "")
        if ta and tb and not (ta & tb):
            return False           # 档位不同 → 不是同规格，不算多价
        return not a or not b or a == b or a in b or b in a or b in MD.SPEC_TIER_VALUES

    city_sc = [c for c in cands if str(c.get("price_scope") or "").startswith("CITY_")]
    pool = city_sc or [c for c in cands if c.get("price_scope") == "PROVINCE_全省"]
    same = [c for c in pool
            if IP.norm(c.get("name")) == IP.norm(name)
            and IP.unit_norm(c.get("unit")) == IP.unit_norm(unit)
            and _spec_eq(c)]
    prices = sorted({str(c.get("price")) for c in same})
    if len(prices) <= 1:
        return {"prices": [], "reason": None, "cities": [], "n": 0}
    # 本市有 → 真·多价待择；本市一条都没有（候选全在外市/异品目）→ 本市无该档
    want = IP.norm(city or "")
    local = [c for c in same if IP.norm(c.get("city") or "") == want] if want else []
    cities = sorted({str(c.get("city") or "?") for c in same})
    return {"prices": prices,
            "reason": (MULTI_PRICE if local else NO_CITY_TIER),
            "cities": cities, "n": len(same)}


def city_tier_precheck(ip, period, name, unit, city, spec=""):
    """城市优先（Chief 2026-11-13）：本市有没有**同品目整词**的候选？

    判定顺序必须是 **城市 → 品目 → 规格**，不能跳级：
      ① 候选里没有本市行 → `本市无该档`（吸水砖就是这样：同品目同规格只有鹰潭 35 / 抚州 37）
      ② 有本市行但品目不同 → 才谈品目
      ③ 品目同、规格不同 → 才谈规格档

    跳级的后果实测过：`彩色吸水砖`（异品目、市政章节）的 `200×100x60` 被当成“规格对照物”，
    报出「规格档不符」——**把品目问题伪装成规格问题**，读者会去改规格归一，改完还是错。

    返回 None = 本市有同品目候选，交后续（多价/ diagnose）判；否则返回完整状态与两类证据。
    """
    # 候选定义（测试 2026-11-13 定）：同期 ∧ 同品目整词 ∧ 同 spec_key ∧ price>0 ∧ usable=1。
    # 不能只问 `ip.candidates(city=…)`——它只返回「本市 + 全省」；数据侧按页标题回填后
    # 鹰潭 35 / 抚州 37 变成了 CITY_鹰潭 / CITY_抚州，从这里就看不见了，
    # 结果反倒落回 diagnose 报「规格档不符」（拿 彩色吸水砖 当规格对照物，错得刚好相反）。
    try:
        con = ip._con()
        has_fix = "city_fix_note" in getattr(ip, "cols", ())
        sql = ("select name,spec,unit,price,city,price_scope"
               + (",city_fix_note" if has_fix else "")
               + " from info_price where period=? and price is not null and price>0"
                 "   and (name=? or name like '%'||?||'%')")
        rows = con.execute(sql, (period, name, name)).fetchall()
    except Exception:                    # 库不可用 → 交后续判，不在这里下结论
        return None
    cands = [dict(r) if not isinstance(r, dict) else r for r in rows]
    # 省价参考只认「未被页标题回填」的全省行（Chief 2026-11-13）：
    # 回填成某市的行只能进该市桶；若出现 price_scope=PROVINCE 但 city≠全省 的半改行，
    # 按 city 归市——否则同一行会被按 scope 统计当省价、按 city 统计当市价。
    for c in cands:
        if str(c.get("price_scope") or "") == "PROVINCE_全省" \
                and str(c.get("city") or "") not in ("全省", ""):
            c["_half_fixed"] = True
    has_usable = "usable" in getattr(ip, "cols", ())
    if has_usable:
        cands = [c for c in cands if c.get("usable") in (None, 1)]
    want = IP.norm(city or "")
    key = IP.norm(name)
    spec_key = MD.specnorm(spec or "")
    same = [c for c in cands if IP.norm(c.get("name")) == key
            and (not spec_key or MD.specnorm(c.get("spec") or "") == spec_key)]
    if not same:
        # 同品目同规格一条都没有 → 归「品目/规格」通道，不在本判据下结论
        return None
    local = [c for c in same if want and IP.norm(c.get("city") or "") == want]
    if local:
        return None                      # 本市有 → 交给多价 / diagnose
    cities = sorted({str(c.get("city") or "?") for c in same})
    prices = sorted({str(c.get("price")) for c in same})
    # 单位不符 ≠ 本市无该档（Chief 2026-11-14）：草袋项目 m2、省价 2.80 是「个」。
    # 写「本市无该档」读者转身就走，其实库里有一行能用单位就换算了 —— 必须点名。
    units = {str(c.get("unit") or "") for c in same if str(c.get("unit") or "")}
    if unit and units and all(IP.unit_norm(u) != IP.unit_norm(unit) for u in units):
        tri = ("%s 无该档%s" % (city, ("（%s %s）" % (name, spec)) if spec else "（%s）" % name))
        return {"status": UNIT_MISMATCH,
                "reason": ("%s；省价可用仅 %d 行（%s，价 %s），单位 %s，项目单位 %s"
                           "——属单位不符、不是本市无价"
                           % (tri, len(same), "、".join(cities),
                              "、".join(prices), "、".join(sorted(units)), unit)),
                "candidate_cities": ",".join(cities),
                "candidate_names": name, "excluded_names": ""}
    half = sum(1 for c in same if c.get("_half_fixed"))
    excluded = sorted({str(c.get("name")) for c in cands
                       if IP.norm(c.get("name")) != key
                       and str(name) and str(name) in str(c.get("name") or "")})
    reason = ("%s 无 %s %s；同品同规格候选仅 %s（均外市，价 %s）%s%s"
              % (city, name, spec or "", "、".join(cities), "、".join(prices),
                 ("；%s 属异品目已排除" % "、".join(excluded)) if excluded else "",
                 ("；⚠ %d 条为半改行（price_scope=PROVINCE 但 city 已回填），按 city 归市"
                  % half) if half else ""))
    return {"status": NO_CITY_TIER, "reason": reason,
            "candidate_cities": ",".join(cities),
            "candidate_names": name,
            "excluded_names": ",".join(excluded)}


def assert_source_rows(ok, label, outdir=None):
    """C2 硬门禁（Chief 2026-11-13 定）：每条可算行必须带 `source_id` + `source_line`（含页码）。

    「填了字段不等于填对」，但在出件这一侧只能判到「有没有、能不能回查」：
    没有 `source_id` 就回不到库内唯一一行，没有页码就得把整本 PDF 翻一遍。
    缺一即 `exit 2`、**不出件**——与「材料无价写待询价、不进合计」同一条纪律。
    """
    bad = []
    for r in ok:
        sid = str(r.get("source_id") or "").strip()
        line = str(r.get("source_line") or "").strip()
        pg = re.search(r"p(\d+)", line)
        why = []
        if not sid:
            why.append("缺 source_id")
        elif not sid.isdigit():
            why.append("source_id 非数字(%s)" % sid)
        if not line:
            why.append("缺 source_line")
        elif not pg:
            why.append("source_line 缺页码")
        if why:
            bad.append({"工程": label, "编码": r.get("code"), "材料": r.get("name"),
                        "单位": r.get("unit"), "source_id": sid,
                        "source_line": line, "原因": "；".join(why)})
    if not bad:
        print("T05_SOURCE_GATE=PASS %s 可算行 %d 条全部带出处（source_id+页码）"
              % (label, len(ok)))
        return
    print("T05_SOURCE_GATE=FAIL %s 可算行 %d 条中 %d 条无出处，不出件" %
          (label, len(ok), len(bad)), file=sys.stderr)
    for b in bad[:15]:
        print("  %s %s(%s) → %s" % (b["编码"], b["材料"], b["单位"], b["原因"]),
              file=sys.stderr)
    try:
        import csv as _csv
        p = os.path.join(WS, "out", "reports", "表05_出处缺失_阻塞清单.csv")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        new = not os.path.isfile(p)
        with open(p, "a", encoding="utf-8-sig", newline="") as fh:
            w = _csv.DictWriter(fh, fieldnames=list(bad[0].keys()))
            if new:
                w.writeheader()
            w.writerows(bad)
        print("  阻塞清单 → %s" % p, file=sys.stderr)
    except Exception as e:                      # 清单写不出不影响拒出
        print("  （阻塞清单写入失败：%s）" % e, file=sys.stderr)
    raise SystemExit(2)


def assert_unit_src(ok, label):
    """unit_src 空值禁用（TQ-08，Chief 2026-11-13 定）。

    `原值` 与空串是同一语义的两种写法，任何按 unit_src 分组都会把「未换算」拆成两档；
    更糟的是空值分不清「确实是原值」和「字段没写」。这里**宁可不出件**，也不让空值混出去。
    允许值：原值 / 换算 / 推断 / 量级校正（后两者才进 K）。
    """
    allow = {UNIT_SRC_ORIG, CONV_SRC, UNIT_SRC_NA} | set(INFER_SRC)
    bad = []
    for r in ok:
        v = str(r.get("unit_src") or "").strip()
        if not v:
            bad.append((r.get("name"), "空串"))
        elif v not in allow:
            bad.append((r.get("name"), "越界值 %r" % v))
    if bad:
        print("T05_UNIT_SRC=FAIL %s 可算行 %d 条中 %d 条 unit_src 不合规，不出件：%s"
              % (label, len(ok), len(bad), bad[:8]), file=sys.stderr)
        raise SystemExit(2)
    print("T05_UNIT_SRC=PASS %s 可算行 %d 条 unit_src 全部为 %s"
          % (label, len(ok), "/".join(sorted(allow))))


def fill_unit_src_na(rows):
    """把未取价行的 `unit_src` 填成「不适用」，返回填充条数。

    TQ-10：未取价行在 JSON 里是 **`null` 而不是空串 `""`**，两者在 Python 里不等价，
    `if u == "":` 会静默漏掉全部 null。这里统一用 `is None or not str(...).strip()` 判空，
    **同时覆盖 null 与空串**，两种形态都归到「不适用」。
    """
    n = 0
    for r in rows:
        v = r.get("unit_src")
        if v is None or not str(v).strip():
            r["unit_src"] = UNIT_SRC_NA
            n += 1
    return n


def build(*, db, ver, period, ip, city, scopes, price_basis="ex_tax"):
    # 口径层闸门：scopes 必须是口径枚举，否则（例如误传 "ex_tax" 被拆成字符）
    # 每个口径池都会是空的 → 全部落「无匹配」，静默得出「0 可算」。
    if isinstance(scopes, str) or not scopes:
        raise TypeError("scopes 必须是 ('CITY','PROVINCE') 这类元组，收到 %r" % (scopes,))
    bad = [s for s in scopes if s not in ("CITY", "PROVINCE")]
    if bad:
        raise ValueError("scopes 含未知口径 %r（只允许 CITY / PROVINCE）" % (bad,))
    if price_basis not in ("ex_tax", "incl_tax"):
        raise ValueError("price_basis 只允许 ex_tax / incl_tax，收到 %r" % (price_basis,))
    rows, calc, skipped = [], Decimal("0"), []
    per_scope = {}
    n_nonmat = [0]
    n_multi = [0]
    for r in load_rows(db, ver):
        qty = D(r["qty"]) if r["qty"] is not None else None
        bp = D(r["budget_price"]) if r["budget_price"] else None
        item = {"code": r["code"], "name": r["name"], "spec": r["spec"] or "",
                "unit": r["unit"] or "", "qty": str(qty) if qty is not None else None,
                "budget_price": str(m2(bp)) if bp is not None else None,
                "market_price": str(m2(r["market_price"])) if r["market_price"] else None,
                "kind": r["kind"], "info_price": None, "diff_price": None,
                "diff_amount": None, "info_period": None, "matched_by": None,
                "status": None, "reason": None}
        if qty is None or qty <= 0:
            item["status"] = "无用量·不计"
            item["reason"] = "源表工程量为空/0"
            skipped.append(item)
            rows.append(item)
            continue
        if bp is None:
            item["status"] = "无定额价·待核实"
            item["reason"] = "源表无预算价（定额基期价）"
            skipped.append(item)
            rows.append(item)
            continue
        if not period:
            item["status"] = NO_PI
            item["reason"] = "工程期次未定，无从判定同期"
            skipped.append(item)
            rows.append(item)
            continue
        if r["name"] in VARIETY_HOLD:
            item["status"] = VARIETY_PENDING
            item["reason"] = variety_hold_note(r["name"], city, period, r["unit"])
            skipped.append(item)
            rows.append(item)
            continue
        # 沥青族整族排除只对**没有别名依据**的材料生效：别名表里每行都带命中证据行，
        # 有证据的按证据取价；整族一刀切会把「乳化沥青→乳化沥青(国产) p64 序4」也挡掉。
        if ((asphalt_raw(r["name"]) or any(k in str(r["name"]) for k in SUSPECT_FAMILY_KEYS))
                and not IP.resolve_alias(r["name"], r["spec"], r["unit"])):
            item["status"] = NO_PI
            item["reason"] = "沥青族（原材料）match_suspect=1，排除；不用错配价"
            skipped.append(item)
            rows.append(item)
            continue
        hit = ip.lookup(period, r["name"], r["spec"], r["unit"], city, price_basis,
                        scopes=scopes, spec_tier="same_tier", name_fuzzy=0.60)
        if not hit.get("price"):
            reason = hit.get("reason") or ""
            if reason.startswith(NO_UNIT.split("（")[0]):
                item["status"] = NO_UNIT
                item["reason"] = reason
                item["原因"] = "单位待核实"
                skipped.append(item)
                rows.append(item)
                continue
            # 先判多价（同城市同规格同单位多条价）——否则会被归因成「单位需换算 ×1.0」
            amb0 = ({"prices": [], "reason": None, "cities": []} if r["name"] in CALIBER_JUDGED
                    else ambiguous(ip, period, r["name"], r["unit"], city, r["spec"]))
            if amb0["prices"]:
                item["status"] = amb0["reason"]
                if amb0["reason"] == NO_CITY_TIER:
                    item["reason"] = ("同期 %d 条同品同规格价全在外市（%s），%s 无该档，判未匹配；"
                                      "不得用外市价替代" % (amb0["n"], "、".join(amb0["cities"]), city))
                else:
                    item["reason"] = ("本城同品同规格同期有 %d 条不同价（%s），需人工择价并登记"
                                      % (len(amb0["prices"]), "、".join(amb0["prices"])))
                item["候选"] = [{"name": r["name"], "spec": r["spec"], "unit": r["unit"],
                                 "price": x} for x in amb0["prices"][:5]]
                if amb0["reason"] == MULTI_PRICE:
                    n_multi[0] += 1
                rows.append(item)
                continue
            # 城市优先（Chief 2026-11-13）：本市没有同品目候选时，直接判「本市无该档」，
            # 不允许跳到规格比较——那会把品目问题伪装成规格问题。
            _ct = city_tier_precheck(ip, period, r["name"], r["unit"], city, r["spec"])
            if _ct:
                item.update(_ct)
                rows.append(item)
                continue
            # 六类归因；「单位需换算」在品目同一 + 规格档一致时按换算后价计入
            dg = MD.diagnose(ip, period, r["name"], r["spec"], r["unit"], city,
                             scopes=scopes)
            item.update({"原因": dg["原因"], "nearest": dg["nearest"],
                         "nearest_spec": dg["nearest_spec"],
                         "nearest_unit": dg["nearest_unit"],
                         "差异点": dg["差异点"], "候选": dg.get("候选")})
            if dg["原因"] == MD.R_NONMAT:
                item["status"] = NON_MATERIAL
                item["reason"] = dg["差异点"]
                n_nonmat[0] += 1
                rows.append(item)      # 单列，不进待核实统计
                continue
            px, note = MD.converted_price_ex_tax(dg, price_basis)
            # ×1.0 的「换算」等于没换算：单位相同却要对不上名称，说明是别名没登记，
            # 不能借换算分支把「另一个材料」的价顶进来（曾把标准砖配成 800/千块）。
            if dg["原因"] in (MD.R_UNIT, getattr(MD, "R_UNIT_DERIVE", "")) \
                    and float(dg.get("换算系数") or 0) == 1.0:
                item["status"] = NO_PI
                item["reason"] = ("单位未变（×1.0），名称未对上：须人工登记别名（候选 %s）"
                                  % (dg.get("nearest") or "-"))
                item["原因"] = "别名缺失"
                skipped.append(item)
                rows.append(item)
                continue
            if dg["原因"] in (MD.R_UNIT, getattr(MD, "R_UNIT_DERIVE", "单位可换算·需规格推导")) \
                    and px:
                info = D(px)
                scope = (dg.get("_选中") or {}).get("price_scope") or ""
                d_price = m2(info - bp)
                d_amt = m2(qty * d_price)
                item.update({"info_price": str(m2(info)), "diff_price": str(d_price),
                             "diff_amount": str(d_amt), "info_period": period,
                             "info_period_label": ip.period_label(period),
                             "matched_by": "%s（%s→%s ×%g，%s）" % (
                                 "规格推导换算" if dg["原因"] == getattr(
                                     MD, "R_UNIT_DERIVE", "") else "单位换算",
                                 dg["nearest_unit"], r["unit"], dg["换算系数"], note),
                             "推导依据": dg.get("推导依据"),
                             "info_source": (dg.get("_选中") or {}).get("issue"),
                             "info_city": (dg.get("_选中") or {}).get("city"),
                             "info_scope": scope, "status": "可算（换算）",
                             "scope_note": "换算命中：%s" % dg["差异点"]})
                per_scope[scope] = per_scope.get(scope, Decimal("0")) + d_amt
                calc += d_amt
                rows.append(item)
                continue
            if "需人工择价" in str(dg["差异点"]):
                item["status"] = MULTI_PRICE
                item["reason"] = dg["差异点"]
                n_multi[0] += 1
                rows.append(item)
                continue
            if str(dg.get("差异点") or "").startswith("无市本级"):
                item["status"] = NO_CITY_PRICE
                item["reason"] = NO_CITY_PRICE_NOTE
                skipped.append(item)
                rows.append(item)
                continue
            item["status"] = NO_PI
            item["reason"] = "%s：%s" % (dg["原因"], dg["差异点"])
            # 状态词不许盖住 reason（Chief 2026-11-14 组规）：库里能查到同品目行时，
            # 必须写具体原因并带 info_id + 该行 spec，不得写「无同期信息价」。
            if dg["原因"] == MD.R_SPEC:
                item["status"] = SPEC_TIER_MISMATCH
            elif dg["原因"] == MD.R_DIFF_ITEM:
                sibs = same_item_rows(ip, period, r["name"], city)
                if sibs:
                    item["status"] = TIER_INCOMPARABLE
                    item["reason"] = (
                        "档位不可比：库内有同品目 %d 行（%s），本项规格「%s」无可对档；判不命中"
                        % (len(sibs),
                           "；".join("id=%s spec=%s" % (x.get("id"), x.get("spec") or "空")
                                    for x in sibs),
                           r["spec"] or "空"))
                    item["来源候选"] = [{"id": x.get("id"), "spec": x.get("spec"),
                                        "unit": x.get("unit"), "price": x.get("price"),
                                        "price_scope": x.get("price_scope")} for x in sibs]
            skipped.append(item)
            rows.append(item)
            continue
        if r["name"] in VARIETY_HOLD:
            item["status"] = VARIETY_PENDING
            item["reason"] = variety_hold_note(r["name"], city, period, r["unit"])
            skipped.append(item)
            rows.append(item)
            continue
        amb = ({"prices": [], "reason": None, "cities": []} if r["name"] in CALIBER_JUDGED
               else ambiguous(ip, period, r["name"], r["unit"], city, r["spec"]))
        if amb["prices"]:
            item["status"] = amb["reason"]
            if amb["reason"] == NO_CITY_TIER:
                item["reason"] = ("同期 %d 条同品同规格价全在外市（%s），%s 无该档，判未匹配；"
                                  "不得用外市价替代" % (amb["n"], "、".join(amb["cities"]), city))
            else:
                item["reason"] = ("本城同品同规格同期有 %d 条不同价（%s），需人工择价并登记"
                                  % (len(amb["prices"]), "、".join(amb["prices"])))
            item["候选"] = [{"name": r["name"], "spec": r["spec"], "unit": r["unit"],
                             "price": x} for x in amb["prices"][:5]]
            if amb["reason"] == MULTI_PRICE:
                n_multi[0] += 1
            rows.append(item)
            continue
        sid = str(hit.get("source_id") or "")
        if sid in SCOPE_BLOCK_IDS:
            # 严格档：该来源行经核对属市价/县市价，不得计入「全省参考」
            item["status"] = SCOPE_BLOCK_STATUS
            item["reason"] = ("归属不符·非景德镇口径：来源行 id=%s（%s），"
                              "按严格档撤出，须另找本市价" % (sid, SCOPE_BLOCK_IDS[sid]))
            item["source_id"] = sid
            item["source_line"] = hit.get("source_line")
            item["info_scope"] = hit.get("price_scope")
            skipped.append(item)
            rows.append(item)
            continue
        info = D(hit["price"])
        # 倍数闸门：差 >3 倍先判口径（松方/压实方、含运/不含运、成品/半成品），判不出剔除
        if bp and bp != 0:
            ratio = info / bp if info > bp else bp / info
            if ratio > RATIO_LIMIT and r["name"] not in CALIBER_JUDGED:
                item["status"] = CALIBER_PENDING
                item["reason"] = ("基期价 %s vs 信息价 %s 相差 %.2f 倍（>%s），先判口径："
                                  "松方/压实方、含运/不含运、成品/半成品；判不出不进合计"
                                  % (bp, m2(info), ratio, RATIO_LIMIT))
                skipped.append(item)
                rows.append(item)
                continue
        # 价差单价先落两位，再用它乘量：保证表内「数量 × 价差单价 = 价差合计」可复算
        d_price = m2(info - bp)
        d_amt = m2(qty * d_price)
        scope = hit.get("price_scope") or ""
        # unit_src 三值（契约 2026-11-13）：换算 / 原值 / 推断·量级校正。
        # 「空值不等于没有这件事，只是没记下来」——未换算的必须显式写「原值」。
        _fac = (hit.get("convert") or {}).get("factor")
        if _fac not in (None, 1.0):
            _unit_src = CONV_SRC
        else:
            _unit_src = str(hit.get("unit_src") or "").strip() or UNIT_SRC_ORIG
        item.update({"info_price": str(m2(info)), "diff_price": str(d_price),
                     "diff_amount": str(d_amt), "info_period": hit["period"],
                     "info_period_label": hit.get("period_label"),
                     "matched_by": hit.get("matched_by"),
                     "info_source": hit.get("source_file"), "info_city": hit.get("city"),
                     "info_scope": scope, "scope_note": hit.get("scope_note"),
                     "info_incl_tax": hit.get("price_incl_tax"), "tax": hit.get("tax"),
                     "source_id": hit.get("source_id"),
                     "source_line": hit.get("source_line"),
                     "basis_note": hit.get("basis_note"),
                     "unit_inferred": hit.get("unit_inferred"),
                     "unit_src": _unit_src,
                     "alias": hit.get("alias"), "convert": hit.get("convert"),
                     "info_unit": hit.get("info_unit"),
                     "status": ("可算（换算）"
                                if (hit.get("convert") or {}).get("factor")
                                not in (None, 1.0) else "可算")})
        per_scope[scope] = per_scope.get(scope, Decimal("0")) + d_amt
        calc += d_amt
        rows.append(item)
    ok = [r for r in rows if r["status"] in ("可算", "可算（换算）")]
    # C2 硬门禁：可算行必须带 source_id + source_line(含页码)，缺一出件即 exit 2
    assert_source_rows(ok, os.path.basename(os.path.dirname(os.path.abspath(db))))
    # TQ-08 硬门禁：unit_src 不得为空、不得越界（空串 = 忘了写，不能混成「原值」）
    assert_unit_src(ok, os.path.basename(os.path.dirname(os.path.abspath(db))))
    # 全表不使用空串（Chief 2026-11-13 定 (b)）：未取价行没有「单位」这件事，
    # 写「不适用」——留空分不清「不记得」与「不适用」，写「原值」会把没取价伪装成取过价。
    # 注意 JSON 里这些行是 `null` 不是 `""`（TQ-10），判空必须同时覆盖两种形态。
    fill_unit_src_na(rows)
    scope_totals = {k: str(m2(v)) for k, v in per_scope.items()}
    # 价源池行数（表头声明用）：本期本城市市本级行数，不是命中行数
    try:
        _pool = ip._period_pool(period, city, "city" not in ip.cols, True, False)[0] or []
        n_city_pool = len([1 for sc, _r in _pool if str(sc).startswith("CITY_")])
        n_prov_pool = len([1 for sc, _r in _pool if sc == "PROVINCE_全省"])
    except Exception:                      # 池子不可用只影响表头说明，不影响数
        n_city_pool, n_prov_pool = 0, 0
    try:                                   # 库内市本级总行数（含 UNVERIFIED），表头分列
        con = ip._con()
        n_city_total = con.execute(
            "select count(*) from info_price where issue=? and city=? "
            "and price_scope like 'CITY%'", (period, city)).fetchone()[0]
        n_city_usable = con.execute(
            "select count(*) from info_price where issue=? and city=? "
            "and price_scope like 'CITY%' and usable=1", (period, city)).fetchone()[0]
        con.close()
    except Exception:
        n_city_total, n_city_usable = 0, 0
    # 分层护栏：全省层命中行若页属性被判为非全省表 → 只登记不改数（等人工拍板）
    suspects, scope_skip = scope_layer_suspects(ok)
    try:
        write_scope_suspects(suspects, period)
    except OSError:
        pass
    return {"ver": ver, "period": period, "rows": rows, "可算": ok, "待核实": skipped,
            "SCOPE_SUSPECT": suspects, "SCOPE_SUSPECT_SKIP": scope_skip,
            "分口径价差合计": scope_totals,
            "价差合计": str(m2(calc)) if len(scope_totals) <= 1 else None,
            "口径混用": len(scope_totals) > 1,
            "定额价合计": str(m2(sum(D(r["qty"]) * D(r["budget_price"]) for r in ok))),
            "信息价合计": str(m2(sum(D(r["qty"]) * D(r["info_price"]) for r in ok))),
            "单位待核实行数": len([r for r in rows if r["status"] == NO_UNIT]),
            "市本级命中行数": len([r for r in rows
                              if str(r.get("info_scope") or "").startswith("CITY_")]),
            "市本级池行数": n_city_pool, "全省池行数": n_prov_pool,
            "市本级总行数": n_city_total, "市本级可用行数": n_city_usable,
            "城市列位": IP.city_reliability(period)[0],
            "城市列位说明": IP.city_reliability(period)[1],
            "非材料项行数": n_nonmat[0], "待择价行数": n_multi[0],
            "口径待核实行数": len([r for r in rows if r["status"] in
                            (CALIBER_PENDING, VARIETY_PENDING)]),
            "换算命中行数": len([r for r in rows if r["status"] == "可算（换算）"])}


def _sheet(wb, title, proj, plan, period_label, period_src, ip_status, ver,
           city=None, price_basis="ex_tax", coverage_text=None):
    sh = wb.active
    sh.title = title
    sh["A1"] = "主要材料及价差汇总表"
    sh["A1"].font = Font(bold=True, size=14)
    sh["A1"].alignment = Alignment(horizontal="center")
    sh.merge_cells("A1:H1")
    sh["A2"] = "工程名称：%s" % (proj["name"] or "")
    _scopes = sorted(plan.get("分口径价差合计", {}))
    _basis = ("%s·%s分市价" % (period_label, city) if city else "%s·城市未定" % period_label)
    if _scopes and all(x == "PROVINCE_全省" for x in _scopes):
        _basis = "%s·全省价（无分市价）" % period_label
    if city and str(period_label or "").startswith("2021"):
        n_city = len([r for r in plan["可算"]
                      if str(r.get("info_scope") or "").startswith("CITY_")])
        # 表头价源：数据侧把那 7 行单位不可用的行统一改成 usable=0 后，
        # 「可用」与「进池」会相等 → 自动收成两级（候选池 / 进池），不再并列两个"可用"。
        _pool_n = plan.get("市本级池行数", 0)
        _usable_n = plan.get("市本级可用行数", 0)
        _total_n = plan.get("市本级总行数", 0)
        _q = IP.city_quarantine(plan.get("period") or "")
        _qtxt = ""
        if _q.get("rows") is not None:
            _qtxt = ("本期隔离 %s 行（%s，全期全城市）；"
                     % (_q["rows"],
                        ("%.2f%%" % _q["pct"]) if isinstance(_q.get("pct"), (int, float))
                        else (_q.get("pct") or "比例待定")))
        _src = ("①价源：%s本表价源池 %d 行，其中不可用 %d 行（进池 %d 行）/ 本表命中 %d 行，"
                "合计展示匹配率 %.1f%%"
                % (_qtxt, _total_n, _total_n - _pool_n, _pool_n, n_city,
                   plan.get("本表匹配率", 0.0)))
        sh["A2"] = str(sh["A2"].value) + "　｜　" + _src
        intake = _meta_value(plan, "2021_intake")
        if intake:
            sh["A2"] = str(sh["A2"].value) + "　｜　②" + intake.split("；")[0]
        sh["A2"] = (str(sh["A2"].value) +
                    "　｜　③全省价仅参考、未替代；AC-13C/AC-20C 按市本级 AC---20 匹配")
    # SUSPEND_NOTE 只在分市价确实停用期才写；库已修正时不许再把停用声明挂在表上
    if CITY_SUSPENDED and period_label and str(period_label) in CITY_SUSPENDED:
        sh["A2"] = str(sh["A2"].value) + "　｜　" + SUSPEND_NOTE
    # 逐期实况说明（从 城市列位校验.json 的 header_note 读；如 2024-06 的品种不匹配说明）
    _hn = IP.city_quarantine(plan.get("period") or "").get("header_note")
    if _hn:
        sh["A2"] = str(sh["A2"].value) + "　｜　⑤" + _hn
    sh["A3"] = ("价差基准：%s　价源口径：%s　价税口径：%s｜期次来源：%s"
                % (_basis, "、".join(_scopes) or "无可用口径",
                   "除税价" if price_basis == "ex_tax" else "含税价", period_src))
    sh["A4"] = ("口径：定额价=resource_version.budget_price（定额基期价）；同期=期号完全相等，"
                "无同期标「%s」且不进合计，不跨期、不取中位、不编造；只有 unit_status=VERIFIED 的行"
                "作取价依据（UNVERIFIED 标「%s」，不进合计）；不同价源口径分行合计、不混算。" % (NO_PI, NO_UNIT))
    sh["A5"] = ("版本：%s　可算 %d 行（n=%d）/ 待核实 %d 行（其中单位待核实 %d 行）　信息价库：%s"
                % (ver, len(plan["可算"]), len(plan["可算"]), len(plan["待核实"]),
                   plan.get("单位待核实行数", 0), ip_status))
    if plan.get("匹配率说明_分列"):
        sh["A5"] = str(sh["A5"].value) + "　｜　" + plan["匹配率说明_分列"]
    _intake = _meta_value(plan, "2021_intake")
    if _intake and str(period_label or "").startswith("2021"):
        sh["A5"] = (str(sh["A5"].value) + "　｜　④" + _intake.split("；")[0])
    _ui = unit_inferred_summary(plan)
    # 两项并列：只写「推断 0 行」会被读成「本表没换算过」，而换算行其实有依据、数量另计（TQ-06）
    if not _ui["has_field"]:
        _inf_txt = "单位推断 待填（数据侧未产出 unit_src 字段，不得写 0）"
    elif _ui["K"]:
        _inf_txt = ("单位推断 %d 行（unit_src∈{推断,量级校正}，按 unit_norm 取价，属待验；"
                    "明细见 json「单位推断.明细」）" % _ui["K"])
    else:
        # K=0 也要写：沉默会被读成「这版没这句」，读者不知道已逐行核过。
        _inf_txt = ("单位推断 0 行（已逐行核 可算 %d 行，明细为空）" % _ui["可算行数"])
    sh["A5"] = (str(sh["A5"].value) +
                "　｜　单位换算 %d 行（factor≠1，见 json 换算明细，有依据）｜%s"
                % (_ui["换算行数"], _inf_txt))
    if plan.get("未覆盖五档"):
        _nv = [b for b in plan["未覆盖五档"] if b.get("原档") == BUCKET_NO_CONCLUSION]
        if _nv and _nv[0]["条数"]:
            sh["A5"] = (str(sh["A5"].value) +
                        "　｜　注「{0}」{1} 条占比不作结论（抽检 7/10<80%）".format(
                            BUCKET_UNVERIFIED[BUCKET_NO_CONCLUSION], _nv[0]["条数"]))
    sh["A6"] = "声明：" + DECL.replace("**", "")
    _rel = str(plan.get("城市列位") or "").upper()
    _q = IP.city_quarantine(plan.get("period") or "")
    if _rel == "PENDING" and _q.get("pool_release"):
        # 期级 PENDING + 池级放行：两行并列，数照出（2021-06 专用）
        _hr = _q.get("hard_error")
        _rows = _q.get("period_rows")
        _rate = ("%.3f%%" % (100.0 * _hr / _rows)) if (_hr is not None and _rows) else "待定"
        _qc = _q.get("rows")
        _qpct = _q.get("pct")
        _pool_n = plan.get("市本级池行数", 0)
        _tot = plan.get("市本级总行数", 0)
        _hit_c = len([r for r in plan["可算"]
                      if str(r.get("info_scope") or "").startswith("CITY_")])
        _hit_p = len(plan["可算"]) - _hit_c
        # 期级数值会随补 OCR 变动：文案不写死百分比，X 从 城市列位校验.json 现读，
        # 终值落库后表尾自动跟随，不必改文案。
        sh["A6"] = ("本期为 PENDING：期级硬错误率见城市列位校验.json（当前 %s），"
                    "隔离 %s 行（%s）\n"
                    "池级已核：市本级 %d / 可用 %d / 不可用 %d，本表命中 %d = %.1f%%\n"
                    % (_rate, _qc,
                       ("%.2f%%" % _qpct) if isinstance(_qpct, (int, float)) else "待定",
                       _tot, _pool_n, _tot - _pool_n, len(plan["可算"]),
                       plan.get("本表匹配率", 0.0))
                    + str(sh["A6"].value))
    elif _rel == "PENDING":
        sh["A6"] = ("⚠ 城市列位校验中（%s）：%s。本表城市价属**待校验**，不得作为定稿数引用。\n"
                    % (plan.get("城市列位"), (plan.get("城市列位说明") or "")[:120])
                    + str(sh["A6"].value))
    elif _rel == "VERIFIED_WITH_QUARANTINE_LIMITED":
        # 解禁可出表，但标注强度更高（期级硬错误率 0.5%–1.0%）
        sh["A6"] = ("⚠ %s\n" % (_q.get("limited_note")
                                 or "本期硬错误率超 0.5% 线，产物仅作参考")
                    + str(sh["A6"].value))
    elif _rel == "VERIFIED_WITH_QUARANTINE":
        q = IP.city_quarantine(plan.get("period") or "")
        _rows = q.get("rows")
        _pct = q.get("pct")
        line = ("本期已隔离 %s 行（%s），相关材料按无价处理。"
                % (_rows if _rows is not None else "若干",
                   ("%.2f%%" % _pct) if isinstance(_pct, (int, float)) else (_pct or "比例待定")))
        _parts = []
        # `no_reason_rows` 的真因是 CITY_UNKNOWN（原文无城市归属），属「可追不可用」，
        # 产物一律写「城市未知」，不写「无原因」。
        for _k, _lab in (("note_misread", "注记误取"), ("hard_error", "硬错误"),
                         ("unit_missing", "单位缺"), ("unit_wrong", "单位错"),
                         ("seq_shift", "序号连带"), ("no_reason", "城市未知")):
            if q.get(_k) is not None:
                _parts.append("%s %s" % (_lab, q[_k]))
        if _parts:
            line += "其中%s。" % "、".join(_parts)
        sh["A6"] = line + "\n" + str(sh["A6"].value)
    _blk = [r for r in plan["rows"] if r["status"] == SCOPE_BLOCK_STATUS]
    if _blk:
        sh["A6"] = ("严格档：全省参考 0 条（严格档共撤 %d 条；本期命中中 %d 条经核对为市价/县市价已撤：%s）\n"
                     % (len(SCOPE_BLOCK_IDS), len(_blk),
                        "、".join(r["name"] for r in _blk))
                     + str(sh["A6"].value))
    sh["A6"].font = Font(size=9, bold=True)
    if coverage_text:
        sh["A7"] = coverage_text
        sh["A7"].font = Font(size=9)
    for r in (2, 3, 4, 5):
        sh["A%d" % r].font = Font(size=9)
        sh["A%d" % r].alignment = Alignment(wrap_text=False)
    heads = ["序号", "材料编码", "材料名称", "规格型号", "单位", "数量",
             "定额价（元）", "同期信息价（元）", "价差单价（元）", "价差率", "价差合计（元）",
             "价源口径", "备注", "来源行（id｜期次｜页｜seq｜city｜scope）"]
    for c, h in enumerate(heads, 1):
        cell = sh.cell(row=7, column=c, value=h)
        cell.font = Font(bold=True, size=9)
        cell.fill = PatternFill("solid", fgColor="DDEBF7")
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    r0 = 8
    for i, it in enumerate(plan["rows"], 1):
        if it["status"] == "可算":
            note = "项目市场价 %s；%s" % (it["market_price"], it["matched_by"])
            if it.get("scope_note"):
                note += "；%s" % it["scope_note"]
        elif it["status"] == NO_UNIT:
            note = it["reason"] or NO_UNIT
        else:
            note = it["reason"] or it["status"]
        rate = "—"
        if it["status"] in ("可算", "可算（换算）") and it.get("budget_price") \
                and D(it["budget_price"]) != 0:
            r = (D(it["diff_price"]) / D(it["budget_price"]) * 100).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP)
            rate = "%s%%" % r
            if r > 200 or r < -50:
                note += "；跨期价差显著（价差率 %s%%），需在分析中说明" % r
        camt = CALIBER_JUDGED.get(it["name"])
        if camt and it["status"] in ("可算", "可算（换算）"):
            note += "；%s；仅述「落在同期信息价区间内/外」，不作高估/低估定性" % camt
        vals = [i, it["code"], it["name"], it["spec"], it["unit"], it["qty"],
                it["budget_price"], it["info_price"] or
                (NO_UNIT if it["status"] == NO_UNIT else
                 (MULTI_PRICE if it["status"] == MULTI_PRICE else
                  (NO_CITY_TIER if it["status"] == NO_CITY_TIER else NO_PI))),
                it["diff_price"] or (NO_UNIT if it["status"] == NO_UNIT else
                                     (MULTI_PRICE if it["status"] == MULTI_PRICE else
                                      (NO_CITY_TIER if it["status"] == NO_CITY_TIER else NO_PI))),
                rate,
                it["diff_amount"] or "—",
                it.get("info_scope") or "—", note,
                it.get("source_line") or "—"]
        for c, v in enumerate(vals, 1):
            cell = sh.cell(row=r0, column=c, value=v)
            cell.border = BOX
            cell.font = Font(size=9)
            if c >= 6:
                cell.alignment = Alignment(horizontal="right")
        r0 += 1                     # 明细逐行下移（原缺这行，所有材料都覆盖在第 8 行）
    last = r0
    totals = plan.get("分口径价差合计") or {}
    row = last
    for scope, amt in sorted(totals.items()):
        sh.cell(row=row, column=1, value="合计").font = Font(bold=True, size=9)
        sh.cell(row=row, column=9, value="价差合计（%s）" % scope).font = Font(bold=True, size=9)
        c = sh.cell(row=row, column=10, value=amt)
        c.font = Font(bold=True, size=9)
        row += 1
    if not totals:
        sh.cell(row=row, column=1, value="合计").font = Font(bold=True, size=9)
        c = sh.cell(row=row, column=10, value="0.00（无可算行）")
        c.font = Font(bold=True, size=9)
        row += 1
    sh.cell(row=row, column=1,
            value="说明：仅「可算」行计入价差合计；「%s」「%s」行均不计入。"
                  "不同价源口径（分市价 / 全省价）分行合计，**不合并成一个数**。"
                  % (NO_PI, NO_UNIT)).font = Font(size=8, italic=True)
    row += 1
    if plan.get("口径混用"):
        sh.cell(row=row, column=1,
                value="⚠ 本表同时存在分市价与全省价：全省价行仅为「无分市价的补位」，"
                      "其价差不得与分市价相加，也不参与任何合计结论。").font = Font(size=8, italic=True)
        row += 1
    if coverage_text:
        sh.cell(row=row, column=1, value=coverage_text).font = Font(size=8)
        row += 1
    if plan.get("未匹配汇总"):
        sh.cell(row=row, column=1, value=plan["未匹配汇总"]).font = Font(size=9)
        row += 1
    conv = [r for r in plan["rows"] if r["status"] == "可算（换算）"]
    if conv:
        sh.cell(row=row, column=1,
                value="换算明细（%d 行，最易被质疑，逐行可验）：" % len(conv)).font = Font(
            size=9, bold=True)
        row += 1
        for c in conv:
            sh.cell(row=row, column=1, value="%s｜%s→%s ×%s｜换算前 %s → 换算后 %s 元/%s｜价差单价 %s｜依据：%s"
                    % (c["name"], c.get("nearest_unit") or "", c["unit"],
                       (c.get("matched_by") or "").split("×")[-1].split("，")[0],
                       c.get("info_incl_tax") or "-", c.get("info_price"), c["unit"],
                       c.get("diff_price"), (c.get("推导依据") or c.get("matched_by") or "")[:40])
                    ).font = Font(size=8)
            row += 1
    sh.cell(row=row, column=1, value="声明：" + DECL.replace("**", "")).font = (
        Font(size=9, bold=True))
    row += 1
    sh.cell(row=row, column=1,
            value=("本版较上版下降 %s：因剔除「自动取全省最高价」与「多价自动择高」，"
                   " 属纠错不是少算。") % (plan.get("较上版下降") or "—")).font = Font(size=8)
    row += 1
    if plan.get("待择价行数"):
        sh.cell(row=row, column=1,
                value="另有 %d 行「%s」（**本城**同品同规格多条不同价），需人工择价并登记 "
                      "out\\info_price\\择价登记.csv 后方可计入；本表未取任何中位/最低/最高值。"
                      "「候选全在外市/异品目」的行不在此列，已按「%s」判未匹配。"
                      % (plan["待择价行数"], MULTI_PRICE, NO_CITY_TIER)).font = Font(size=8, italic=True)
        row += 1
    if plan.get("覆盖不足声明"):
        sh.cell(row=row, column=1,
                value="⚠ %s（%s）" % (plan["覆盖不足声明"], plan.get("覆盖不足") or "")).font = (
            Font(size=9, bold=True))
        row += 1
    if plan.get("level1挂起"):
        sh.cell(row=row, column=1, value=LEVEL1_SUSPEND_NOTE).font = Font(size=8, italic=True)
        row += 1
    for col, w in (("A", 6), ("B", 12), ("C", 26), ("D", 22), ("E", 8), ("F", 12),
                   ("G", 12), ("H", 15), ("I", 12), ("J", 9), ("K", 13),
                   ("L", 16), ("M", 46)):
        sh.column_dimensions[col].width = w
    sh.freeze_panes = "A8"
    # 抬头是长句（口径/声明/单位推断），A 列宽只有 6 字符、不换行就会被裁掉：
    # 实测 2026-11-13 表-05 PDF 里 A5 只显示到「信息价库」，新加的「单位推断 0 行」整段不可见。
    for _r in (2, 3, 4, 5, 6):
        try:
            sh.merge_cells(start_row=_r, start_column=1, end_row=_r, end_column=8)
        except Exception:
            pass
        _c = sh.cell(row=_r, column=1)
        _c.alignment = Alignment(wrap_text=True, vertical="center")
        sh.row_dimensions[_r].height = 46 if _r >= 5 else 20
    return sh


def convert(xlsx, fmt, outdir):
    os.makedirs(PROFILE, exist_ok=True)
    os.makedirs(TEMP, exist_ok=True)
    env = dict(os.environ, HOME=PROFILE, TMP=TEMP, TEMP=TEMP,
               UserInstallation="file:///" + PROFILE.replace("\\", "/"))
    for exe in (SOFFICE, SOFFICE_COM):
        if not os.path.exists(exe):
            continue
        r = subprocess.run([exe, "-env:UserInstallation=file:///" + PROFILE.replace("\\", "/"),
                            "--headless", "--convert-to", fmt, "--outdir", outdir, xlsx],
                           capture_output=True, env=env, timeout=300)
        want = os.path.join(outdir, os.path.splitext(os.path.basename(xlsx))[0] + "." + fmt)
        if os.path.exists(want):
            return want
    return None


COVERAGE_JSON = os.path.join(WS, "out", "信息价", "_gate", "白改黑覆盖率_v2.json")
COVERAGE_JSON_V1 = os.path.join(WS, "out", "信息价", "_gate", "白改黑覆盖率_202106.json")


def data_side_coverage(period):
    """数据侧覆盖率（族+品目+单位+规格同档口径），只对 2021-06 有产物；找不到就 None。

    v2 产物含「分市/全省/分族」三套口径，v1 只有全量口径；优先读 v2。
    """
    if period != "2021-06":
        return None
    for path in (COVERAGE_JSON, COVERAGE_JSON_V1):
        if not os.path.isfile(path):
            continue
        try:
            d = json.load(open(path, encoding="utf-8"))
        except ValueError:
            continue
        d["_来源文件"] = os.path.basename(path)
        return {p["project"]: p for p in d.get("projects", [])}, d
    return None


def coverage_text(period, proj_name, plan, ip):
    """表尾一行：数据侧覆盖率 + 本表可算率 + UNVERIFIED 不参与。"""
    ds = data_side_coverage(period)
    n_ok, n_all = len(plan["可算"]), len(plan["rows"])
    if ds:
        _per, _d = ds
        tot = float(_d.get("total_material_rows") or 0) or 1.0
        city_pct = 100.0 * float(_d.get("city_hit", 0)) / tot
        any_pct = 100.0 * (float(_d.get("city_hit", 0)) + float(_d.get("province_hit", 0))) / tot
        st = match_stats(plan)
        head = ("匹配覆盖 %.1f%%（景德镇分市 %.1f%%）｜n=%d（本表可算行）"
                "｜13 本合计命中 %d/%d；本表 %.1f%%（分母=需计价材料行 %d）"
                "｜数据侧 %.1f%%（分母=池内可匹配材料行 %d）"
                % (any_pct, city_pct, n_ok,
                   _d.get("city_hit", 0) + _d.get("province_hit", 0),
                   _d.get("total_material_rows", 0),
                   st["本表匹配率"], st["需计价行"], city_pct,
                   _d.get("total_material_rows", 0)))
        return head + "；UNVERIFIED 441 行、沥青族 match_suspect=1 的 237 行均不进"
    own = "本表可算 %d/%d 行（%.1f%%，规格精确/包含口径，较数据侧更严）" % (
        n_ok, n_all, 100.0 * n_ok / n_all if n_all else 0.0)
    if ds:
        per, d = ds
        e = next((v for k, v in per.items() if k in (proj_name,)),
                 next((v for k, v in per.items() if proj_name and proj_name in k), None))
        if e:
            any_cov = e.get("any_cov", e.get("coverage", 0))
            any_hit = e.get("city_hit", 0) + e.get("province_hit", 0) if "city_hit" in e \
                else e.get("matched", 0)
            head = "信息价匹配率 %.1f%%（VERIFIED，13 本合计 %d/%d，其中分市价 %d、全省价 %d）" % (
                100.0 * d.get("any_coverage", d.get("coverage", 0)) * 100 / 100,
                d.get("city_hit", 0) + d.get("province_hit", 0),
                d.get("total_material_rows", 0), d.get("city_hit", 0),
                d.get("province_hit", 0))
            head += "｜本工程 %.1f%%（%d/%d，分市 %d/全省 %d；族+品目+单位+规格同档）" % (
                100.0 * any_cov, any_hit, e["material_rows"],
                e.get("city_hit", 0), e.get("province_hit", 0))
        else:
            head = "信息价匹配率 %.1f%%（VERIFIED，数据侧口径，全量 %d/%d）" % (
                100.0 * d.get("any_coverage", d.get("coverage", 0)),
                d.get("city_hit", d.get("matched", 0)) + d.get("province_hit", 0),
                d.get("total_material_rows", 0))
        tail = "；UNVERIFIED 441 行不参与（单位缺失，见 2021-06.v10.unverified.csv）"
        return head + "；" + own + tail
    return own + ("；UNVERIFIED 行不参与" if plan.get("单位待核实行数") else "")


def gen_one(proj_dir, ver, period, pdf, ip, city, scopes, price_basis="ex_tax",
            tag=""):
    db = os.path.join(proj_dir, "project.db")
    if not os.path.isfile(db):
        raise SystemExit("缺 project.db：%s" % db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    proj = dict(con.execute("select * from project limit 1").fetchone())
    con.close()
    ip = ip or IP.InfoPrice()
    p, label, src = period_for(proj, period)
    city, city_src = city_for(proj, city)
    if p in CITY_SUSPENDED:
        outdir = os.path.join(proj_dir, "out")
        os.makedirs(outdir, exist_ok=True)
        fp = os.path.join(outdir, "表-05_%s_SKIPPED.md" % p)
        with open(fp, "w", encoding="utf-8") as f:
            f.write("# 表-05 未生成（%s）\n\n"
                    "- 原因：分市表城市归属解析 bug（县区页写成设区市 / 同页多表只取首个表头），"
                    "2021-06 分市价作废，等待修正库。\n"
                    "- 处置：本表**不生成**。含「不许引用」数字的产物一律不落盘（02 §7.2）。\n"
                    "- 恢复条件：修正库入库 + `scopes` 透传完成（CITY_市本级 > COUNTY_县区(参考) "
                    "> PROVINCE_全省(参考) > UNKNOWN）。\n"
                    "- **覆盖不足，价差仅供参考，不作审定依据**。\n"
                    "- 本声明随产物形态变化：SKIP 期写在说明文件，表恢复后回到表尾。\n" % p)
        print("SKIP %s：2021-06 城市归属修正中，表-05 不生成 → %s" % (proj["name"], fp))
        return None
    if p and ip.available and ip.has_period(p):
        label = ip.period_label(p)          # 以库内期号为准（如「2023年第6期」）
    if not load_rows(db, ver):
        print("SKIP %s：无 resource_version 材料行（项目级库不出表-05）" % proj["name"])
        return None
    plan = build(db=db, ver=ver, period=p, ip=ip, city=city, scopes=scopes,
                 price_basis=price_basis)
    outdir = os.path.join(proj_dir, "out")
    if tag:
        # 变体件（--tag，如「通用性验证」「LIMITED验证」）**不得与正式产物同目录**：
        # 任何 `表-05_主要材料及价差_*.json` 通配都会把变体算进 13 本指标，
        # 得到「15 文件 / 可算 131 / 16 行无出处」这类失真数（QA 2026-11-13 报）。
        outdir = os.path.join(outdir, "_变体", tag)
    os.makedirs(outdir, exist_ok=True)
    ip_status = ("已接入 %d 行/%s" % (ip.n_rows, os.path.basename(ip.path or ""))
                 if ip.available else "未接入")
    wb = Workbook()
    road = (proj["road"] or proj["name"] or "工程").replace("/", "_").replace("\\", "_")
    plan["未匹配附表"] = write_unmatched_csv(plan, outdir, road + ("_" + tag if tag else ""))
    write_sel_register(plan, proj)
    plan.update(match_stats(plan))
    plan["匹配率分列"] = rate_lines(plan)
    plan["匹配率说明_分列"] = rate_text(plan)
    plan["未覆盖五档"] = bucket_stats(plan)
    plan["未匹配汇总"] = (
        "本工程需计价材料 %d 行，已匹配 %d 行（%.1f%%，其中单位换算 %d 行）；"
        "未匹配 %d 行见附表；另有 %d 行无用量、%d 行非材料项（其他材料费/人工/机械）不参与计算：%s"
        % (plan["需计价行"], plan["已匹配行"], plan["本表匹配率"],
           plan.get("换算命中行数", 0), plan["未匹配行"], plan["无用量行"],
           plan.get("非材料项行", 0), os.path.basename(plan["未匹配附表"])))
    cov = coverage_text(p, proj["name"], plan, ip) if p else None
    if p:
        ds2 = data_side_coverage(p)
        if ds2:
            _per, _d = ds2
            tot = float(_d.get("total_material_rows") or 0) or 1.0
            plan["覆盖不足"] = "匹配覆盖 %.1f%%（景德镇分市 %.1f%%）" % (
                100.0 * (float(_d.get("city_hit", 0)) + float(_d.get("province_hit", 0))) / tot,
                100.0 * float(_d.get("city_hit", 0)) / tot)
            plan["level1挂起"] = True
            plan["覆盖不足声明"] = "覆盖不足，价差仅供参考，不作审定依据"
    _sheet(wb, "表-05", proj, plan, label, src, ip_status, ver, city, price_basis, cov)
    name = "表-05_主要材料及价差_%s" % ((proj["road"] or proj["name"] or "工程")
                                  + ("_" + tag if tag else ""))
    name = name.replace("/", "_").replace("\\", "_")
    xlsx = os.path.join(outdir, name + ".xlsx")
    wb.save(xlsx)
    outs = {"xlsx": xlsx, "ods": None, "pdf": None}
    outs["ods"] = convert(xlsx, "ods", outdir)
    if pdf:
        outs["pdf"] = convert(xlsx, "pdf", outdir)
    res = {"工程": proj["name"], "版本": ver, "期间": p, "期号": label, "期次来源": src,
           "城市": city, "城市来源": city_src, "价税口径": "除税价" if price_basis == "ex_tax" else "含税价",
           "信息价库": ip_status, "可算行": len(plan["可算"]),
           "待核实行": len(plan["待核实"]),
           "单位待核实行": plan.get("单位待核实行数", 0),
           "分口径价差合计": plan.get("分口径价差合计", {}),
           "口径混用": plan.get("口径混用"),
           "价差合计": plan["价差合计"],
           "匹配率说明": cov,
           "需计价行": plan.get("需计价行"), "已匹配行": plan.get("已匹配行"),
           "未匹配行": plan.get("未匹配行"), "无用量行": plan.get("无用量行"),
           "本表匹配率": plan.get("本表匹配率"),
           "非材料项行": plan.get("非材料项行"),
           "换算命中行数": plan.get("换算命中行数"),
           "未匹配汇总": plan.get("未匹配汇总"),
           "未匹配附表": plan.get("未匹配附表"),
           "覆盖不足": plan.get("覆盖不足"),
           "覆盖不足声明": plan.get("覆盖不足声明"),
           "level1挂起": plan.get("level1挂起"),
           "定额价合计": plan["定额价合计"], "信息价合计": plan["信息价合计"],
           "待核实明细": [{"name": x["name"], "spec": x["spec"], "reason": x["reason"]}
                       for x in plan["待核实"]],
           # 单位推断恒有字段（K=0 也写），并含「换算行数/换算明细」两个不同性质的数并列；
           # has_field 不外发。K 与换算行数禁止合并（TQ-06）。
           "单位推断": {k: v for k, v in unit_inferred_summary(plan).items()
                      if k != "has_field"},
           "行": plan["rows"], "产物": outs,
           # 五档表版本随件走（Chief 2026-11-14）：这是对外引用过的件，条数动过必须能查到。
           # 注意 `out\信息价\_gate\表05_合盛路_未覆盖五档.json` 由 tools\gate_5nums.py 另写，
            # 那边也要带同一字段，否则版本只在本书 JSON 里有、汇总件里没有。
           "未覆盖五档版本": BUCKET_TABLE_VERSION,
           "未覆盖五档": plan.get("未覆盖五档"),
           # TQ-07：--no-pdf 的批次必须自报「没有对外件」，否则下游会以为 PDF 在
           "对外件": ("PDF 已出：%s" % os.path.basename(outs["pdf"])) if outs["pdf"]
                     else "本批次未出 PDF（--no-pdf）：只有数据件，不得作为对外件引用",
           "口径": {"价差基准": "工程同期省信息价（level=1）",
                    "同期判定": "期号完全相等；不跨期、不取中位、不编造",
                    "定额价": "resource_version.budget_price＝定额基期价"}}
    with open(os.path.join(outdir, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    print("TABLE05=%s 期号=%s 可算=%d 待核实=%d 单位待核实=%d 口径=%s"
          % (proj["name"], label, len(plan["可算"]), len(plan["待核实"]),
             plan.get("单位待核实行数", 0),
             "混合（分行合计）" if plan.get("口径混用") else
             ("、".join(plan.get("分口径价差合计", {})) or "无")))
    for sc, amt in sorted((plan.get("分口径价差合计") or {}).items()):
        print("  价差合计（%s）=%s" % (sc, amt))
    if not ip.available:
        print("  INFO_PRICE=未接入（数据侧 info_price 在建）→ 全表标「%s」，不出数字" % NO_PI)
    elif not plan["可算"]:
        print("  INFO_PRICE=已接入但本期无可匹配行 → 「%s」" % NO_PI)
    print("  ODS=%s" % (outs["ods"] or "转换失败"))
    print("  PDF=%s" % (outs["pdf"] or "未出"))
    return res


def aggregate_unmatched(rows, out_path):
    """13 本未匹配材料汇总：名称/规格/单位/出现本数/总用量/原因，按 出现本数×用量 降序。"""
    import csv as _csv
    agg = {}
    for r in rows:
        fp = r.get("未匹配附表")
        if not fp or not os.path.isfile(fp):
            continue
        proj = r.get("工程")
        with open(fp, encoding="utf-8-sig") as f:
            for u in _csv.DictReader(f):
                if u["原因"] in ("无用量·不计", NON_MATERIAL, "非材料项"):
                    continue
                key = (u["名称"], u["规格"], u["单位"], u["原因"],
                       u.get("nearest") or "", u.get("nearest_spec") or "",
                       u.get("nearest_unit") or "")
                e = agg.setdefault(key, {"本": set(), "用量": Decimal("0"),
                                         "差异点": u.get("差异点") or ""})
                e["本"].add(proj)
                try:
                    e["用量"] += Decimal(str(u["项目用量"] or 0))
                except Exception:
                    pass
    out = []
    for (n, sp, un, why, n1, n2, n3), e in agg.items():
        out.append({"名称": n, "规格": sp, "单位": un, "出现本数": len(e["本"]),
                    "总用量": str(m2(e["用量"])), "原因": why,
                    "nearest": n1, "nearest_spec": n2, "nearest_unit": n3,
                    "差异点": e.get("差异点") or "",
                    "_score": Decimal(len(e["本"])) * e["用量"]})
    out.sort(key=lambda x: -x["_score"])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["名称", "规格", "单位", "出现本数", "总用量", "原因",
                    "nearest", "nearest_spec", "nearest_unit", "差异点"])
        for x in out:
            w.writerow([x["名称"], x["规格"], x["单位"], x["出现本数"], x["总用量"],
                        x["原因"], x["nearest"], x["nearest_spec"], x["nearest_unit"],
                        x["差异点"]])
    return {"路径": out_path, "条目": len(out),
            "涉及本数": len({p for r in rows for p in [r.get("工程")] if p})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--ver", default="v2")
    ap.add_argument("--period")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--city", help="工程所在设区市（信息价按城市分列，必填才有价）")
    ap.add_argument("--price-basis", default="ex_tax", choices=["ex_tax", "incl_tax"])
    ap.add_argument("--info-db", help="指定信息价库（默认自动探测）")
    ap.add_argument("--scopes", default="CITY,PROVINCE",
                    help="允许的价源口径顺序：CITY,PROVINCE（默认）或 CITY（只要分市）")
    ap.add_argument("--tag", default="",
                    help="产物名后缀（如通用性验证），避免覆盖另一期次的表-05")
    ap.add_argument("--json")
    a = ap.parse_args()
    ip = IP.InfoPrice(a.info_db)
    scopes = tuple(x.strip().upper() for x in a.scopes.split(",") if x.strip())
    if a.dir:
        res = gen_one(a.dir, a.ver, a.period, not a.no_pdf, ip, a.city,
                      scopes, a.price_basis, a.tag)
        if res is None:
            return 0
        if a.json:
            json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False,
                      indent=1, default=str)
        return 0
    if not a.all:
        raise SystemExit("给 --dir 或 --all")
    scope_sum = {}
    # 批次标记（Chief 2026-11-14）：单次 --all 可能超过 300s（带 PDF 时实测 376s），
    # 仅凭 mtime 跨度会把"一次连续运行"误判成混批。写一份标记，记录本次运行
    # 的起止与逐本产出，下游据此判 SINGLE，而不是靠猜时间窗。
    import time as _t
    _run = {"run_id": _t.strftime("%Y%m%d%H%M%S"), "start": _t.time(), "books": []}
    rows = []
    skipped_books = []
    for d in sorted(os.listdir(PROJ_ROOT)):
        pd = os.path.join(PROJ_ROOT, d)
        if not os.path.isfile(os.path.join(pd, "project.db")):
            continue
        try:
            r = gen_one(pd, a.ver, a.period, not a.no_pdf, ip, a.city, scopes,
                        a.price_basis)
        except SystemExit as e:
            # 每本缺出处 → 该本不出件；但**整批不得静默变绿**
            print("SKIP %s：%s" % (d, e), file=sys.stderr)
            skipped_books.append(d)
            continue
        if r is None:
            continue
        rows.append(r)
        _run["books"].append({"本": r.get("工程"), "产物": r.get("产物"),
                              "对外件": r.get("对外件")})
        for sc, amt in (r.get("分口径价差合计") or {}).items():
            scope_sum[sc] = scope_sum.get(sc, Decimal("0")) + D(amt)
    _run["end"] = _t.time()
    _run["count"] = len(rows)
    _mk = os.path.join(WS, "out", "reports", "表05_批次标记.json")
    try:
        os.makedirs(os.path.dirname(_mk), exist_ok=True)
        with open(_mk, "w", encoding="utf-8") as fh:
            json.dump(_run, fh, ensure_ascii=False, indent=1)
        print("BATCH_MARK=%s run_id=%s 本数=%d 耗时=%.0fs"
              % (_mk, _run["run_id"], _run["count"], _run["end"] - _run["start"]))
    except Exception as e:
        print("WARN 批次标记写入失败：%s" % e, file=sys.stderr)
    print("TABLE05_ALL=%d 本 期号一致=%s 口径档=%s SKIP=%d"
          % (len(rows), len({r["期号"] for r in rows}) == 1,
             "、".join(sorted(scope_sum)) or "无", len(skipped_books)))
    for sc, amt in sorted(scope_sum.items()):
        print("  分口径合计（%s）=%s" % (sc, m2(amt)))
    agg = aggregate_unmatched(rows, os.path.join(WS, "out", "reports",
                                                 "表05_未匹配材料_13本汇总.csv"))
    print("UNMATCHED_AGG=%s 条目=%d" % (agg["路径"], agg["条目"]))
    if len(scope_sum) > 1:
        print("  ⚠ 口径混用：分市价与全省价**不得相加**，上面两行分开列示，不提供合并总数")
    if a.json:
        json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False,
                  indent=1, default=str)
    if skipped_books:
        print("TABLE05_SOURCE_GATE=FAIL 整批 %d 本未出件：%s"
              % (len(skipped_books), "、".join(skipped_books)), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
