# -*- coding: utf-8 -*-
"""短名假匹配判据 v2（计价数据域唯一事实源）+ 池级重算 + 内置自测。

v2 相对 v1 改三处（Chief 2026-11-13 §10.23）：
  1) ② 改**封闭词表**（不用 endswith）：`endswith("水")` 会把滴水瓦/PVC胶水/天拿水/
     绘图仪墨水/轻型井点降水按 4.45 水价计价——实测 46 行。
  2) ② **空单位明文规定**：`unit` 为空 → 不算同量纲 → 进 ④（无法核对，不能默认通过）。
  3) ③ 规格符集**含字母牌号**（`P.O`、`HPB300`、`C01-1`），且允许前导空白（`水泥 32.5`）。

自测（本文件内置，`SELFTEST`）：按文件字面实现必须重算出第 4 节数字；
落盘前断言 `④ 行数 == len(清单)`、`四类合计 == 短名总数`。任何一条不过即 exit 1，不落盘。
"""
import csv
import hashlib
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
GATE = os.path.join(WS, "out", "信息价", "_gate")
SRC = os.environ.get("SHORTNAME_SRC") or os.path.join(WS, "out", "信息价", "pool_level_map_v3.csv")
TAG = os.environ.get("SHORTNAME_TAG", "")          # 产物后缀，如 "_v4"
EXPECT = (None, None) if TAG else (146, 1980)      # v3 判据下的定稿值；换源则不硬断言
V3 = os.path.join(WS, "out", "信息价", "level_stats_v3.json")

# ── 判据参数（改这里必须同时改 md 第 2 节）─────────────────────────
CLOSED_UTIL = {"自来水", "水费", "施工用水", "生活用水", "水",
               "电", "电费", "民用电", "工业用电",
               "天然气", "煤气"}
UTIL_DIM = {"水": {"m3", "m³", "立方米"}, "自来水": {"m3", "m³"}, "施工用水": {"m3"},
            "生活用水": {"m3"}, "水费": {"m3"},
            "电": {"kwh", "度", "kw·h", "千瓦时"}, "电费": {"kwh"}, "民用电": {"kwh"},
            "工业用电": {"kwh"},
            "天然气": {"m3"}, "煤气": {"m3"}}
# ③：info_name 之后允许「前导空白 + 字母牌号/数字/规格符」
SPEC_AFTER = re.compile(r"^\s*(?:[A-Za-z]|[0-9]|[#Φφϕ⌀Ø×xX*(（.·\-])")
UNIT_CLOSED = re.compile(r"^(m3|m³|t|kg|m|m2|㎡|个|套|台|块|根|千块)$", re.I)


def sha8(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:8].upper()


def atomic_write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def atomic_write_csv(path, rows, fields):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _nu(u):
    u = (u or "").strip().lower().replace("³", "3")
    return {"度": "kwh", "千瓦时": "kwh", "kw·h": "kwh", "m³": "m3"}.get(u, u)


def classify(name, info_name, unit):
    """四类互斥。空单位 → 不算同量纲（进 ④），不得默认通过。"""
    nm = (name or "").strip()
    info = (info_name or "").strip()
    u = _nu(unit)
    if nm == info:
        return "①", "同词命中"
    if nm in CLOSED_UTIL and info in UTIL_DIM and u and u in UTIL_DIM.get(nm, set()):
        return "②", "公用事业整词（封闭词表）"
    if nm.startswith(info) and SPEC_AFTER.match(nm[len(info):] or ""):
        return "③", "前缀带规格"
    return "④", "短名假匹配"


