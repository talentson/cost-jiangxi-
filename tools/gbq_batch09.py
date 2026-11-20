# -*- coding: utf-8 -*-
"""批量：对 GBQ4 工程逐个导出「投标方报表（19 表含表-09）」，只保留含表-09 的产物。

用法：python tools/gbq_batch09.py <源目录> <输出根目录> [--limit N]
结果写 _tmp/gbq_batch09.json（每本：成功/无表-09/失败 + 原因）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, r"D:/dsh/计价软件")
sys.stdout.reconfigure(encoding="utf-8")

EXPORT = r"D:/dsh/计价软件/tools/gbq_export09.py"
PY = r"D:/工作/audit/.venv/Scripts/python.exe"


def has_t09(path: str) -> bool:
    try:
        import sys as _s
        _s.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
        import xlrd
        return any("表-09" in n for n in xlrd.open_workbook(path).sheet_names())
    except Exception:
        return False


def find_xls(root: str):
    for dp, _d, fs in os.walk(root):
        for f in fs:
            if f.lower().endswith(".xls"):
                return os.path.join(dp, f)
    return None


def main() -> int:
    src = sys.argv[1]
    out_root = sys.argv[2]
    limit = 8
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    files = sorted(f for f in os.listdir(src) if f.upper().endswith(".GBQ4"))[:limit]
    results = []
    for i, fn in enumerate(files, 1):
        name = os.path.splitext(fn)[0]
        out = os.path.join(out_root, name)
        t0 = time.time()
        try:
            r = subprocess.run([PY, "-B", "-X", "utf8", EXPORT, os.path.join(src, fn), out],
                               capture_output=True, text=True, encoding="utf-8", timeout=300)
            ok = r.returncode == 0
            log = (r.stdout or "").strip().splitlines()[-3:]
        except subprocess.TimeoutExpired:
            ok, log = False, ["timeout 300s"]
        xls = find_xls(out) if os.path.isdir(out) else None
        if not xls:
            import glob as _g
            doc = os.path.join(os.path.expanduser("~"), "Documents")
            recent = [f for f in _g.glob(os.path.join(doc, "**", "*.xls"), recursive=True)
                      if time.time() - os.path.getmtime(f) < 600]
            if recent:
                import shutil as _sh
                newest = max(recent, key=os.path.getmtime)
                os.makedirs(out, exist_ok=True)
                tgt = os.path.join(out, os.path.basename(newest))
                _sh.move(newest, tgt)
                xls = tgt
        t09 = bool(xls) and has_t09(xls)
        status = "ok" if (ok and t09) else ("no_table09" if ok else "fail")
        results.append({"name": name, "status": status, "xls": xls, "sec": round(time.time() - t0)})
        print(f"[{i}/{len(files)}] {name}: {status} {round(time.time()-t0)}s")
    os.makedirs(r"D:/dsh/计价软件/_tmp", exist_ok=True)
    json.dump(results, open(r"D:/dsh/计价软件/_tmp/gbq_batch09.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    ok = sum(1 for x in results if x["status"] == "ok")
    print(f"完成：{ok}/{len(results)} 含表-09")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
