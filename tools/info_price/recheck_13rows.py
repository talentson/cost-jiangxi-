# -*- coding: utf-8 -*-
"""2021-06 那 13 行复评：
  ① 族修好（单字别名不再吞「防水卷材/静电喷涂」）后，水/电恢复 usable=1；
  ② suspect_reason 改成统一码：UNIT_MISSING / UNIT_WRONG / PRICE_OUTLIER / SEQ_BAD / CONFLICT；
  ③ 逐行给真实原因与处置建议（单位缺失/错写走后回填流程）。
输出：_gate/2021-06_13行复评.csv
"""
import csv, os, sqlite3, sys
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
import thesaurus as T

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
UNIT_OK = {"t", "kg", "m", "m2", "m3", "l", "个", "只", "套", "块", "千块", "米", "吨", "张", "组", "桶", "卷", "台班"}
TYPO = {"n²": "m²", "n2": "m2", "m²": "m3"}   # 已知 OCR/原文错写（按 Chief 判：n²→m²、杉木板 m²→m³）

con = sqlite3.connect(DB)
cur = con.cursor()
rows = cur.execute("""select id,page,seq,name,ifnull(spec,''),ifnull(unit,''),price,ifnull(usable,1),
                             ifnull(suspect_reason,''),ifnull(unit_norm,'')
                      from info_price where issue='2021-06' and usable=0""").fetchall()
print("2021-06 usable=0 共 %d 行" % len(rows))
out, restore = [], []
for rid, pg, seq, name, spec, unit, price, us, why, un in rows:
    fam = T.info_family_of(name, spec, unit)
    u = T.norm_unit(unit)
    code, action = "", ""
    if u not in UNIT_OK:
        code = "UNIT_MISSING"
        action = "单位缺失 → 同页同格 400dpi 回填（VERIFIED_BACKFILL）"
    elif u in TYPO:
        code = "UNIT_WRONG"
        action = "单位错写 %s→%s → 回填（unit_src=推断·同族）" % (unit, TYPO[u])
    elif name.strip() in ("水", "电", "电费"):
        code = "PRICE_OUTLIER"
        action = "族分组修正后恢复可用（水只含『水』、电只含『电/电费』）"
        restore.append(rid)
    else:
        code = "PRICE_OUTLIER"
        action = "保留 unusable，待人工核（超同族分布）"
    out.append(dict(id=rid, 页=pg, 名称=name, 规格=spec, 单位=unit, 价=price, 族=fam,
                    原原因=why, 原因码=code, 处置=action))
cur.executemany("update info_price set usable=1, suspect_reason=null where id=?", [(i,) for i in restore])
upd = {x["id"]: x["原因码"] for x in out if x["原因码"] != "PRICE_OUTLIER"}
cur.executemany("update info_price set suspect_reason=? where id=? and usable=0",
                [(c, i) for i, c in upd.items()])
con.commit()
p = os.path.join(GATE, "2021-06_13行复评.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
from collections import Counter
print("原因码分布：", dict(Counter(x["原因码"] for x in out)))
print("恢复可用 %d 行：%s" % (len(restore), [x["名称"] for x in out if x["id"] in restore]))
print("\n逐行：")
for x in out:
    print("  p%-4s %-22s 单位%-4r 价%-9s 族%-8s %-14s %s" % (x["页"], x["名称"][:22], x["单位"], x["价"], x["族"], x["原因码"], x["处置"][:30]))
print("->", p)
con.close()