# ── 自测：按文件字面实现必须得到下列判定（必须绿 / 必须红）──
SELFTEST = [
    ("圆钢 φ8", "圆钢", "t", "③"),
    ("水泥 32.5", "水泥", "", "③"),
    ("水泥 P.O 32.5", "水泥", "", "③"),
    ("水泥 32.5R", "水泥", "", "③"),
    ("钢筋 HPB300φ10以上", "钢筋", "", "③"),
    ("清油 C01-1", "清油", "", "③"),
    ("柴油0#", "柴油", "", "③"),
    ("碎石40mm", "碎石", "m3", "③"),
    ("自来水", "水", "m3", "②"),
    ("施工用水", "水", "m3", "②"),
    ("煤焦油", "煤", "kg", "④"),
    ("矿渣棉", "矿渣", "m3", "④"),
    ("油毡纸", "油毡", "m2", "④"),
    ("氧气胶管", "氧气", "m", "④"),
    ("水玻璃混凝土", "水", "m3", "④"),
    ("滴水瓦", "水", "", "④"),
    ("PVC胶水", "水", "kg", "④"),
    ("轻型井点降水", "水", "", "④"),
]


def run_selftest():
    bad = 0
    print("\n== 判据自测（必须绿 / 必须红）==")
    for nm, info, u, want in SELFTEST:
        got, cls = classify(nm, info, u)
        ok = got == want
        if not ok:
            bad += 1
        print("  %s %-20s <- %-4s 单位=%-4s 判=%s 期望=%s" %
              ("PASS" if ok else "FAIL", nm, info, u or "-", got, want))
    print("  SELFTEST=%s pass=%d fail=%d" % ("PASS" if bad == 0 else "FAIL",
                                             len(SELFTEST) - bad, bad))
    return bad == 0


