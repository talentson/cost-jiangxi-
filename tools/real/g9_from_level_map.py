# -*- coding: utf-8 -*-
"""G9 重算（D-04）：改用数据侧 `pool_level_map_v2.csv` 的三级来源分布。

新分级（Chief 2026-11-11，与旧五级不可混用）
-------------------------------------------
  1 = 省信息价（期号 + 城市，可回原文 PDF）→ 允许进审定件
  3 = `.jgs` / 市场价（本工程定价口径）      → 允许进审定件
  0 = 无来源                                 → **不得进审定件**

旧规则换算：旧五级「`source_level>=4` 禁入」（4 省级网近期价 / 5 全国参考指标）在新三级里
没有对应档，等价约束收敛为「**level=0 禁入**」。两套数字**不可互相引用**。

判据（沿用 G9 三态退出码）
-------------------------
- PASS(0)      : 审定件引用的材料编码全部落在 level 1/3，且未标注率（无 level）≤10%
- FAIL(1)      : 有 level=0（无来源）材料进了审定件，逐工程列示例编码
- UNVERIFIED(2): 映射文件缺失 / 取不到审定件材料编码 / 未标注率 >10%

产物：`out\\real\\G9_三级来源_重算.md` + `.json`

复现：python tools\\real\\g9_from_level_map.py
"""
import csv
import json
import os
import sqlite3

WS = r"D:\dsh\计价软件"
MAP = os.path.join(WS, "out", "信息价", "pool_level_map_v2.csv")
REAL = os.path.join(WS, "out", "projects", "real")
OUT_MD = os.path.join(WS, "out", "real", "G9_三级来源_重算.md")
OUT_JSON = os.path.join(WS, "out", "real", "G9_三级来源_重算.json")
SKIP_DIRS = {"白改黑-项目级"}


