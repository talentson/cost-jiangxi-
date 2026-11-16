# -*- coding: utf-8 -*-
"""A10 合理性判据（新口径，2026-11-11 Chief 定）：项目市场价 vs **工程同期省信息价** 偏差分布。

旧口径（作废）：`Σ量×市价 / Σ量×定额基期价 − 1` = **跨期价差**（13 本 +28.79%~+47.37%），
只能作价差披露，不能当合理性阈值（否则 13/13 全命中＝无信号）。

新口径：
  · 基准 = 同期省信息价（`info_price` level 1，期号完全相等）；
  · 单材料偏差率 `dev = 项目市场价 / 同期信息价 − 1`；
  · 分布：金额加权偏差（Σ量×市价 / Σ量×信息价 − 1）、中位、P10/P90、|dev|>阈值 计数与占比；
  · 阈值 **软件自定义**（默认 20%），必须在报告里写明「阈值软件自定义」；
  · 版本必须钉住：**只算 v2（审定）**，v1 送审单独算时须显式 `--ver v1`（两者混用会翻转结论）；
  · 同期信息价缺失 → 一律「待核实」，不拿别的期次、不拿定额基期价顶。

用法：
  python tools\\real\\a10_price_deviation.py --dir out\\projects\\real\\白改黑-合盛路
  python tools\\real\\a10_price_deviation.py --all --json out\\out_a10.json
"""
import argparse
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, os.path.join(WS, "tools", "reports"))

import info_price as IP  # noqa: E402
import price_period as PP  # noqa: E402
from gen_material_diff import (period_for, city_for, MAT_KINDS,  # noqa: E402
                               data_side_coverage)

PROJ_ROOT = os.path.join(WS, "out", "projects", "real")
OUT_DIR = os.path.join(WS, "out", "real")
THRESHOLD = Decimal("0.20")          # 软件自定义阈值（非规范值）
# 解冻门槛（Chief 2026-11-11）：命中率 ≥65% 且 ±5% 内 ≥40% 才允许出偏差结论
COVER_MIN = Decimal("0.65")
WITHIN5_MIN = Decimal("0.40")
STATE_CITY_FIX = "城市归属修正中（分市价作废），偏差未定标"
STATE_LOW_COVER = "匹配覆盖不足（景德镇分市 %.1f%%），偏差未定标"
STATE_LOW_COVER2 = ("匹配覆盖不足（本引擎口径 %.1f%%，分母=需计价材料行 %d"
                    "｜数据侧口径 %.1f%%，分母=池内可匹配行 %d），偏差未定标")
# 允许出「分族参考」的族（Chief 2026-11-11）：碎石卵石 / 沥青混凝土 / 混凝土；
# 沥青族命中 24 城 + 46 省、±20% 全 0 → 数据侧标 match_suspect=1，先不用。
FAMILY_ALLOW = ("沥青混凝土",)      # 修复后仅此族 ±5% 达标（n=65、76.9%）
FAMILY_VOID = {
    "碎石卵石": "缺陷期产物·已作废（修复后 ±5% 归 0）",
    "混凝土": "缺陷期产物·已作废（±5% 归 0、±20% 100%：统一下浮型，只能作方向一致性佐证，不叫分族参考）",
}
FAMILY_BLOCK = {"沥青": "match_suspect=1（命中 24 城+46 省、±20% 全 0，疑错配，待数据侧查）"}
FAMILY_BLOCK_NAME = ("石油沥青", "改性沥青", "乳化沥青")
STATE_DONE = "已执行"
STATE_NO_DB = "口径已定·数据未接入（同期省信息价库）"
STATE_NO_HIT = "口径已定·同期无可匹配材料（待核实）"
STATE_NO_PERIOD = "口径已定·工程期次未定（待核实）"


def D(x):
    return Decimal(str(x))


def m2(x):
    return D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def pct(x, n=2):
    return str((D(x) * 100).quantize(Decimal("0.01") if n == 2 else Decimal("0.0001"),
                                     rounding=ROUND_HALF_UP)) + "%"


def quantile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return s[0]
    q = D(q)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] * (1 - frac) + s[hi] * frac


