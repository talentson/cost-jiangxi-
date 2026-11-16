# -*- coding: utf-8 -*-
"""修 `info_meta` 里 `2021_06_two_levels`：旧文本把池级三数写死在说明里（当时是 176 口径），
库早已改成 216 口径。叙述复述数字，就会和字段各走各的——这条是同一个病。

改法：说明文字不再复述数值，改成指向字段名；库与 `_gate\\表05_合盛路_五个数.json`
两处同步。改前备份、改前后各打一次分布、幂等可重跑。
"""
import hashlib
import json
import shutil
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate\表05_合盛路_五个数.json"
KEY = "2021_06_two_levels"

NEW = ("期级 PENDING（硬错误行/期行数见 hard_gate_2021）；池级已核：景德镇市本级三数见"
       " 五个数.市本级命中行(池) / 可用行(usable=1) / 市本级进池行(单位合格)（库复算，"
       "不在说明里复述）；表-05 可出但表头须并列写「期级 PENDING」，池级已放行")


def dist(con):
    # 只取键名：本脚本改的是文本内容，长度必然变；用长度当指纹会把「改对了」判成「结构坏了」。
    return [k for (k,) in con.execute("select key from info_meta order by key")]


con = sqlite3.connect(DB)
old = con.execute("select value from info_meta where key=?", (KEY,)).fetchone()
if old is None:
    raise SystemExit("info_meta 缺 %s，不猜" % KEY)
old = old[0]
print("库内旧值：%s" % old[:120])
print("info_meta 行数/长度指纹 %s" % hashlib.sha256(
    json.dumps(dist(con), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12])

# 锚件里同一条
g = json.load(open(GATE, encoding="utf-8"))
gold = (g.get("info_meta") or {}).get(KEY)
print("锚件旧值：%s" % (gold or "<无>")[:120])

changed = []
if old != NEW:
    shutil.copy2(DB, DB + ".bak_infometa_20261116")
    con.execute("update info_meta set value=? where key=?", (NEW, KEY))
    con.commit()
    changed.append("库")
if gold != NEW:
    shutil.copy2(GATE, GATE + ".bak_infometa_20261116")
    g.setdefault("info_meta", {})[KEY] = NEW
    json.dump(g, open(GATE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    changed.append("锚件")
con.close()

print("改动：%s" % ("、".join(changed) if changed else "无（幂等）"))

con = sqlite3.connect(DB)
print("库内新值：%s" % con.execute("select value from info_meta where key=?",
                                   (KEY,)).fetchone()[0])
print("info_meta 行数/长度指纹 %s（键集，应不变）" % hashlib.sha256(
    json.dumps(dist(con), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12])
con.close()
print("锚件新值：%s" % json.load(open(GATE, encoding="utf-8"))["info_meta"][KEY])
