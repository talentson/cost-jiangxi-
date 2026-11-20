# -*- coding: utf-8 -*-
"""GBQ4 → 表-09 → 参考库：一条命令跑完导出、校验、入库、覆盖率。

用法：
    python tools/gbq_pipeline.py <工程.GBQ4> [--out 目录] [--no-ingest]
    python tools/gbq_pipeline.py --all [--limit N]      # 批量（逐本，失败继续）

依赖 GBQ4 图形界面（tools/gbq_export_one.py 的打法），单本约 3 分钟。
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time

ROOT = r"D:/dsh/计价软件"
PY = sys.executable
sys.stdout.reconfigure(encoding="utf-8")

EXPORT_ONE = os.path.join(ROOT, "tools", "gbq_export_one.py")
INGEST = os.path.join(ROOT, "tools", "engine", "ingest_table09_dir.py")
COVER = os.path.join(ROOT, "tools", "engine", "measure_coverage.py")


def run(cmd: list[str], timeout: int = 420) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def export_one(src: str, out_dir: str, timeout: int = 360) -> tuple[int, str]:
    """两段式：pipeline 内部复用已验证的 prep + tick 流程。"""
    name = os.path.splitext(os.path.basename(src))[0]
    target = os.path.join(out_dir, name)
    os.makedirs(target, exist_ok=True)
    subprocess.run(["taskkill", "/IM", "GBQ4.exe", "/F"], capture_output=True)
    time.sleep(3)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Start-Process -FilePath 'D:\\Program Files (x86)\\GrandSoft\\GBQ\\4.0\\Bin\\GBQ4.exe' "
                    "-ArgumentList '\"%s\"'" % src.replace("/", "\\")], capture_output=True)
    time.sleep(14)
    rc1, log1 = run([PY, "-B", "-X", "utf8", os.path.join(ROOT, "tools", "gbq_prep.py")], timeout=260)
    rc2, log2 = run([PY, "-B", "-X", "utf8", os.path.join(ROOT, "tools", "gbq_tick_export.py"),
                     target, "--rows", "5,6,7"], timeout=320)
    files = glob.glob(os.path.join(target, "**", "*.xls"), recursive=True)
    return (0 if files else 1), (log1[-200:] + log2[-200:])


def ingest(dir_path: str) -> str:
    rc, out = run([PY, "-B", "-X", "utf8", INGEST, dir_path], timeout=600)
    return out.strip().splitlines()[-1] if out.strip() else ""


def coverage() -> str:
    rc, out = run([PY, "-B", "-X", "utf8", COVER], timeout=300)
    return out.strip().splitlines()[-1] if out.strip() else ""


def main() -> int:
    args = sys.argv[1:]
    out_root = os.path.join(ROOT, "samples", "导出", "pipeline")
    if "--out" in args:
        out_root = args[args.index("--out") + 1]
    if "--all" in args:
        srcs = sorted(glob.glob(os.path.join(ROOT, "out", "gbq4_export", "_src", "*.GBQ4")))
        if "--limit" in args:
            srcs = srcs[:int(args[args.index("--limit") + 1])]
        ok = 0
        for i, s in enumerate(srcs, 1):
            rc, log = export_one(s, out_root)
            print("[%d/%d] %s %s" % (i, len(srcs), "OK" if rc == 0 else "FAIL",
                                     os.path.basename(s)), flush=True)
            ok += 1 if rc == 0 else 0
        print("导出完成 %d/%d" % (ok, len(srcs)))
        if "--no-ingest" not in args:
            print(ingest(out_root))
            print(coverage())
        return 0
    if not args or args[0].startswith("--"):
        print(__doc__)
        return 2
    src = args[0]
    if not os.path.isfile(src):
        print("文件不存在：", src)
        return 2
    rc, log = export_one(src, out_root)
    print("导出", "OK" if rc == 0 else "FAIL")
    if rc != 0:
        print(log)
        return 1
    if "--no-ingest" not in args:
        print(ingest(out_root))
        print(coverage())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