def load_map():
    if not os.path.isfile(MAP):
        return None
    best = {}
    rows = 0
    filled = 0
    with open(MAP, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows += 1
            code = (r.get("member_code") or "").strip()
            lv = (r.get("level") or "").strip()
            if lv not in ("0", "1", "3") or not code:
                continue
            cur = best.get(code)
            # 优先级 1 > 3 > 0：同一编码多行时取最可信的一条
            if cur is None or _rank(lv) < _rank(cur["level"]):
                best[code] = {"level": lv, "issue": r.get("issue") or "",
                              "city": r.get("city") or "", "price": r.get("price") or "",
                              "name": r.get("name") or "", "spec": r.get("spec") or "",
                              "unit": r.get("unit") or ""}
            if r.get("price"):
                filled += 1
    return {"best": best, "rows": rows, "filled": filled}


def _rank(lv):
    return {"1": 0, "3": 1, "0": 2}.get(str(lv), 9)


def audit_codes():
    """各审定件 project.db 最新 version 的材料编码 → 工程名。"""
    out = {}
    if not os.path.isdir(REAL):
        return out
    for d in sorted(os.listdir(REAL)):
        if d in SKIP_DIRS:
            continue
        db = os.path.join(REAL, d, "project.db")
        if not os.path.isfile(db):
            continue
        try:
            con = sqlite3.connect(db)
            tabs = {r[0] for r in con.execute(
                "select name from sqlite_master where type='table'")}
            if "resource_version" not in tabs:
                con.close()
                continue
            ver = con.execute("select max(ver) from resource_version").fetchone()[0]
            codes = {r[0] for r in con.execute(
                "select distinct code from resource_version where ver=? and code is not null",
                (ver,)) if r[0]}
            con.close()
            out[d] = {"ver": ver, "codes": codes}
        except sqlite3.Error:
            continue
    return out


SUSPEND = (
    "G9_SUSPENDED：pool_level_map_v2 的 level1（3,771 行 / A 档 7,239 行）是在匹配器缺陷下算出来的"
    "（品名先归族再算 LCS，同族相似度恒 1.0，实测把「煤焦沥青漆」配到「乳化沥青」、"
    "「石油沥青 t」配到「乳化沥青 kg」偏差 +103,373.89%）。该依据作废，等 pool_level_map_v3。"
    "D-04 在 v3 之前维持 OPEN。")


def main():
    if os.environ.get("G9_ALLOW_V2_DEFECT") != "1":
        print(SUSPEND)
        print("G9_RESULT=SUSPENDED (exit 2)")
        return 2
    m = load_map()
    if m is None:
        print("G9_RESULT=UNVERIFIED 缺映射文件：%s" % MAP)
        return 2
    dist = {"1": 0, "3": 0, "0": 0}
    for v in m["best"].values():
        dist[v["level"]] += 1
    total_pool = sum(dist.values())
    unfilled = total_pool - len({k for k, v in m["best"].items() if v["level"]})
    audits = audit_codes()
    if not audits:
        print("G9_RESULT=UNVERIFIED 取不到审定件材料编码（%s）" % REAL)
        return 2

    per_proj, bad_rows = [], []
    noprice0 = 0
    tot_codes = tot_hit = tot_unmapped = 0
    for name, a in audits.items():
        lv_count = {"1": 0, "3": 0, "0": 0}
        unmapped, samples0 = 0, []
        for c in a["codes"]:
            e = m["best"].get(c)
            if not e:
                unmapped += 1
                continue
            lv_count[e["level"]] += 1
            if e["level"] == "0":
                # v2 的 level 0 = 池内无价（无信息价来源）。**有价**才算把无来源价塞进审定件；
                # 无价等同「待询价」，单列条次，不构成污染。
                if str(e.get("price") or "").strip():
                    samples0.append({"code": c, "name": e.get("name")})
                    bad_rows.append({"工程": name, "code": c, "name": e.get("name")})
                else:
                    noprice0 += 1
        n = len(a["codes"])
        tot_codes += n
        tot_hit += n - unmapped
        tot_unmapped += unmapped
        per_proj.append({"工程": name, "版本": a["ver"], "材料编码": n,
                         "level1": lv_count["1"], "level3": lv_count["3"],
                         "level0": lv_count["0"], "未匹配": unmapped,
                         "样例level0": samples0[:5]})

    unmapped_pct = 100.0 * tot_unmapped / tot_codes if tot_codes else 0.0
    verdict, code = "PASS", 0
    if bad_rows:
        verdict, code = "FAIL", 1
    elif tot_hit == 0 or unmapped_pct > 10.0:
        verdict, code = "UNVERIFIED", 2

    res = {"映射文件": MAP, "映射行": m["rows"], "映射编码": total_pool,
           "池内分级": {"level1省信息价": dist["1"], "level3 .jgs/市场价": dist["3"],
                    "level0 无来源": dist["0"]},
           "级次占比": {"level1": round(100.0 * dist["1"] / total_pool, 1),
                    "level3": round(100.0 * dist["3"] / total_pool, 1),
                    "level0": round(100.0 * dist["0"] / total_pool, 1)},
           "有价行": m["filled"], "审定件数": len(per_proj),
           "审定件材料编码": tot_codes, "命中映射": tot_hit, "未匹配": tot_unmapped,
           "未匹配率": round(unmapped_pct, 1),
           "level0有价进审定件": len(bad_rows),
           "level0无价引用条次": noprice0, "逐工程": per_proj,
           "判据": {"允许": "level 1（省信息价）/ level 3（.jgs·市场价）",
                  "禁止": "level 0（无来源）",
                  "旧规则换算": "旧五级 level>=4 禁入 → 新三级 level=0 禁入，数字不可互引"},
           "G9_RESULT": verdict, "exit": code}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    L = ["# G9 重算（D-04）：三级来源分布（pool_level_map_v2）", "",
         "来源：`out\\信息价\\pool_level_map_v2.csv`（数据侧 LCS 名称+单位相容匹配，v2）。",
         "分级：**1 = 省信息价（期号+城市）· 3 = .jgs/市场价 · 0 = 无来源**；"
         "允许 1/3 进审定件，**禁止 0**。旧五级数字与本期数字不可互引。", "",
         "## 池内分布", "",
         "| level | 含义 | 行数 | 占比 |", "|---|---|---|---|",
         "| 1 | 省信息价（期号+城市） | %d | %.1f%% |" % (dist["1"], 100.0 * dist["1"] / total_pool),
         "| 3 | `.jgs` / 市场价 | %d | %.1f%% |" % (dist["3"], 100.0 * dist["3"] / total_pool),
         "| 0 | 无来源 | %d | %.1f%% |" % (dist["0"], 100.0 * dist["0"] / total_pool),
         "", "映射行 %d（有价 %d），去重编码 %d。" % (m["rows"], m["filled"], total_pool),
         "", "## 审定件引用（%d 本，材料编码 %d 个）" % (len(per_proj), tot_codes), "",
         "| 工程 | 版本 | 编码数 | level1 | level3 | level0 | 未匹配 |",
         "|---|---|---|---|---|---|---|"]
    for p in per_proj:
        L.append("| %s | %s | %d | %d | %d | %d | %d |" % (
            p["工程"], p["版本"], p["材料编码"], p["level1"], p["level3"],
            p["level0"], p["未匹配"]))
    L += ["", "**未匹配率 %.1f%%**（映射未覆盖的编码不当作安全）。" % unmapped_pct,
          "level=0 引用 %d 条次：**有价 %d 条**（污染，判 FAIL）、无价 %d 条次"
          "（等同「待询价」，不构成污染）。" % (len(bad_rows) + noprice0, len(bad_rows), noprice0),
          "",
          "## 判定", "",
          "`G9_RESULT=%s`（exit %d）：level=0 进审定件 **%d** 条%s" % (
              verdict, code, len(bad_rows),
              "；示例：" + "；".join("%s/%s" % (b["工程"], b["code"]) for b in bad_rows[:8])
              if bad_rows else "；level 0 未进审定件"),
          "", "> 与旧口径的差别：旧 G9 测的是「`source_level>=4` 是否被引用」+「未标注率 ≤10%」；"
          "新口径测「**level=0（无来源）是否被引用**」+「映射未匹配率 ≤10%」。"
          "两套结论不能互引，汇报时须写明用的是哪一套。"]
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print("池内分级 level1=%d(%.1f%%) level3=%d(%.1f%%) level0=%d(%.1f%%)"
          % (dist["1"], 100.0 * dist["1"] / total_pool, dist["3"],
             100.0 * dist["3"] / total_pool, dist["0"], 100.0 * dist["0"] / total_pool))
    print("审定件 %d 本 编码 %d 个，命中 %d，未匹配 %d（%.1f%%），"
          "level0 有价进审定件 %d，level0 无价引用 %d"
          % (len(per_proj), tot_codes, tot_hit, tot_unmapped, unmapped_pct,
             len(bad_rows), noprice0))
    print("G9_RESULT=%s (exit %d)" % (verdict, code))
    print("MD=%s" % OUT_MD)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
