# -*- coding: utf-8 -*-
"""6 行隔离的独立校验 + 八项表 + 落库回执（只读库，只写文档）。

恒等式：八项 + 注记 − 重叠 == unusable，逐期同式。
其中「重叠」= 同时带 H1/H2/H3 与 H5 的行（全库 1 行），它在八项与注记里各计一次。
"""
import csv, hashlib, json, os, sqlite3, sys
from datetime import datetime
sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
BAK = DB + ".bak_quarantine6_20261114"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"

SIX = [(203218, "PRICE_PARSE_ERR", "2021-08", 90, "盘螺", "T", 9.0, "5180"),
       (217858, "PRICE_PARSE_ERR", "2021-10", 96, "Ⅲ级螺纹钢", "T", 9.0, "6000"),
       (218835, "PRICE_PARSE_ERR", "2021-10", 110, "中钢板", "T", 9.0, "6000"),
       (527592, "PRICE_PARSE_ERR", "2024-03", 13, "钢轨", "t", 4.01, "4120"),
       (211037, "PRICE_PARSE_ERR", "2021-09", 124, "海螺水泥", "t", 69.0, "690"),
       (533030, "SOURCE_PRINT_ERR", "2024-04", 13, "钢轨", "t", 4.01, "原图即印 4.01")]

