# -*- coding: utf-8 -*-
"""序号非纯数字定性：抽 20 条看是「仅序号列问题（行仍可用）」还是「连带列错位（整行不可用）」。
判据：名称含中文 + 单位合规 + 价格纯数字 → 仅序号问题(BAD)；否则连带错位。
输出：_gate/序号定性.md
"""
import os, random, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
NUM = re.compile(r"^\d+(?:\.\d+)?$")
CJK = re.compile(r"[\u4e00-\u9fa5]")
BASE = {"t", "kg", "m", "m2", "m3", "l", "个", "只", "套", "块", "千块", "米", "吨", "张", "组", "桶", "卷", "台班"}

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
cur = con.cursor()
rows = cur.execute("""select period,page,seq,name,ifnull(spec,''),ifnull(unit,''),price
                      from info_price where seq is null or seq not glob '[0-9]*'
                      or seq glob '*[!0-9]*'""").fetchall()
print("序号非纯数字行 %d" % len(rows))
rnd = random.Random(7)
sample = rnd.sample(rows, min(20, len(rows)))
cnt = Counter()
lines = ["# 序号非纯数字定性（抽 20 条）", "",
         "判据：名称含中文 + 单位合规 + 价格纯数字 → 仅序号问题（行仍可用）；否则连带列错位（整行不可用）", "",
         "| 期次 | 页 | 序号原值 | 名称 | 单位 | 价格 | 定性 |", "|---|---|---|---|---|---|---|"]
for per, pg, seq, name, spec, unit, price in sample:
    ok = bool(CJK.search(name or "")) and (unit or "").strip().lower() in BASE and price and float(price) > 0
    kind = "仅序号问题·行可用" if ok else "连带列错位·整行不可用"
    cnt[kind] += 1
    lines.append("| %s | %s | %r | %s | %s | %s | %s |"
                 % (per[:10], pg, (seq or "")[:14], (name or "")[:14], unit, price, kind))
tot_ok = 0
for per, pg, seq, name, spec, unit, price in rows:
    if bool(CJK.search(name or "")) and (unit or "").strip().lower() in BASE and price and float(price) > 0:
        tot_ok += 1
print("抽样：", dict(cnt))
print("全量推算：%d 行中「仅序号问题·行可用」约 %d（%.1f%%），其余 %d 为连带错位"
      % (len(rows), tot_ok, 100.0 * tot_ok / len(rows), len(rows) - tot_ok))
lines += ["", "**全量**：%d 行中「仅序号问题·行可用」约 **%d（%.1f%%）**，其余 **%d** 为连带错位。"
          % (len(rows), tot_ok, 100.0 * tot_ok / len(rows), len(rows) - tot_ok)]
open(os.path.join(GATE, "序号定性.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[5:12]))
print("-> _gate/序号定性.md")
con.close()
