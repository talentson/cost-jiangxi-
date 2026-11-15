# -*- coding: utf-8 -*-
"""6 行极端错价落库隔离（唯一一次写 info_price.sqlite）。

用法：
  python quarantine6.py --dry     # 只算不写
  python quarantine6.py --apply   # 备份 → 改 6 行 → 刷新 meta/reliability → 断言

口径：
  八项 = 硬错误 + 单位缺失 + 单位错写 + 序号连带 + 城市未知 + 无因 + 价格解析错 + 源表印刷错
  unusable = 八项 + 注记 2,305 − 重叠 1
  hard_error_rows 仍 2,930（6 行不写 hard_error 字段）
"""
import hashlib, json, os, shutil, sqlite3, sys
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
BAK = DB + ".bak_quarantine6_20261114"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
JSONP = r"D:\dsh\计价软件\out\信息价\城市列位校验.json"

ROWS = [
    (203218, "PRICE_PARSE_ERR", "价格小数点后少一位；原图 5180（千位量级）"),
    (217858, "PRICE_PARSE_ERR", "价格小数点后少一位；原图 6000"),
    (218835, "PRICE_PARSE_ERR", "价格小数点后少一位；原图 6000"),
    (527592, "PRICE_PARSE_ERR", "该列量级 4120，本条记 4.01"),
    (211037, "PRICE_PARSE_ERR", "价格小数点后少一位；原图 690"),
    (533030, "SOURCE_PRINT_ERR", "原图即印 4.01，源表印刷错误，非解析错误"),
]
APPLY = "--apply" in sys.argv


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def counts(cur):
    def q(s, a=()):
        return cur.execute(s, a).fetchone()[0]
    c = {}
    c["rows"] = q("select count(*) from info_price")
    c["unusable"] = q("select count(*) from info_price where usable=0")
    c["hard"] = q("""select count(*) from info_price where hard_error like '%H1%'
                     or hard_error like '%H2%' or hard_error like '%H3%'""")
    c["note"] = q("select count(*) from info_price where ifnull(hard_error,'') like '%H5_NOTE_MISREAD%'")
    c["mixed"] = q("select count(*) from info_price where hard_error like '%H5_NOTE_MISREAD%' "
                   "and (hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')")
    for k, v in (("unit_missing", "UNIT_MISSING"), ("unit_wrong", "UNIT_WRONG"),
                 ("seq_shift", "序号连带列错位"), ("city_unknown", "CITY_UNKNOWN"),
                 ("no_reason", ""), ("price_parse", "PRICE_PARSE_ERR"), ("source_print", "SOURCE_PRINT_ERR")):
        c[k] = q("""select count(*) from info_price where usable=0
                    and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')=?""", (v,))
    return c


def eight(c):
    return (c["hard"] + c["unit_missing"] + c["unit_wrong"] + c["seq_shift"] +
            c["city_unknown"] + c["no_reason"] + c["price_parse"] + c["source_print"])


con = sqlite3.connect(DB)
cur = con.cursor()

print("== 改前 ==")
before = counts(cur)
print("  ", before)
print("  八项合计 = %d；八项+注记−重叠 = %d（unusable %d）"
      % (eight(before), eight(before) + before["note"] - before["mixed"], before["unusable"]))

print("\n== 目标 6 行 ==")
old = {}
for i, code, note in ROWS:
    r = cur.execute("""select id,issue,page,seq,name,unit,price,city,price_scope,usable,
                       ifnull(hard_error,''),ifnull(suspect_reason,''),ifnull(review_flag,'')
                       from info_price where id=?""", (i,)).fetchone()
    if not r:
        print("  缺失！", i); continue
    old[i] = r
    print("  %d %s p%s 序%s %s %s价%s %s usable=%d hard=%r reason=%r"
          % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[9], r[10], r[11]))

if not APPLY:
    print("\n[dry] 未做任何写入。加 --apply 执行。")
    con.close(); sys.exit(0)

# ---- 1. 备份 ----
print("\n== 1. 备份 ==")
if os.path.exists(BAK):
    print("  备份已存在，拒绝覆盖：", BAK); con.close(); sys.exit(2)
shutil.copy2(DB, BAK)
h_src, h_bak = sha256(DB), sha256(BAK)
print("  源 %s\n  备份 %s\n  一致: %s" % (h_src[:16], h_bak[:16], h_src == h_bak))
assert h_src == h_bak, "备份校验失败"

