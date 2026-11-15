# -*- coding: utf-8 -*-
"""清理回归跑出来的工程目录（out\\demo_run_* / _gatetest* / _matrix* / _taxgate*）。

这些目录是 demo_run.py、gate_selftest.py 等每次跑生成的临时工程，会一直堆，
最后把界面的工程下拉塞满。默认**只列不删**，确认后加 --apply。

用法：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\web\\clean_demo_runs.py            # 看清单
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\web\\clean_demo_runs.py --apply    # 删
  ... --keep 5      每组各留最新 5 个（默认 3）
  ... --series gatetest  只处理某一族（demo_run / gatetest / matrix / taxgate）

纪律：只删 out 下这些前缀的目录，绝不动 out\\projects（真实/本地新建工程）、out\\reports、
out\\real*、out\\qa 等产物目录；删除前打印绝对路径。
"""
import argparse
import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(WS, "out")

SERIES = {
    "demo_run": ("demo_run_",),
    "gatetest": ("_gatetest",),
    "matrix": ("_matrix_",),
    "taxgate": ("_taxgate",),
}
PROTECTED = {"projects", "reports", "real", "real_heshenglu", "real_xingfeng", "qa",
             "standards_txt", "gld_derived_export", "ui_shots", "ui_review", "web_log",
             "diagnostics", "engine", "audit_check", "import_gcs_40_scan.json"}


def collect(series):
    picks = []
    for name in os.listdir(OUT):
        d = os.path.join(OUT, name)
        if not os.path.isdir(d) or name in PROTECTED:
            continue
        for tag, prefixes in SERIES.items():
            if series and tag != series:
                continue
            if name.startswith(prefixes):
                picks.append((tag, d, os.path.getmtime(d)))
                break
    return picks


def main(argv=None):
    ap = argparse.ArgumentParser(description="清理回归产生的临时工程目录（默认只列不删）")
    ap.add_argument("--apply", action="store_true", help="真删；不加只打印清单")
    ap.add_argument("--keep", type=int, default=3, help="每族保留最新 N 个（默认 3）")
    ap.add_argument("--series", choices=sorted(SERIES), help="只处理某一族")
    a = ap.parse_args(argv)

    picks = collect(a.series)
    by_tag = {}
    for tag, d, mtime in picks:
        by_tag.setdefault(tag, []).append((mtime, d))
    victims, keepers = [], []
    for tag, rows in by_tag.items():
        rows.sort(reverse=True)
        keepers += [(tag, d) for _, d in rows[:max(0, a.keep)]]
        victims += [(tag, d) for _, d in rows[max(0, a.keep):]]

    print("工作区 %s" % WS)
    for tag in sorted(by_tag):
        total = len(by_tag[tag])
        kept = len([1 for t, _ in keepers if t == tag])
        print("  %-9s 共 %2d 个，保留 %d，待删 %2d" % (tag, total, kept, total - kept))
    if not victims:
        print("\n没有需要清理的目录。")
        return 0

    print("\n待删（%d 个）：" % len(victims))
    for tag, d in sorted(victims):
        print("  [%s] %s" % (tag, d))
    if not a.apply:
        print("\n这是预演（dry-run）。确认后加 --apply 真删。")
        return 0

    gone = err = 0
    for tag, d in sorted(victims):
        real = os.path.abspath(d)
        if not real.startswith(os.path.abspath(OUT) + os.sep) or os.path.basename(real) in PROTECTED:
            print("  跳过（不在 out 下或受保护）：%s" % real)
            err += 1
            continue
        try:
            shutil.rmtree(real)
            gone += 1
        except Exception as e:
            print("  删除失败 %s：%s" % (real, e))
            err += 1
    print("\n已删除 %d 个，失败/跳过 %d 个；保留 %d 个（含每族最新 %d）。"
          % (gone, err, len(keepers), a.keep))
    return 0 if not err else 1


if __name__ == "__main__":
    sys.exit(main())
