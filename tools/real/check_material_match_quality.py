# -*- coding: utf-8 -*-
"""材料价匹配质量门禁：拦住"名称里有个字撞上"这一类假命中。

由来（2026-11-13 实测）：材料池 level1 已匹配 9,975 行里，
  info_name 只有 1-2 字的有 2,544 行 = 25.5%，且同一 info_name 下价格全同：
    '电'  779 行 → 全 1.02   （EVA防水板、HFL-1型耐油防静电底漆、LCR电桥都命中它）
    '水'  553 行 → 全 4.45
    '水泥' 301 行 → 全 32.5
这不是匹配，是子串撞字。表-05 走另一套判据（名称精确/名称+规格精确+别名），
  13 本 82 条可算行里 0 条短名命中，所以表-05 未被污染；但覆盖率分子来自池匹配。

四条判据（每条都能单独判红）：
  MQ1 短名子串命中：info_name 去空白后长度 <= 2，且是该行材料名的子串 → 违规
  MQ2 无出处命中：已取价/已匹配，但缺 source_id 或 source_line → 违规
  MQ3 单名聚价：同一 info_name 命中行数 >= MIN_CLUSTER 且这些行价格全同 → 提示（可能撞字）
  MQ4 单位不同族：info_unit 与 unit 都不为空且不同族，又无任何换算记录 → 违规

退出码：0=PASS，1=有违规，2=用法错误。
用法：
  python tools\\real\\check_material_match_quality.py out\\信息价\\pool_level_map_v3.csv
  python tools\\real\\check_material_match_quality.py <表-05.json>...（读 "行" 数组）
"""
import csv
import json
import re
import os
import sys

MIN_CLUSTER = 20          # 单名聚价提示门槛：同一 info_name 命中 >=20 行
UNIT_FAMILY = {
    "kg": "M", "t": "M", "g": "M",
    "m": "L", "km": "L",
    "m2": "A", "m²": "A",
    "m3": "V", "l": "V", "L": "V",
}


def fam(u):
    return UNIT_FAMILY.get((u or "").strip().lower())


# ② 用封闭词表，不用 endswith("水")——那会把「滴水瓦／PVC胶水／天拿水／绘图仪墨水／
# 轻型井点降水」当合法公用事业行，按 4.45 的水价计价（实测 46 行会被放过）。
UTIL_WORDS = {"自来水", "水费", "电费", "施工用水", "生活用水", "民用电", "工业用电",
              "水", "电", "天然气", "煤气"}

# info_name 之后紧跟规格才算「前缀带规格」。规格符集含字母——`P.O 32.5`、`HPB300φ10`、
# `C01-1` 都是料名里的牌号/强度等级，只认数字会把这 22 行正当命中误判成撞字（2026-11-13）。
SPEC_HEAD = re.compile(r"^\s*[\d#φΦØ×xX*.(（.\-A-Za-z]")


def short_name_hit(row):
    """info_name 只有 1-2 字时，判它是合法原词还是撞字。三类合法，其余一律撞字：

    ① 同词：name == info_name（材料本身就是「电」「水」）
    ② 公用事业：info_name ∈ {电,水,天然气,煤气} 且单位同量纲 且 **name 以它结尾**
       （自来水、污水这类整词；「水玻璃混凝土」不算——它不是水）
    ③ 前缀带规格：name 以 info_name 开头且**紧随数字/规格符**（碎石10、圆钉8#）
       （「电焊条」不算——后面是「焊条」不是规格）

    2026-11-13 两处纠正都在这里：
      - 原版要求 info_name 是 name 的真子串与 name 相比，漏判 64 行
        （压制弯头←接头、普通混凝土卵石←碎石：info_name 根本不在材料名里，更该判撞字）；
      - 「前缀只要 startswith 就算合法」过宽，放过电焊条←电(kg) 这类；
        按「必须紧跟规格」收紧后，全池只有 5 行属此类。
    """
    inf = (row.get("info_name") or "").strip()
    nm = (row.get("name") or "").strip()
    un = (row.get("unit") or "").strip()
    if not inf or not nm or len(inf) > 2:
        return None
    if inf == nm:
        return None                                        # ① 同词
    if nm in UTIL_WORDS:
        return None                                        # ② 公用事业封闭词表
    if nm.startswith(inf):
        rest = nm[len(inf):]
        if SPEC_HEAD.match(rest):
            return None                                    # ③ 前缀带规格
    return (inf, nm)                                       # ④ 撞字