# ---- 2. 补列 ----
cols = [r[1] for r in cur.execute("pragma table_info(info_price)")]
for c, ddl in (("quarantine_reason", "text"), ("quarantine_note", "text")):
    if c not in cols:
        cur.execute("alter table info_price add column %s %s" % (c, ddl))
        print("  + info_price.%s" % c)
rcols = [r[1] for r in cur.execute("pragma table_info(info_price_reliability)")]
for c in ("price_parse_err_rows", "source_print_err_rows"):
    if c not in rcols:
        cur.execute("alter table info_price_reliability add column %s int default 0" % c)
        print("  + info_price_reliability.%s" % c)

# ---- 3. 改 6 行 ----
print("\n== 2. 隔离 6 行 ==")
for i, code, note in ROWS:
    r = old[i]
    # 原 suspect_reason / review_flag 存进 quarantine_note，留痕不丢
    prev = "；".join(x for x in (r[11] and ("原 suspect_reason=" + r[11]), r[12] and ("原 review_flag=" + r[12])) if x)
    cur.execute("""update info_price set usable=0, quarantine_reason=?, quarantine_note=?,
                   suspect_reason=? where id=?""",
                (code, (prev + "；" if prev else "") + note, code, i))
    print("  %d → %s（price 保留 %s）" % (i, code, r[6]))

# ---- 4. 刷新 reliability（受影响 5 期）+ y 全期八项列 ----
print("\n== 3. 刷新 info_price_reliability ==")
periods = [x[0] for x in cur.execute("select distinct period from info_price order by period")]
for p in periods:
    tot = cur.execute("select count(*) from info_price where period=?", (p,)).fetchone()[0]
    u0 = cur.execute("select count(*) from info_price where period=? and usable=0", (p,)).fetchone()[0]
    pp = cur.execute("""select count(*) from info_price where period=? and usable=0
                        and ifnull(hard_error,'')='' and suspect_reason='PRICE_PARSE_ERR'""", (p,)).fetchone()[0]
    sp = cur.execute("""select count(*) from info_price where period=? and usable=0
                        and ifnull(hard_error,'')='' and suspect_reason='SOURCE_PRINT_ERR'""", (p,)).fetchone()[0]
    cur.execute("""update info_price_reliability set unusable=?, unusable_pct=?,
                   price_parse_err_rows=?, source_print_err_rows=? where period=?""",
                (u0, round(100.0 * u0 / tot, 3), pp, sp, p))

# ---- 5. meta ----
after = counts(cur)
e = eight(after)
meta = {
    "quarantined_rows": ("unusable %d 行（%.3f%%）= 八项 %d + 注记误取 %d − 重叠 %d；八项 = 硬错误 %d + 单位缺失 %d + 单位错写 %d + "
                         "序号连带 %d + 城市未知 %d + 无因 %d + 价格解析错 %d + 源表印刷错 %d"
                         % (after["unusable"], 100.0 * after["unusable"] / after["rows"], e, after["note"], after["mixed"],
                            after["hard"], after["unit_missing"], after["unit_wrong"], after["seq_shift"],
                            after["city_unknown"], after["no_reason"], after["price_parse"], after["source_print"])),
    "hard_error_rows": ("准入分子 %d（H1/H2/H3）；`hard_error` 字段非空 %d = %d + %d − %d，%d 不是准入分子；"
                        "另 6 行价格类隔离（PRICE_PARSE_ERR 5 / SOURCE_PRINT_ERR 1）不写 hard_error，不计入分子；未处置硬错误 0"
                        % (after["hard"], after["hard"] + after["note"] - after["mixed"], after["hard"],
                           after["note"], after["mixed"], after["hard"] + after["note"] - after["mixed"])),
    "usable_rule": ("usable=0 仅限：核心硬错误（H1/H2/H3）/ 城市UNKNOWN / 引用占位REF_OTHER_TABLE / "
                    "价格类隔离（PRICE_PARSE_ERR、SOURCE_PRINT_ERR，2026-11-14 用户拍板 6 行）；"
                    "序号BAD、分布离群、单位已推断均保留 usable=1"),
    "quarantine6_20261114": ("6 行极端错价隔离：PRICE_PARSE_ERR = 203218(2021-08 p90 盘螺 9.0/原图5180)、"
                             "217858(2021-10 p96 螺纹钢 9.0/6000)、218835(2021-10 p110 中钢板 9.0/6000)、"
                             "527592(2024-03 p13 钢轨 4.01/该列4120)、211037(2021-09 p124 海螺水泥 69.0/690)；"
                             "SOURCE_PRINT_ERR = 533030(2024-04 p13 钢轨 4.01，原图即印 4.01，源表印刷错)。"
                             "价格原值全部保留未改；备份 info_price.sqlite.bak_quarantine6_20261114"),
}
for k, v in meta.items():
    cur.execute("insert or replace into info_meta(key,value) values(?,?)", (k, v))