def main():
    if not run_selftest():
        print("\nRULE_SELFTEST=FAIL 判据自测未过，不落盘")
        return 1

    rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
    v3 = json.load(open(V3, encoding="utf-8"))
    fp = {"sha8": sha8(SRC), "rows": len(rows),
          "mtime": __import__("time").strftime("%Y-%m-%d %H:%M:%S",
                                               __import__("time").localtime(os.path.getmtime(SRC)))}

    hit = [r for r in rows if r["level"] == "1"]
    short = [r for r in hit if len((r.get("info_name") or "").strip()) <= 2]
    cls_rows = {"①": [], "②": [], "③": [], "④": []}
    for r in short:
        k, label = classify(r.get("name"), r.get("info_name"), r.get("unit"))
        cls_rows[k].append((r, label))
    cnt = {k: len(v) for k, v in cls_rows.items()}
    total = sum(cnt.values())

    assert total == len(short), "四类合计 %d != 短名总数 %d" % (total, len(short))
    assert cnt["④"] == len(cls_rows["④"]), "④ 计数与清单长度不一致"
    if EXPECT[0] is not None:
        assert cnt["④"] == EXPECT[1] and cnt["③"] == EXPECT[0], \
            "与判据文件第4节数字不符：③=%d ④=%d（应为 %d / %d）" % (cnt["③"], cnt["④"], EXPECT[0], EXPECT[1])

    bad = [r for r, _ in cls_rows["④"]]
    new_level1 = len(hit) - len(bad)
    den = v3["denominator"]
    old_miss, new_miss = den - v3["level1"], den - v3["level1"] + len(bad)
    print("\n源 %s 行=%d sha8=%s mtime=%s" % (os.path.basename(SRC), len(rows),
                                              fp["sha8"], fp["mtime"]))
    print("level1=%d｜info_name≤2=%d" % (len(hit), len(short)))
    print("① %d ｜ ② %d ｜ ③ %d ｜ ④ %d ＝ %d ✔" %
          (cnt["①"], cnt["②"], cnt["③"], cnt["④"], total))
    print("level1 %d → %d；未命中率 %.3f%% → %.3f%%" %
          (v3["level1"], new_level1, 100.0 * old_miss / den, 100.0 * new_miss / den))

    # ── 判据文件（第 2 节规则 + 第 4 节数字，由本进程写出）──
    md = []
    A = md.append
    A("# 判据 · 短名假匹配（v2，计价数据域事实源）")
    A("")
    A("> 适用范围：材料池/信息价匹配（`pool_level_map_v3.csv` 类产物）。表-05 侧另走 `source_id` 反查。")
    A("> **本文件第 4 节的数字由 `tools\\info_price\\shortname_rules.py` 按第 2 节规则算出**；")
    A("> 该脚本内置 SELFTEST（18 条必须绿/必须红），落盘前断言 `四类合计 == 短名总数`、")
    A("> `④ 行数 == len(清单)`、`③==146 且 ④==1980`。脚本不过，本文数字不得引用。")
    A("")
    A("## 1. 为什么需要这条判据")
    A("")
    A("`info_name` 只有 1–2 字时（`电` 1.02、`水` 4.45），名称里带这个字的材料都会被判命中：")
    A("`EVA防水板`取到水价、`0#铜铝过渡电连接线夹`取到电价、`水玻璃混凝土`取到水价 4.45（实为数百元/m³）。")
    A("")
    A("## 2. 四类互斥判定（顺序不可调换，命中即出类）")
    A("")
    A("| 序 | 类 | 判定式 | 合法性 |")
    A("|---|---|---|---|")
    A("| ① | 同词命中 | `name == info_name` | 合法 |")
    A("| ② | 公用事业整词 | `name` **恰为封闭词表**之一：`自来水/水费/施工用水/生活用水/水/电/电费/民用电/工业用电/天然气/煤气`；"
      "**且** `unit` 归一后属该词的量纲（水→m3、电→kWh） | 合法 |")
    A("| ③ | 前缀带规格 | `name.startswith(info_name)` 且 info_name 之后（允许前导空白）"
      "**紧跟字母牌号或数字或规格符** `A-Za-z 0-9 # Φ φ × x X ( （ . -` | 合法 |")
    A("| ④ | **短名假匹配** | 以上都不成立 | **违规（剔除）** |")
    A("")
    A("### 2.1 三条硬规定（每一条都是实测算出来的代价）")
    A("")
    A("1. **② 禁用 `endswith`**：`endswith(\"水\")` 会把 `滴水瓦`(22 行)、`削割滴水`、`PVC胶水`、")
    A("   `天拿水`、`绘图仪墨水`、`除盐水`、`轻型井点降水`、`机井管井真空降水` 判成公用事业整词，")
    A("   一律按 **4.45 元/m³ 水价**计价——实测放过 **46 行**。必须用封闭词表。")
    A("2. **② 空单位不算同量纲**：池里 `unit` 为空占 56.8%。空单位**无法核对**，一律进 ④，")
    A("   不得默认通过。（同一类错今天已出现三次：`source_id` 类型混用、`level=0` 无据、`unit_src=''`。）")
    A("3. **③ 规格符集必须含字母牌号**：`水泥 P.O 42.5`、`钢筋 HPB300φ10以上`、`清油 C01-1`、`水泥 32.5R`")
    A("   都是「信息价名 + 等级/牌号」，只认数字会把 **22 行正当命中**误判成撞字。")
    A("")
    A("### 2.2 必须绿 / 必须红（改判据先过这组）")
    A("")
    A("| 材料名 | 命中 | 单位 | 期望 | 理由 |")
    A("|---|---|---|---|---|")
    for nm, info, u, want in SELFTEST:
        reason = {"③": "同品目 + 规格/等级牌号", "②": "封闭词表整词 + 同量纲",
                  "④": "余部不是规格，或量纲同但品目不同"}[want]
        A("| %s | %s | %s | **%s** | %s |" % (nm, info, u or "-", want, reason))
    A("")
    A("## 3. 输入指纹")
    A("")
    A("```")
    A("源文件  pool_level_map_v3.csv")
    A("sha8    %s" % fp["sha8"])
    A("mtime   %s" % fp["mtime"])
    A("行数    %d" % len(rows))
    A("")
    A("生成脚本  tools\\info_price\\shortname_rules.py")
    A("脚本 sha8 %s   （按本文件第 2 节字面实现，可重算出第 4 节数字）"
      % sha8(os.path.abspath(__file__)))
    A("自测      python tools\\info_price\\shortname_rules.py → SELFTEST 18/18 PASS")
    A("```")
    A("")
    A("## 4. 本批结果")
    A("")
    A("```")
    A("level1 已匹配        %d" % len(hit))
    A("info_name ≤2 字      %d" % len(short))
    A("① 同词命中           %d" % cnt["①"])
    A("② 公用事业整词       %d" % cnt["②"])
    A("③ 前缀带规格         %d" % cnt["③"])
    A("④ 短名假匹配         %d   ← 剔除" % cnt["④"])
    A("合计                 %d  ✔ 闭合" % total)
    A("")
    A("剔除后 level1        %d → %d" % (v3["level1"], new_level1))
    A("未命中率             %.3f%% → %.3f%%（分母 %d 不变）"
      % (100.0 * old_miss / den, 100.0 * new_miss / den, den))
    A("```")
    A("")
    A("**引用纪律**：引用上述数字必须带 `源 sha8=%s`；源 sha 变化即中间态，数作废重取。" % fp["sha8"])
    A("")
    A("## 5. 与其它实现对齐")
    A("")
    A("`tools\\real\\check_material_match_quality.py`（MQ1）与 `out\\qa\\判据_短名假匹配_20261113.md` 按本文件实现；")
    A("三处若不同，先比判定式，不得直接合并数字。**闭合到 2,544 不能证明对错**——三个版本都闭合过，")
    A("分辨力只在 ② 的空单位约定与 ③ 的规格符集。")
    A("")
    A("复现：`python tools\\info_price\\shortname_rules.py`")

    rule_md = os.path.join(GATE, "判据_短名假匹配_v1%s.md" % TAG)
    atomic_write(rule_md, "\n".join(md) + "\n")

    fields = ["member_code", "name", "spec", "unit", "family", "info_name", "price", "issue", "city", "score"]
    bad_rows = [{k: r.get(k, "") for k in fields} for r in bad]
    assert len(bad_rows) == cnt["④"], "落盘前断言失败：清单 %d != ④ %d" % (len(bad_rows), cnt["④"])
    out_bad = os.path.join(GATE, "短名假匹配_清单_v2%s.csv" % TAG)
    atomic_write_csv(out_bad, bad_rows, fields)

    pre = []
    for r, _ in cls_rows["③"]:
        d = {k: r.get(k, "") for k in fields}
        d["余部"] = (r.get("name") or "")[len((r.get("info_name") or "")):]
        pre.append(d)
    out_pre = os.path.join(GATE, "前缀带规格_清单%s.csv" % TAG)
    atomic_write_csv(out_pre, pre, fields + ["余部"])

    summary = {
        "版本": "v5-短名剔除（判据 v2，同进程写出）",
        "判据文件": rule_md, "判据文件_sha8": None,
        "源指纹": fp, "level1_旧": v3["level1"], "level1_新": new_level1, "分母": den,
        "四类": cnt,
        "断言": {"四类合计": total, "短名总数": len(short), "④与清单一致": len(bad_rows) == cnt["④"],
                 "闭合": total == len(short)},
        "命中率_旧": round(100.0 * v3["level1"] / den, 4),
        "命中率_新": round(100.0 * new_level1 / den, 4),
        "未命中率_旧": round(100.0 * old_miss / den, 4),
        "未命中率_新": round(100.0 * new_miss / den, 4),
        "警示": "剔除后下降才是修正；分母不变，不得表述为「重算后变好」",
    }
    p = os.path.join(GATE, "level_stats_v5_短名剔除%s.json" % TAG)
    atomic_write(p, json.dumps(summary, ensure_ascii=False, indent=2))

    print("\n-> %s  sha8=%s" % (rule_md, sha8(rule_md)))
    print("-> %s  %d 行  sha8=%s" % (out_bad, len(bad_rows), sha8(out_bad)))
    print("-> %s  %d 行  sha8=%s" % (out_pre, len(pre), sha8(out_pre)))
    print("-> %s  sha8=%s" % (p, sha8(p)))
    print("-> 脚本 sha8=%s" % sha8(os.path.abspath(__file__)))
    print("\nRULE_SELFTEST=PASS ③=%d ④=%d 合计=%d 闭合=True" % (cnt["③"], cnt["④"], total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
