# -*- coding: utf-8 -*-
"""把「conv_norm_link 恒等撞号」证据写进 jx_v2（我的库），幂等可重放。

依据：tools\\engine\\40_check_conv_link_csv_identity.py -> out\\engine\\conv_link_csv_identity.json
结论：6,283 条「已关联」全部满足 sid == norm_rec_id（100.00%，非恒等 0 条）→ 自增序撞号，非语义关联。
"""
import json
import os
import sqlite3
import time

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "engine", "jx_v2.sqlite")
EVID = os.path.join(ROOT, "out", "engine", "conv_link_csv_identity.json")

with open(EVID, encoding="utf-8") as f:
    ev = json.load(f)

ADD_REASON = ("；补充证据（%s）：out\\换算与组价\\conv_norm_link.csv 的 6,283 条「已关联」"
              "全部满足 sid == norm_rec_id（%d/%d = %.2f%%，非恒等 %d 条）→ 自增序撞号，非语义关联"
              % ("2026-11-07", ev["identity_linked"], ev["linked"],
                 ev["pct_identity_of_linked"], ev["linked"] - ev["identity_linked"]))

con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS conv_link_audit (
  id INTEGER PRIMARY KEY,
  artifact TEXT NOT NULL,          -- 被审计的产物（CSV/表）
  rows INTEGER NOT NULL,           -- 总行数
  linked INTEGER NOT NULL,         -- 自称「已关联」行数
  identity_linked INTEGER NOT NULL,-- 其中 sid == norm_rec_id 的行数
  pct_identity REAL,
  verdict TEXT NOT NULL,           -- invalid | valid | pending
  evidence TEXT,                   -- 复现命令 / 证据文件
  checked_at TEXT
)""")
cur.execute("DELETE FROM conv_link_audit WHERE artifact=?",
            ("out\\换算与组价\\conv_norm_link.csv",))
cur.execute("""INSERT INTO conv_link_audit
  (artifact, rows, linked, identity_linked, pct_identity, verdict, evidence, checked_at)
  VALUES (?,?,?,?,?,?,?,?)""",
            ("out\\换算与组价\\conv_norm_link.csv", ev["rows"], ev["linked"],
             ev["identity_linked"], ev["pct_identity_of_linked"], "invalid",
             "python tools\\engine\\40_check_conv_link_csv_identity.py", time.strftime("%Y-%m-%d %H:%M:%S")))
# 20 行 invalid_reason 追加恒等证据（幂等：已含则不重复）
n = 0
for (rid, reason) in cur.execute(
        "select id, invalid_reason from conversion_coverage").fetchall():
    if reason and "sid == norm_rec_id" in reason:
        continue
    cur.execute("update conversion_coverage set invalid_reason=? where id=?",
                ((reason or "") + ADD_REASON, rid))
    n += 1
con.commit()

print("updated invalid_reason rows:", n)
print("valid_dist:", dict(cur.execute(
    "select valid, count(*) from conversion_coverage group by valid").fetchall()))
print("reason_has_identity:", cur.execute(
    "select count(*) from conversion_coverage where invalid_reason like '%sid == norm_rec_id%'").fetchone()[0], "/ 20")
print("conv_link_audit:", [dict(zip([d[1] for d in cur.execute('pragma table_info(conv_link_audit)')], r))
                           for r in cur.execute("select * from conv_link_audit")])
con.close()