con.commit()

# ---- 6. 断言 ----
print("\n== 4. 断言 ==")
ok = True
a1 = (e + after["note"] - after["mixed"] == after["unusable"])
print("  ① 八项 %d + 注记 %d − 重叠 %d = %d == unusable %d → %s"
      % (e, after["note"], after["mixed"], e + after["note"] - after["mixed"], after["unusable"], "PASS" if a1 else "FAIL"))
ok &= a1

print("  ② 逐期恒等式：")
bad = []
for p in periods:
    g = cur.execute("""select
        sum(case when hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%' then 1 else 0 end),
        sum(case when ifnull(hard_error,'') like '%H5_NOTE_MISREAD%' then 1 else 0 end),
        sum(case when hard_error like '%H5_NOTE_MISREAD%' and (hard_error like '%H1%' or hard_error like '%H2%'
                 or hard_error like '%H3%') then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_MISSING' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='UNIT_WRONG' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='序号连带列错位' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='CITY_UNKNOWN' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and ifnull(suspect_reason,'')='' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='PRICE_PARSE_ERR' then 1 else 0 end),
        sum(case when usable=0 and ifnull(hard_error,'')='' and suspect_reason='SOURCE_PRINT_ERR' then 1 else 0 end),
        sum(case when usable=0 then 1 else 0 end)
        from info_price where period=?""", (p,)).fetchone()
    lhs = sum(g[:10]) - g[2]
    if lhs != g[10]:
        bad.append((p, lhs, g[10]))
print("     %d 期，不通过 %d 期 %s → %s" % (len(periods), len(bad), bad[:3], "PASS" if not bad else "FAIL"))
ok &= not bad

a3 = (after["hard"] == before["hard"] == 2930)
print("  ③ hard_error 分子 %d → %d（应保持 2,930）→ %s" % (before["hard"], after["hard"], "PASS" if a3 else "FAIL"))
ok &= a3
a4 = (after["rows"] == 271505 and after["unusable"] == 10909)
print("  ④ rows %d（应 271,505）、unusable %d（应 10,909）→ %s"
      % (after["rows"], after["unusable"], "PASS" if a4 else "FAIL"))
ok &= a4

# ---- 7. 城市列位校验.json ----
print("\n== 5. 更新 城市列位校验.json ==")
j = json.load(open(JSONP, encoding="utf-8"))
affected = {r[1] if False else None for r in []}
affected = set()
for i, code, note in ROWS:
    affected.add(old[i][1] if old[i][1].startswith("20") and "-" in old[i][1] and len(old[i][1]) == 7
                 else cur.execute("select period from info_price where id=?", (i,)).fetchone()[0])
affected = {cur.execute("select period from info_price where id=?", (i,)).fetchone()[0] for i, _, _ in ROWS}
changed, stale = [], []
for p, rec in j["periods"].items():
    r = cur.execute("select rows,unusable,unusable_pct from info_price_reliability where period=?", (p,)).fetchone()
    if not r:
        continue
    if rec.get("quarantined_rows") != r[1]:
        if p in affected:
            rec["quarantined_rows"] = r[1]
            rec["quarantined_pct"] = r[2]
            changed.append((p, r[1]))
        else:
            stale.append((p, rec.get("quarantined_rows"), r[1]))
j["_quarantine6_20261114"] = ("6 行极端错价隔离（PRICE_PARSE_ERR 5 / SOURCE_PRINT_ERR 1）："
                              "203218、217858、218835、527592、211037、533030；期级 quarantined_rows 已同步，"
                              "hard_error_rows 不变。口径见 info_meta.quarantined_rows。")
j["_来源"] = j.get("_来源", "") + "；2026-11-14 同步 6 行隔离"
json.dump(j, open(JSONP, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("  同步期次：", changed)
if stale:
    print("  ⚠ 其他期 json 与库不一致（本脚本不改，请核）：", stale[:8])

con.close()
print("\n结果：%s" % ("全部 PASS" if ok else "存在 FAIL"))
sys.exit(0 if ok else 1)
