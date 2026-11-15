# -*- coding: utf-8 -*-
"""驱动 2021 各期带坐标 OCR：解析路径后逐个调用 ocr_blocks.py（子进程），避免 PS 内联中文路径问题。

用法：
  <py> run_ocr_2021.py --issues 1,6 --out-dir D:\\dsh\\计价软件\\out\\信息价\\ocr2021_blocks
  <py> run_ocr_2021.py --issues 2-5 --dpi 200 [--skip-existing]
"""
import argparse
import glob
import os
import subprocess
import sys
import time

BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
TOOLS = os.path.dirname(os.path.abspath(__file__))
OCR = os.path.join(TOOLS, "ocr_blocks.py")


def parse_issues(spec):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def resolve(issue):
    pat = os.path.join(BASE, f"2021-{issue:02d}-*")
    dirs = [d for d in glob.glob(pat) if os.path.isdir(d)]
    if not dirs:
        return None
    pdfs = glob.glob(os.path.join(dirs[0], "*.pdf"))
    return pdfs[0] if pdfs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--pages", default="")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    issues = parse_issues(args.issues)
    print("issues", issues, flush=True)
    fails = 0
    for n in issues:
        pdf = resolve(n)
        if not pdf:
            print(f"[MISS] 2021-{n:02d}", flush=True)
            fails += 1
            continue
        cmd = [sys.executable, OCR, pdf, "--out-dir", args.out_dir, "--dpi", str(args.dpi)]
        if args.skip_existing:
            cmd.append("--skip-existing")
        if args.pages:
            cmd += ["--pages", args.pages]
        t0 = time.time()
        print(f"[RUN ] 2021-{n:02d} {os.path.basename(pdf)}", flush=True)
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-4:]
        for ln in tail:
            print("   ", ln, flush=True)
        if r.returncode != 0:
            fails += 1
            print("    [FAIL]", (r.stderr or "")[-800:], flush=True)
        print(f"    done {time.time() - t0:.0f}s", flush=True)
    print("FAILS", fails, flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
