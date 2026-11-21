# -*- coding: utf-8 -*-
"""核对「std17_* 指向哪个库」的表述：扫全仓文本，找同一处既提 std17 又提 gld 的行，并列出各脚本的库常量。只读。"""
import os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:\dsh\计价软件"
SKIP = ("\\.git\\", "\\out\\", "\\_tmp\\", "\\node_modules\\", "\\__pycache__\\", "\\.pytest_cache\\", "\\release\\")
EXTS = (".py", ".md", ".json", ".yaml", ".yml", ".txt", ".csv", ".toml", ".ini")

hits_files = {}
for dp, dns, fns in os.walk(ROOT):
    if any(s in dp + "\\" for s in SKIP):
        dns[:] = []
        continue
    for fn in fns:
        if not fn.lower().endswith(EXTS):
            continue
        p = os.path.join(dp, fn)
        try:
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        if not any("std17" in l for l in lines):
            continue
        for i, l in enumerate(lines):
            if "std17" not in l:
                continue
            # 同一行或 ±2 行内出现 gld
            ctx = lines[max(0, i - 2):i + 3]
            if any("gld" in c for c in ctx):
                hits_files.setdefault(p, []).append((i + 1, l.strip()[:160]))

print("== 同一处既提 std17 又提 gld 的位置 ==")
n = 0
for p, items in hits_files.items():
    for ln, text in items:
        print("%s:%d  %s" % (p.replace(ROOT + "\\", ""), ln, text))
        n += 1
print("合计 %d 处" % n)

print("\n== 各 std17 相关脚本/模块用的库常量 ==")
TARGETS = ["tools/engine/pricing.py", "tools/engine/quota_lib.py", "tools/engine/std17_match.py",
           "tools/engine/build_std17_items_v2.py", "tools/engine/build_std17_mech_items.py",
           "tools/engine/split_std17_items.py", "tools/engine/ingest_std17_13.py",
           "tools/engine/pricing_2017.py", "tools/engine/backfill_std17_names.py",
           "tools/engine/measure_coverage.py", "tools/engine/demo_pricing_2017.py"]
pat = re.compile(r"(sqlite|\.sqlite|DB\s*=|db\s*=)")
for t in TARGETS:
    p = os.path.join(ROOT, t.replace("/", "\\"))
    if not os.path.exists(p):
        print("  %-44s 缺失" % t); continue
    out = []
    for i, l in enumerate(open(p, encoding="utf-8", errors="replace").read().splitlines(), 1):
        if ("sqlite" in l or re.search(r"\bDB\s*=", l)) and ("std17" in l or "sqlite" in l):
            out.append("%d: %s" % (i, l.strip()[:120]))
    print("  %s" % t)
    for x in out[:4]:
        print("      " + x)
