# -*- coding: utf-8 -*-
"""不可用率展示值统一：4.015% → 4.016%（原值 4.0157%）。
只改 info_meta 一条 + 文档展示文案，不动任何判定逻辑。"""
import os, re, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
FT = r"D:\dsh\计价软件\00-协作协议与口径事实表.md"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"

con = sqlite3.connect(DB)
cur = con.cursor()
old = cur.execute("select value from info_meta where key='quarantined_rows'").fetchone()
print("旧值：", old[0] if old else "（缺）")
new = old[0].replace("4.015%", "4.016%") if old else None
if new and new != old[0]:
    cur.execute("update info_meta set value=? where key='quarantined_rows'", (new,))
    con.commit()
print("新值：", cur.execute("select value from info_meta where key='quarantined_rows'").fetchone()[0])
con.close()

# 文档里 4.015% → 4.016%（只改展示，不动 4.0157 之类的高精度写法）
files = [FT]
for f in os.listdir(GATE):
    if f.endswith(".md"):
        files.append(os.path.join(GATE, f))
hit = []
for f in files:
    s = open(f, encoding="utf-8").read()
    if "4.015%" in s:
        n = s.count("4.015%")
        open(f, "w", encoding="utf-8").write(s.replace("4.015%", "4.016%"))
        hit.append((os.path.basename(f), n))
print("文档改动：", hit if hit else "无")
