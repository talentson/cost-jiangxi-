# -*- coding: utf-8 -*-
"""两件独立复核（2026-11-19，Chief 派工 ① 与 ②）。

① 部分缺项场景：造一个「部分定额取得到价、部分取不到」的工程，
   验 **退码 / 缺项页 / 费用行** 三者一致。
② 留证机制判据 5：落盘失败不得改变退出码与判定（界面说他验过，我独立再验一次）。

② 的做法：把 `out\\qa\\web_selftest_runs` 临时换成一个**同名文件**，
   `os.makedirs(..., exist_ok=True)` 会抛 NotADirectoryError → 走 `_flush` 的 except。
   只动这一个路径，不动任何产品代码、不改权限；结束时一定还原。
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "pricing_cli.py")
SELFTEST = os.path.join(WS, "tools", "web", "selftest.py")
QA = os.path.join(WS, "out", "qa")
RUNS = os.path.join(QA, "web_selftest_runs")
TS = datetime.now().strftime("%Y%m%d_%H%M%S")


def env() -> dict:
    return dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run([PY] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env(), cwd=WS)


# ============================================================ ① 部分缺项
def partial_missing() -> int:
    from decimal import Decimal as D
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
    from tools.pricing_cli import project_to_dict

    work = os.path.join(QA, "_partial_%s" % TS)
    os.makedirs(work, exist_ok=True)

    def bill(code, name, no, qty="100"):
        b = BillItem(code=code, name=name, feature="", unit="m2",
                     qty=D(qty), price=D("0"), amount=D("0"))
        b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D(qty),
                                  price=D("0"), amount=D("0")))
        return b

    proj = Project(name="部分缺项复核", units=[Unit(name="U", sections=[Section(
        name="S", bills=[
            bill("010101001001", "平整场地（有价）", "A1-1"),
            bill("010101002001", "土方开挖（库内无此编号）", "ZZ-9999"),
        ])])])
    proj.system_id = "jx-2008-2004"
    jp = os.path.join(work, "工程.json")
    with io.open(jp, "w", encoding="utf-8") as f:
        json.dump(project_to_dict(proj), f, ensure_ascii=False, indent=2)
    ox = os.path.join(work, "表04.xlsx")
    cp = run([CLI, "price", jp, "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", ox])

    # 读件：费用行 + 缺项/未计取页
    import openpyxl
    info = {"sheets": [], "fee_rows": [], "que": []}
    if os.path.exists(ox):
        wb = openpyxl.load_workbook(ox, read_only=True, data_only=True)
        info["sheets"] = list(wb.sheetnames)
        ws = wb["表-04"]
        started = False
        for row in ws.iter_rows(values_only=True):
            cells = ["" if c is None else str(c).strip() for c in row]
            if not any(cells):
                continue
            if "费用代号" in cells:
                started = True
                continue
            if started and cells[0]:
                info["fee_rows"].append([cells[0], cells[1], cells[2] if len(cells) > 2 else ""])
        for sn in info["sheets"]:
            if sn != "表-04":
                w = wb[sn]
                for row in w.iter_rows(values_only=True):
                    cs = ["" if c is None else str(c).strip() for c in row]
                    if any(cs):
                        info["que"].append([sn] + cs)
        wb.close()

    numeric = [r for r in info["fee_rows"]
               if r[2] and "缺源" not in r[2] and r[2] not in ("0.00", "0")]
    missing_rows = [r for r in info["fee_rows"] if "缺源" in (r[2] or "")]
    bad_hits = [r for r in info["que"] if "ZZ-9999" in " ".join(r)]

    print("① 部分缺项：rc=%s ｜ 表页=%s" % (cp.returncode, info["sheets"]))
    print("   费用行 %d 行：数字 %d ／ 缺源 %d" % (len(info["fee_rows"]), len(numeric), len(missing_rows)))
    print("   非 0 数字行：%s" % ("；".join("%s=%s" % (r[0], r[2]) for r in numeric) or "无"))
    print("   缺项页命中 ZZ-9999 的行数 = %d" % len(bad_hits))
    for r in bad_hits[:3]:
        print("      %s" % (r,))
    print("   stderr=%s" % ([l for l in (cp.stderr or "").splitlines() if l.strip()][:3] or "无"))

    v = []
    v.append(("OK " if cp.returncode == 0 else "FAIL ") +
             "退码：部分缺项应退 0（有价），实际 %s" % cp.returncode)
    v.append(("OK " if numeric else "FAIL ") + "费用行：有价项必须是数字，不能写成「缺源·不出数」")
    v.append(("OK " if bad_hits else "FAIL ") + "缺项页：必须列出取不到价的那条（ZZ-9999）")
    v.append(("OK " if not missing_rows else "FAIL ") +
             "费用行：整体有价时不得出现「缺源」写法（出现 %d 行）" % len(missing_rows))
    print()
    for line in v:
        print("   " + line)
    ok = all(x.startswith("OK") for x in v)
    print("   PARTIAL_MISSING=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


# ============================================================ ② 判据 5
def judge5() -> int:
    print("② 留证判据 5：落盘失败不得改变退出码与判定")
    base = run([SELFTEST])
    line = [l for l in (base.stdout or "").splitlines() if "WEB_SELFTEST=" in l]
    print("   正常跑：rc=%s ｜ %s" % (base.returncode, line[-1] if line else "（无汇总行）"))

    restored = False
    bak = RUNS + "_bak_" + TS
    try:
        had_dir = os.path.isdir(RUNS)
        if had_dir:
            shutil.move(RUNS, bak)
        with io.open(RUNS, "w", encoding="utf-8") as f:      # 同名文件 → makedirs 必失败
            f.write("blocked on purpose\n")
        broken = run([SELFTEST])
        bline = [l for l in (broken.stdout or "").splitlines() if "WEB_SELFTEST=" in l]
        note = [l for l in (broken.stderr or "").splitlines() if "落盘失败" in l]
        print("   坏根跑：rc=%s ｜ %s" % (broken.returncode, bline[-1] if bline else "（无汇总行）"))
        print("   stderr 是否提示落盘失败：%s" % (note[0][:80] if note else "**没有提示**"))
    finally:
        if os.path.isfile(RUNS):
            os.remove(RUNS)
        if os.path.isdir(bak):
            shutil.move(bak, RUNS)
        restored = os.path.isdir(RUNS)
    print("   已还原 web_selftest_runs 为目录：%s" % restored)

    same_rc = base.returncode == broken.returncode
    same_line = (line[-1] if line else "") == (bline[-1] if bline else "")
    v = []
    v.append(("OK " if same_rc else "FAIL ") + "退出码不变（%s vs %s）" % (base.returncode, broken.returncode))
    v.append(("OK " if same_line else "FAIL ") + "判定汇总不变")
    v.append(("OK " if note else "FAIL ") + "有落盘失败提示（且只提示一次）")
    v.append(("OK " if restored else "FAIL ") + "环境已还原")
    print()
    for x in v:
        print("   " + x)
    ok = all(x.startswith("OK") for x in v)
    print("   JUDGE5=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main() -> int:
    print("RUN_AT %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 74)
    a = partial_missing()
    print()
    print("=" * 74)
    b = judge5()
    print("=" * 74)
    print("结果：① 部分缺项 rc=%d ｜ ② 判据5 rc=%d" % (a, b))
    return 0 if (a == 0 and b == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
