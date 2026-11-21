# -*- coding: utf-8 -*-
"""基准数字指纹（Chief 2026-11-19 定的规矩，机械化）。

规矩原文：
  凡改动取价精度的修复（精度、单位系数、四舍五入位置），
  必须 ① 重跑全部基准数字 ② 出一张新旧对照表（逐项 + 合计 + 差异归因）③ 在报告里写「旧数作废」

本脚本把 ① 与 ② 做成可执行的：
  --capture   跑一遍全部基准算例，把**逐项**数字与各自 sha256 写进基线件
  --check     跑一遍并与基线比；**任何一项不符即红**，并逐项列出差异供归因

为什么逐项而不是只比总价：
  总价可能不变而构成变了（例如某项从 A 挪到 D），只比总价会漏。
  今天的 q2→q6 就是逐项全变、总价 +174.93。

算例覆盖：
  · 11 专业矩阵（9 个可组价专业，各取本章样例编号）—— 验「专业×金额」不被带坏
  · 三套体系矩阵的 2008 主线条（单一算例，验恒等式与总键）
  · nas 端到端（48 清单 / 64 挂定额）—— 就是那个 90,016.39 → 90,191.32 的标杆
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
from decimal import Decimal as D
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine.pricing import price_project                     # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402

PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "pricing_cli.py")
QA = os.path.join(WS, "out", "qa")
BASE = os.path.join(QA, "bench_numbers_baseline.json")
NAS = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")

PRO_CASES = [
    ("建筑工程", "A1-1"), ("装饰工程", "3-275"), ("安装工程", "C1-455"),
    ("园林绿化工程", "231"), ("桩基工程", "A2-10"),
    ("金属结构制作安装工程", "A6-126"), ("混凝土木构件制作安装工程", "A4-1"),
    ("人工大型土石方工程", "A1-1"), ("机械大型土石方工程", "A1-100"),
]
FIELDS = ("A", "A1", "D", "F", "G", "H", "I", "K", "K1", "K2", "K3", "K4", "L", "M")


def mk(no: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=D("100"), price=D("0"), amount=D("0"))
    b.quotas.append(QuotaItem(no=no, name="", unit="", qty=D("100"),
                              price=D("0"), amount=D("0")))
    return Project(name="基准", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


def case_prof(prof: str, no: str) -> dict:
    res = price_project(mk(no), system_id="jx-2008-2004", profession=prof)
    return {f: str(res.fee.get(f, "")) for f in FIELDS if f in res.fee}


def case_nas(work: str) -> dict:
    """nas 端到端：import（不带 --system）→ price jx-2008-2004 → 读表-04 逐项。"""
    jp = os.path.join(work, "nas.json")
    ox = os.path.join(work, "nas.xlsx")
    for f in (jp, ox):
        if os.path.exists(f):
            os.remove(f)
    env = dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")
    r1 = subprocess.run([PY, CLI, "import", NAS, "--out", jp],
                        capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    r2 = subprocess.run([PY, CLI, "price", jp, "--system", "jx-2008-2004",
                         "--profession", "建筑工程", "--out", ox],
                        capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    out = {"import_rc": r1.returncode, "price_rc": r2.returncode}
    if os.path.exists(ox):
        import openpyxl
        wb = openpyxl.load_workbook(ox, read_only=True, data_only=True)
        ws = wb["表-04"]
        started = False
        for row in ws.iter_rows(values_only=True):
            cs = ["" if c is None else str(c).strip() for c in row]
            if not any(cs):
                continue
            if "费用代号" in cs:
                started = True
                continue
            if started and len(cs) >= 3 and cs[0]:
                out[cs[0]] = cs[2]
        wb.close()
    return out


def case_source() -> dict:
    """【组 B】源件真价基准——直读 .xls，不经引擎。

    Chief 2026-11-19 定：`90,191.32` 是「定额基价口径」，源件 `355,564.14` 才是真价基准。
    **两组各自指纹、不许混比**——它们量的是两套口径（定额基价 vs 信息价+3.413% 老税率）。
    """
    import importlib.util as _iu
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qa_real_price_anchors.py")
    sp = _iu.spec_from_file_location("qa_real_price_anchors", p)
    m = _iu.module_from_spec(sp)
    sp.loader.exec_module(m)
    d = m.extract()
    return {k: (v if not isinstance(v, float) else "%.2f" % v) for k, v in d.items()}


def snapshot(work: str) -> dict:
    data = {}
    for prof, no in PRO_CASES:
        data["【组A·引擎口径·自洽】专业｜%s｜%s" % (prof, no)] = case_prof(prof, no)
    data["【组A·引擎口径·自洽】端到端｜nas_建筑工程.xls"] = case_nas(work)
    data["【组B·源件真价】nas_建筑工程.xls"] = case_source()
    for k, v in data.items():
        v["_sha"] = hashlib.sha256(
            json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return data


def _show(d: dict) -> str:
    """展示用：组 A 看 M/总造价，组 B 看投标报价合计。"""
    for k in ("M", "总造价", "表-04｜投标报价合计"):
        if d.get(k) not in (None, ""):
            return str(d[k])
    return ""


def base_path() -> str:
    """--baseline PATH 可换对照件（用来证明判据能红，而不改动正式基线）。"""
    for i, a in enumerate(sys.argv):
        if a == "--baseline" and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return BASE


def main() -> int:
    os.makedirs(QA, exist_ok=True)
    work = os.path.join(QA, "_bench_%s" % datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(work, exist_ok=True)
    print("RUN_AT %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    cur = snapshot(work)
    BASE_USE = base_path()

    if "--capture" in sys.argv:
        io.open(BASE_USE, "w", encoding="utf-8").write(json.dumps(
            {"captured_at": datetime.now().isoformat(timespec="seconds"),
             "note": "基准数字基线。旧数 90,016.39 因 q2→q6 精度修复作废，见 out\\qa\\复核_真价漂移_*.md",
             "cases": cur}, ensure_ascii=False, indent=2))
        print("已写基线 %s（%d 个算例）" % (os.path.basename(BASE_USE), len(cur)))
        for k in sorted(cur):
            print("   %-44s %s" % (k, _show(cur[k])))
        print("   注：组 A 是**自洽性指纹**（引擎输出，无外部锚，变了说明动过、不代表对）；"
              "组 B 是**外部锚**（源件直读）。两组各自指纹、不许混比。")
        return 0

    if not os.path.exists(BASE_USE):
        print("无基线件 → 先跑 --capture")
        return 2
    old = json.load(io.open(BASE_USE, encoding="utf-8"))["cases"]
    bad = 0
    for k in sorted(set(old) | set(cur)):
        a, b = old.get(k), cur.get(k)
        if a == b:
            print("[OK  ] %-44s %s" % (k, _show(b or {})))
            continue
        bad += 1
        print("[FAIL] %-44s 与基线不符" % k)
        for f in sorted(set(a or {}) | set(b or {})):
            if f == "_sha":
                continue
            if (a or {}).get(f) != (b or {}).get(f):
                print("         %-5s 基线=%-14s 现值=%-14s" % (f, (a or {}).get(f),
                                                             (b or {}).get(f)))
    print()
    print("BENCH_NUMBERS=%s  cases=%d fail=%d" % ("FAIL" if bad else "PASS", len(cur), bad))
    if bad:
        print("⇒ 按规矩：不许只把基线改掉。先出新旧对照表 + 差异归因，再决定是否更新基线。")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
