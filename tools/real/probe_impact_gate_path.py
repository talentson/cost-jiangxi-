# -*- coding: utf-8 -*-
"""复现 test_impact_gate 的红：IG.scan 在「绝对路径根」下是否扫到库。"""
import json
import os
import sqlite3
import sys
import tempfile

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "qa"))
import impact_gate as IG  # noqa: E402

tmp = tempfile.mkdtemp(prefix="probe_impact_")
proj = os.path.join(tmp, "proj")
os.makedirs(proj, exist_ok=True)
db = os.path.join(proj, "project.db")
con = sqlite3.connect(db)
con.execute("create table operation_log(id integer primary key, ts text, action text,"
            " target text, payload text, result text, operator text)")
con.execute("insert into operation_log values(1,'2026-11-16 07:00:00','apply-conv','t',?,  'ok','admin')",
            (json.dumps({"rule_uid": "x"}),))
con.commit()
con.close()

base = os.path.join(tmp, "base.json")
open(base, "w", encoding="utf-8").write(json.dumps({"baseline_ts": "2026-11-16 08:00:00"}))
IG.BASELINE = base
print("WS=%s" % IG.WS)
print("SCAN_ROOTS=%r" % (getattr(IG, "SCAN_ROOTS", None),))
print("root=%s" % tmp)
print("os.path.join(WS, root) = %r" % os.path.join(IG.WS, tmp))
print("_iter_dbs 扫到：%s" % list(IG._iter_dbs([tmp])))
r = IG.scan([tmp])
print("scan → rows=%s fails=%d legacy=%d" % (r.get("rows"), len(r["fails"]), len(r["legacy"])))
print("legacy=%s" % r["legacy"])
print("PROBE_IMPACT_DONE")
