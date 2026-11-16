# -*- coding: utf-8 -*-
"""直接测 quota_lib.lookup / consumption 对 9-14 的取数（只读）。"""
import os
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import quota_lib  # noqa: E402

print("DB_PATH=%s 存在=%s" % (quota_lib.DB_PATH, os.path.exists(quota_lib.DB_PATH)))
for code in ("9-14", "A6-29", "A1-1"):
    q = quota_lib.lookup(code)
    cons, checks = quota_lib.consumption(code)
    print("=" * 70)
    print("%s lookup=%s" % (code, q))
    print("   consumption=%s" % ("None" if cons is None else
                                 [(c["kind"], str(c["price"])) for c in cons]))
    print("   checks=%s" % checks)
print("QUOTA_LIB_PROBE=DONE")