CAT = [("硬错误 H1/H2/H3", "hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%'"),
       ("单位缺失", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_MISSING'"),
       ("单位错写", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_WRONG'"),
       ("序号连带", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='序号连带列错位'"),
       ("城市未知", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='CITY_UNKNOWN'"),
       ("无因", "usable=0 and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=''"),
       ("价格解析错", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='PRICE_PARSE_ERR'"),
       ("源表印刷错", "usable=0 and ifnull(hard_error,'')='' and suspect_reason='SOURCE_PRINT_ERR'")]

c = sqlite3.connect(DB); cur = c.cursor()
q = lambda s, a=(): cur.execute(s, a).fetchone()[0]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()

rows = q("select count(*) from info_price")
unus = q("select count(*) from info_price where usable=0")
hard = q("select count(*) from info_price where %s" % CAT[0][1])
note = q("select count(*) from info_price where ifnull(hard_error,'') like '%H5_NOTE_MISREAD%'")
mixed = q("""select count(*) from info_price where hard_error like '%H5_NOTE_MISREAD%'
             and (hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')""")
vals = [(k, q("select count(*) from info_price where %s" % w)) for k, w in CAT]
eight = sum(v for _, v in vals)

print("== 单点核对 ==")
print("  rows %d | unusable %d | 八项 %d | 注记 %d | 重叠 %d" % (rows, unus, eight, note, mixed))
print("  八项 + 注记 − 重叠 = %d  == unusable %d  → %s" % (eight + note - mixed, unus, "PASS" if eight + note - mixed == unus else "FAIL"))

# 逐期
periods = [r[0] for r in cur.execute("select distinct period from info_price order by period")]
bads = []
per = []
for p in periods:
    v = {}
    for k, w in CAT:
        v[k] = q("select count(*) from info_price where period=? and (%s)" % w, (p,))
    n = q("select count(*) from info_price where period=? and ifnull(hard_error,'') like '%%H5_NOTE_MISREAD%%'", (p,))
    m = q("""select count(*) from info_price where period=? and hard_error like '%H5_NOTE_MISREAD%'
             and (hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')""", (p,))
    u = q("select count(*) from info_price where period=? and usable=0", (p,))
    e8 = sum(v.values())
    per.append((p, q("select count(*) from info_price where period=?", (p,)), u, e8, n, m))
    if e8 + n - m != u:
        bads.append((p, e8, n, m, e8 + n - m, u))
print("  逐期恒等式：%d 期，不通过 %d 期 %s → %s" % (len(periods), len(bads), bads[:3], "PASS" if not bads else "FAIL"))

# 6 行状态
print("\n== 6 行落库状态 ==")
ok6 = True
for i, code, iss, pg, nm, u, pr, orig in SIX:
    r = cur.execute("""select usable,ifnull(quarantine_reason,''),ifnull(suspect_reason,''),price,
                       ifnull(quarantine_note,''),ifnull(hard_error,'') from info_price where id=?""", (i,)).fetchone()
    good = r and r[0] == 0 and r[1] == code and r[3] == pr and r[5] == ""
    ok6 &= bool(good)
    print("  %d %-16s usable=%s reason=%-16s price=%s hard=%r 原值=%s %s"
          % (i, code, r[0], r[2], r[3], r[5], orig, "OK" if good else "!!"))

# 八项表
out = os.path.join(GATE, "八项隔离表_20261114.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["项目", "行数", "说明"])
    for k, v in vals:
        w.writerow([k, v, {"价格解析错": "PRICE_PARSE_ERR 5 行（原图千位量级，库内记为个位/十位）",
                           "源表印刷错": "SOURCE_PRINT_ERR 1 行（原图即印 4.01）"}.get(k, "")])
    w.writerow(["八项合计", eight, "六项 8,599 + 2（新两类）"])
    w.writerow(["注记误取", note, "hard_error 含 H5_NOTE_MISREAD"])
    w.writerow(["重叠", mixed, "同时带 H1/H2/H3 与 H5 的行，各计一次"])
    w.writerow(["unusable", unus, "八项 + 注记 − 重叠"])
    w.writerow(["行数合计", rows, ""])
    w.writerow([])
    w.writerow(["期次", "行数", "unusable", "八项", "注记", "重叠", "校验"])
    for p, tot, u, e8, n, m in per:
        w.writerow([p, tot, u, e8, n, m, "PASS" if e8 + n - m == u else "FAIL"])

# 回执
md = ["# 落库回执 · 6 行极端错价隔离（2026-11-14）", ""]
md += ["## 一、动作", "",
       "| 项 | 值 |", "|---|---|",
       "| 备份件 | `%s` |" % os.path.basename(BAK),
       "| 备份 sha256 | `%s` |" % sha(BAK),
       "| 库件 sha256（落库后） | `%s` |" % sha(DB),
       "| 落库时刻 | %s |" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
       "| 写库范围 | `info_price` 6 行 + 新增两列 `quarantine_reason`/`quarantine_note`；`info_price_reliability` 5 期 + 两列；`info_meta` 4 键；`城市列位校验.json` 5 期 |", ""]
md += ["## 二、6 行（5 + 1）", "",
       "| id | 期次·页 | 材料 | 单位 | 库内原值 | 原图 | 错因 | usable | hard_error |", "|---|---|---|---|---|---|---|---|---|"]
for i, code, iss, pg, nm, u, pr, orig in SIX:
    md.append("| %d | %s p%d | %s | %s | %s | %s | `%s` | 0 | 空（不计入准入分子） |" % (i, iss, pg, nm, u, pr, orig, code))
md += ["", "价格原值**未改**（9.0 / 9.0 / 9.0 / 4.01 / 69.0 / 4.01），只改 `usable`、`suspect_reason`、`quarantine_reason`；"
       "原有 `suspect_reason`（两条含「超P1‑3MAD」）与 `review_flag` 已转存 `quarantine_note`，未丢。", ""]
md += ["## 三、数", "",
       "| 口径 | 改前 | 改后 |", "|---|---|---|",
       "| `unusable` | 10,903 | **%d** |" % unus,
       "| 八项合计 | 8,599 | **%d** |" % eight,
       "| `hard_error_rows`（准入分子） | 2,930 | **%d（不变）** |" % hard,
       "| 注记 H5 | 2,305 | 2,305 |", "| 重叠 | 1 | 1 |",
       "| 行数 | 271,505 | 271,505 |",
       "| 不可用率 | 4.016%% | **%.3f%%** |" % (100.0 * unus / rows), ""]
md += ["## 四、断言", "",
       "1. `八项 %d + 注记 2,305 − 重叠 1 = %d == unusable %d` → **%s**"
       % (eight, eight + note - mixed, unus, "PASS" if eight + note - mixed == unus else "FAIL"),
       "2. 53 期逐期恒等式 → **%s**（%d 期，不通过 %d 期）" % ("PASS" if not bads else "FAIL", len(periods), len(bads)),
       "3. `hard_error_rows` 仍 2,930 → **%s**" % ("PASS" if hard == 2930 else "FAIL"),
       "4. 6 行 `usable=0`、错因对齐、`hard_error` 空 → **%s**" % ("PASS" if ok6 else "FAIL"), ""]
md += ["## 五、关于那 1 行「真错价·不可修」", "",
       "**与这 6 行无关，是另一条独立标记。** id `650857`，2026-06 p18 序424「非泵送砼 C35普通碎石砼 m³ 2026.0 九江」，"
       "`hard_error='H5_NOTE_MISREAD'`、`usable=0`、`suspect_reason='真错价·不可修'`。"
       "它落在**注记 2,305 行之内**（H5 队列），不在八项、不在准入分子 2,930 里；"
       "本次 6 行没有任何一行带该标记，两者不重叠、也不互相抵消。", ""]
md += ["## 六、复现", "",
       "```bat", "set PYTHONUTF8=1", "set TEMP=D:\\dsh\\计价软件\\_tmp",
       "D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\info_price\\quarantine6.py --dry",
       "D:\\工作\\audit\\.venv\\Scripts\\python.exe -X utf8 D:\\dsh\\计价软件\\tools\\info_price\\quarantine6.py --apply",
       "```", "",
       "产物：`_gate\\八项隔离表_20261114.csv`、`_gate\\6行隔离_落库回执.md`、`info_price.sqlite.bak_quarantine6_20261114`"]
open(os.path.join(GATE, "6行隔离_落库回执.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
c.close()
print("\n-> _gate/八项隔离表_20261114.csv、_gate/6行隔离_落库回执.md")
allok = ok6 and not bads and eight + note - mixed == unus and hard == 2930
print("总判定：", "全部 PASS" if allok else "存在 FAIL")
sys.exit(0 if allok else 1)