def analyze_one(proj_dir, ver="v2", period=None, threshold=THRESHOLD, ip=None,
                city=None, price_basis="ex_tax"):
    db = os.path.join(proj_dir, "project.db")
    if not os.path.isfile(db):
        raise SystemExit("缺 project.db：%s" % db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    proj = dict(con.execute("select * from project limit 1").fetchone())
    kinds = ",".join("'%s'" % k for k in MAT_KINDS)
    try:
        rows = [dict(r) for r in con.execute(
            "select code,name,spec,unit,qty,budget_price,market_price from resource_version"
            " where ver=? and kind in (%s) order by rowid" % kinds, (ver,))]
    except sqlite3.OperationalError:
        rows = []                     # 项目级/2004 库无 resource_version：不判 A10
    con.close()
    if not rows:
        raise SystemExit("无 resource_version 材料行")
    ip = ip or IP.InfoPrice()
    p, label, src = period_for(proj, period)
    city, city_src = city_for(proj, city)
    if p and ip.available and ip.has_period(p):
        label = ip.period_label(p)

    matched, unmatched = [], []
    for r in rows:
        qty = D(r["qty"]) if r["qty"] is not None else None
        mk = D(r["market_price"]) if r["market_price"] else None
        if not qty or qty <= 0 or mk is None or mk <= 0:
            unmatched.append({"name": r["name"], "reason": "无用量或无项目市场价"})
            continue
        if not p:
            unmatched.append({"name": r["name"], "reason": "工程期次未定"})
            continue
        hit = ip.lookup(p, r["name"], r["spec"], r["unit"], city, price_basis,
                        scopes=("CITY",))          # A10 只用市本级，全省/县区/其他市不参与
        if not hit.get("price"):
            unmatched.append({"name": r["name"], "reason": hit.get("reason")})
            continue
        info = D(hit["price"])
        matched.append({"code": r["code"], "name": r["name"], "spec": r["spec"] or "",
                        "unit": r["unit"], "qty": str(qty), "market": str(m2(mk)),
                        "info": str(m2(info)), "dev": float(mk / info - 1),
                        "matched_by": hit.get("matched_by"),
                        "amt_market": str(m2(qty * mk)), "amt_info": str(m2(qty * info))})

    # 覆盖 = 可算 / 有量有市价的材料行；门槛决定是否允许出偏差结论
    base_rows = [r for r in rows
                 if r["qty"] and D(r["qty"]) > 0 and r["market_price"]
                 and D(r["market_price"]) > 0]
    cover_own = D(len(matched)) / D(len(base_rows)) if base_rows else Decimal("0")
    cover = cover_own
    cover_basis = "本引擎严格口径"
    ds_cov = None
    ds = data_side_coverage(p) if p else None
    fam_ref = []
    if ds:
        per, d = ds
        e = next((v for k, v in per.items() if k == proj["name"]), None)
        if d.get("city_coverage") is not None:
            # 分市价覆盖率：白改黑按「景德镇 > 全省」，定标只看分市价；逐工程优先
            if e and e.get("city_cov") is not None:
                cover = D(str(e["city_cov"]))
                cover_basis = "数据侧·分市价（%d/%d 本工程）" % (
                    e.get("city_hit", 0), e.get("material_rows", 0))
            else:
                cover = D(str(d["city_coverage"]))
                cover_basis = "数据侧·分市价（%d/%d 全 13 本）" % (
                    d.get("city_hit", 0), d.get("total_material_rows", 0))
        elif e and e.get("material_rows"):
            ds_cov = D(str(e.get("city_cov", e.get("coverage"))))
            cover = ds_cov
            cover_basis = "数据侧·分市价"
        # 分族参考：只留达标族（当前仅沥青混凝土）；作废族单列文字说明，不进表
        for f in d.get("families", []):
            name = f.get("family") or ""
            if name in FAMILY_BLOCK or any(x in name for x in FAMILY_BLOCK_NAME):
                continue
            if name in FAMILY_VOID:
                continue
            if name not in FAMILY_ALLOW:
                continue
            if not f.get("city_hit"):
                continue
            fam_ref.append({
                "族": name, "分市命中": f.get("city_hit"), "全省命中": f.get("province_hit"),
                "±5%内": f.get("city_within5"), "±20%内": f.get("city_within20"),
                "标注": "分族参考·非全量定标"})
    within5 = (D(len([x for x in matched if abs(D(str(x["dev"]))) <= D("0.05")]))
               / D(len(matched))) if matched else Decimal("0")
    res = {"工程": proj["name"], "版本": ver, "期间": p, "期号": label, "期次来源": src,
           "城市": city, "城市来源": city_src, "价税口径": "除税价" if price_basis == "ex_tax" else "含税价",
           "阈值": str(threshold), "阈值性质": "软件自定义（非江西省规范值）",
           "信息价库": (os.path.basename(ip.path or "") if ip.available else None),
           "材料行": len(base_rows), "可算": len(matched), "待核实": len(unmatched),
           "匹配覆盖率": round(float(cover) * 100, 1),
           "匹配覆盖率口径": cover_basis,
           "本引擎严格覆盖率": round(float(cover_own) * 100, 1),
           "解冻门槛": {"分市命中率>=": "%d%%" % int(COVER_MIN * 100),
                    "±5%内>=": "%d%%" % int(WITHIN5_MIN * 100)}}
    if not ip.available:
        res["状态"] = STATE_NO_DB
    elif not p:
        res["状态"] = STATE_NO_PERIOD
    elif not matched:
        res["状态"] = STATE_NO_HIT
    elif ds is not None and cover < COVER_MIN:
        # 覆盖门槛只在有数据侧覆盖率产物的期次启用（当前仅 2021-06）；其余期次按常规出分布
        # 冻结：只报门槛指标，不出任何偏差结论
        g_all = None
        tot_all = 0
        if ds:
            _p, _d = ds
            if _d.get("city_coverage") is not None:
                g_all = 100.0 * (float(_d.get("city_hit", 0)) + float(_d.get("province_hit", 0))) \
                    / (float(_d.get("total_material_rows") or 1))
                tot_all = int(_d.get("total_material_rows") or 0)
        own_pct = float(cover_own) * 100
        if p in ("2021-06",) and len(matched) < 30:
            _rel, _note = IP.city_reliability(p)
            res["状态"] = "市本级价覆盖不足（n=%d<30）" % len(matched)
            if str(_rel).upper() == "PENDING":
                res["状态"] += "＋期级 PENDING"
            res["城市列位"] = _rel
            res["已冻结"] = True
            res["冻结原因"] = ("景德镇市本级 2021-06 仅 %d 条命中，样本不足以出分布；"
                          "全省价与县区价不得替代" % len(matched))
            return res
        if False:
            res["状态"] = STATE_CITY_FIX
            res["冻结原因"] = ("分市表城市归属解析 bug（县区页被写成设区市、同页多表只取首个表头），"
                          "数据侧修正入库前，2021-06 分市价全部作废；A10 不出数，exit 2")
            res["已冻结"] = True
            res.pop("±5%内占比（门槛指标，非结论）", None)
            res.pop("±20%内占比（门槛指标，非结论）", None)
            return res
        res["状态"] = (STATE_LOW_COVER2 % (own_pct, len(base_rows), g_all, tot_all)
                     if g_all is not None else STATE_LOW_COVER % (float(cover) * 100))
        res["状态口径"] = ("前一个数=本引擎（分母=需计价材料行 %d）；后一个数=数据侧（分母=池内可匹配行 %d）"
                      % (len(base_rows), tot_all))
        if ds:
            _per, _d = ds
            v = (_d.get("dev_city") or {}).get("within5")
            if v is None:
                v = _d.get("within_5pct")
            res["±5%内占比（门槛指标，非结论）"] = (round(float(v) * 100, 1)
                                           if v is not None else None)
            if (_d.get("dev_city") or {}).get("within20") is not None:
                res["±20%内占比（门槛指标，非结论）"] = round(
                    float(_d["dev_city"]["within20"]) * 100, 1)
        else:
            res["±5%内占比（门槛指标，非结论）"] = round(float(within5) * 100, 1)
        res["冻结原因"] = ("匹配覆盖不足：同名不同物/不同计量基数的错配会主导分布，"
                       "偏差分布不可信。等数据侧做「品目级规格同档 + 成品/半成品分族」后重评。")
        if FAMILY_VOID:
            res["已作废族"] = [{"族": k, "说明": v} for k, v in FAMILY_VOID.items()]
        if fam_ref:
            res["分族参考"] = fam_ref
            res["分族参考说明"] = ("分族参考·非全量定标：仅用于提示，不得当 A10 结论；"
                             "沥青族已按 match_suspect 排除")
        res["已冻结"] = True
    else:
        res["状态"] = STATE_DONE
        res["±5%内占比"] = round(float(within5) * 100, 1)
    if matched and not res.get("已冻结"):
        devs = [D(str(x["dev"])) for x in matched]
        amt_m = sum(D(x["amt_market"]) for x in matched)
        amt_i = sum(D(x["amt_info"]) for x in matched)
        over = [x for x in matched if abs(D(str(x["dev"]))) > threshold]
        res.update({
            "金额加权偏差": pct(amt_m / amt_i - 1),
            "中位偏差": pct(quantile(devs, 0.5)),
            "P10": pct(quantile(devs, 0.10)), "P90": pct(quantile(devs, 0.90)),
            "最小": pct(min(devs)), "最大": pct(max(devs)),
            "超阈值条数": len(over), "超阈值占比": pct(D(len(over)) / D(len(matched))),
            "项目市场价合计": str(m2(amt_m)), "同期信息价合计": str(m2(amt_i)),
            "超阈值明细": sorted(over, key=lambda x: -abs(x["dev"]))[:20],
            "偏差最大10条": sorted(matched, key=lambda x: -abs(x["dev"]))[:10],
        })
    res["待核实明细"] = unmatched[:40]
    return res


def write_md(results, path):
    L = ["# A10 合理性判据·偏差分布（项目市场价 vs 同期省信息价）", "",
         "口径：`dev = 项目市场价 / 同期省信息价 − 1`；基准为省信息价 level 1，**期号完全相等**；"
         "**阈值 20% 为软件自定义**（非规范值），只作疑似提示，不作出结论。",
         "版本：只算 v2（审定）；v1 送审如需比较须单独跑。", "",
         "| 工程 | 期号 | 状态 | 可算/材料行 | 金额加权偏差 | 中位 | 超阈值(20%) |",
         "|---|---|---|---|---|---|---|"]
    for r in results:
        L.append("| %s | %s | %s | %d/%d | %s | %s | %s |" % (
            r["工程"], r["期号"], r["状态"], r["可算"], r["材料行"],
            r.get("金额加权偏差", "—"), r.get("中位偏差", "—"),
            ("%d 条（%s）" % (r["超阈值条数"], r["超阈值占比"])) if r.get("超阈值条数") is not None else "—"))
    L += ["", "> 待核实原因统一为「无同期信息价·待核实」：不跨期取价、不取中位、不用定额基期价顶。",
          "> 同期信息价库由数据侧建设（`out\\info_price\\info_price.db`，省信息价 level=1），"
          "引擎侧只读。"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--ver", default="v2")
    ap.add_argument("--period")
    ap.add_argument("--threshold", default="0.20")
    ap.add_argument("--city", help="工程所在设区市（信息价按城市分列）")
    ap.add_argument("--price-basis", default="ex_tax", choices=["ex_tax", "incl_tax"])
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args()
    ip = IP.InfoPrice()
    results = []
    if a.dir:
        results = [analyze_one(a.dir, a.ver, a.period, D(a.threshold), ip,
                               a.city, a.price_basis)]
    elif a.all:
        for d in sorted(os.listdir(PROJ_ROOT)):
            pd = os.path.join(PROJ_ROOT, d)
            if not os.path.isfile(os.path.join(pd, "project.db")):
                continue
            try:
                results.append(analyze_one(pd, a.ver, a.period, D(a.threshold), ip,
                                           a.city, a.price_basis))
            except SystemExit as e:
                print("SKIP %s：%s" % (d, e))
    else:
        raise SystemExit("给 --dir 或 --all")
    for r in results:
        print("A10 %-16s 期号=%-8s 状态=%s 覆盖=%s%% 加权偏差=%s 超阈值=%s"
              % (r["工程"], r["期号"], r["状态"], r.get("匹配覆盖率", "—"),
                 r.get("金额加权偏差", "—（冻结）"),
                 r.get("超阈值条数", "—（冻结）")))
    os.makedirs(OUT_DIR, exist_ok=True)
    jp = a.json or os.path.join(OUT_DIR, "A10_偏差分布.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    mp = write_md(results, a.md or os.path.join(OUT_DIR, "A10_偏差分布.md"))
    print("JSON=%s" % jp)
    print("MD=%s" % mp)
    frozen = [r for r in results if r.get("已冻结")]
    print("A10_STATE=%s" % results[0]["状态"] if len(results) == 1 else
          "A10_STATE=多本 %d，其中冻结 %d" % (len(results), len(frozen)))
    return 1 if frozen else 0


if __name__ == "__main__":
    sys.exit(main())
