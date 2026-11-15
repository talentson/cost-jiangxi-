# -*- coding: utf-8 -*-
import os, sqlite3, time, datetime
for p in (r"D:\dsh\计价软件\out\gld.sqlite", r"D:\dsh\计价软件\out\gld_derived.sqlite"):
    st = os.stat(p)
    print(p, os.path.getsize(p), "mtime",
          datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
    con = sqlite3.connect(p)
    tabs = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print("   tables:", tabs)
    con.close()
print("now:", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
