# -*- coding: utf-8 -*-
"""批量解析 2021 各期 jsonl → CSV（原始版，供数据侧后续转正重识别覆盖）。"""
import glob
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
PY = sys.executable
TOOLS = r"D:\dsh\计价软件\tools\info_price"
BLOCKS = r"D:\dsh\计价软件\out\信息价\ocr2021_blocks"
OUT = r"D:\dsh\计价软件\out\信息价\csv_2021\_raw"
os.makedirs(OUT, exist_ok=True)

issues = [f"2021-{n:02d}" for n in range(1, 13)]
for iss in issues:
    cand = glob.glob(os.path.join(BLOCKS, f"*2021年第{int(iss[5:7])}期.ocr.jsonl"))
    if not cand:
        print(f"[MISS] {iss}")
        continue
    n = os.path.getsize(cand[0])
    if n == 0:
        print(f"[EMPTY] {iss}")
        continue
    r = subprocess.run([PY, os.path.join(TOOLS, "parse_info_price_ocr.py"),
                        "--jsonl", cand[0], "--issue", iss, "--out-dir", OUT],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()]
    print(f"[{iss}]", tail[0] if tail else r.stderr[-300:])