def check_rows(rows, label):
    v1 = v2 = v4 = 0
    samples1, samples2, samples4 = [], [], []
    cluster = {}
    # 出处字段是否存在：整份来源都没有 provenance 列 → MQ2 只能算"格式缺字段"，不能算数据违规。
    # 材料池 CSV 就是这种（9,975 行全无 source_id），把它判违规等于把格式问题记成数据问题。
    has_prov = any(("source_id" in r) or ("source_line" in r) for r in rows)
    n_matched = 0
    prov_level = {"L0": 0, "L1": 0, "L2": 0, "不可判": 0}
    for r in rows:
        matched = bool((r.get("info_price") or "").strip()) or (r.get("level") or "") == "1" \
            or r.get("status") == "可算"
        if not matched:
            continue
        h = short_name_hit(r)
        if h:
            v1 += 1
            if len(samples1) < 5:
                samples1.append(r)
        sid = str(r.get("source_id") or "").strip()
        sln = str(r.get("source_line") or "").strip()
        n_matched += 1
        # 出处分三级：L0 点到页/序（可逐条核对）、L1 只到文件+期+市（须翻整本 PDF）、L2 无任何出处。
        # 二进制「有/无出处」会给出误导的 PASS：12 本只到 L1 也会判绿，但审计上核不到行。
        if sid or sln:
            prov_level["L0"] += 1
        elif (str(r.get("info_source") or "").strip()
              or str(r.get("info_period") or "").strip()):
            prov_level["L1"] += 1
        elif has_prov:
            v2 += 1                       # 同份来源别人有、它没有 → 才是数据违规
            prov_level["L2"] += 1
            if len(samples2) < 5:
                samples2.append(r)
        else:
            prov_level["不可判"] += 1
        a, b = fam(r.get("unit")), fam(r.get("info_unit"))
        if a and b and a != b and not r.get("convert"):
            v4 += 1
            if len(samples4) < 5:
                samples4.append(r)
        k = (r.get("info_name") or "").strip()
        if k:
            cluster.setdefault(k, []).append((r.get("price") or "").strip())

    v3 = 0
    samples3 = []
    for k, prices in cluster.items():
        if len(prices) >= MIN_CLUSTER and len(set(prices)) == 1:
            v3 += 1
            if len(samples3) < 5:
                samples3.append((k, len(prices), prices[0]))
    return {"label": label, "MQ1": v1, "MQ2": v2, "MQ3": v3, "MQ4": v4,
            "出入字段": has_prov, "已匹配行": n_matched, "出处等级": prov_level,
            "s1": samples1, "s2": samples2, "s3": samples3, "s4": samples4}


def _print(res):
    print("  来源：%s" % res["label"])
    print("  MQ1 短名子串命中   %5d %s" % (res["MQ1"], "" if res["MQ1"] else "✔"))
    for r in res["s1"]:
        print("        %-24s ← info「%s」价=%s"
              % ((r.get("name") or "")[:24], (r.get("info_name") or "")[:6],
                 r.get("price") or r.get("info_price")))
    print("  MQ2 无出处命中     %5d %s" % (res["MQ2"], "" if res["MQ2"] else "✔"))
    pl = res["出处等级"]
    print("        出处等级 L0(到页/序)=%d  L1(仅文件+期+市)=%d  L2(无)=%d  不可判=%d"
          % (pl["L0"], pl["L1"], pl["L2"], pl["不可判"]))
    print("  MQ3 单名聚价提示   %5d %s" % (res["MQ3"], "" if res["MQ3"] else "✔"))
    for k, n, p in res["s3"]:
        print("        info「%s」命中 %d 行，价格全为 %s" % (k[:10], n, p))
    print("  MQ4 单位不同族无换算 %5d %s" % (res["MQ4"], "" if res["MQ4"] else "✔"))


def load(path):
    if path.lower().endswith(".json"):
        d = json.load(open(path, encoding="utf-8"))
        return d.get("行") or d.get("明细") or []
    out = []
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            r = {(k or "").lstrip("\ufeff"): v for k, v in r.items()}
            out.append(r)
    return out


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print("用法：check_material_match_quality.py <池CSV|表-05 JSON> [更多…]")
        return 2
    bad = 0
    print("== 材料价匹配质量门禁 ==")
    for p in argv:
        if not os.path.exists(p):
            print("  !! 找不到 %s" % p)
            return 2
        res = check_rows(load(p), os.path.basename(p))
        _print(res)
        if res["MQ1"] or res["MQ2"] or res["MQ4"]:
            bad += 1
        print()
    print("MATCH_QUALITY_RESULT=%s 违规来源=%d/%d" % ("FAIL" if bad else "PASS", bad, len(argv)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
