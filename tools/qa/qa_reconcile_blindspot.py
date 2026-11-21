# -*- coding: utf-8 -*-
"""实证：chk_t09_reconcile 能抓局部错，抓不到「整份 payload 建在错规则上」。

背景（Chief 2026-11-19 外部锚三条件）：文书自评 T09_RECONCILE 为「自洽性检查」，
理由是两侧（Σ(子目单价×子目量)÷清单量 与 表-08 综合单价）同出 caliber_data.json。
本脚本不引用这句自评，直接造两种坏数据来证伪或坐实它：

  变体 A（系统性错）  子目量 ÷100，同时清单综合单价也 ÷100
                    —— 模拟量纲 bug 的真实形态：单价由同一批被除错的量算出，两侧同步缩，
                       内部关系分毫未变。
  变体 B（局部错）    只子目量 ÷100，清单综合单价不动 —— 必须红。

判据：A 若 rc=0 ⇒ 对「整份建错」无分辨力；B 必须 rc=1，否则判据本身坏了。
用法：python tools/qa/qa_reconcile_blindspot.py
退出码：0=结论成立 / 1=结论被推翻 / 2=环境或数据缺失
"""
import copy
import io
import json
import os
import subprocess
import sys
import time
from decimal import Decimal

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(WS, "out", "reports", "caliber", "caliber_data.json")
CHK = os.path.join(WS, "tools", "reports", "chk_t09_reconcile.py")
TMP = os.path.join(WS, "_tmp", "qa_reconcile_blindspot")
OUT = os.path.join(WS, "out", "qa")


def run(payload_path):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    p = subprocess.run([sys.executable, CHK, "--data", payload_path],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env,
                       cwd=os.path.join(WS, "tools", "reports"))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def scale(obj, sub_only=False):
    o = copy.deepcopy(obj)
    core = (o.get("payload") or {}).get("core") or {}
    n_sub = 0
    for a in core.get("analyses") or []:
        for s in a.get("subs") or []:
            try:
                s["qty"] = str(Decimal(str(s.get("qty") or "0")) / Decimal(100))
            except Exception:
                pass
            n_sub += 1
    n_item = 0
    if not sub_only:
        for it in core.get("items") or []:
            if it.get("unit_price") in (None, ""):
                continue
            try:
                it["unit_price"] = str(Decimal(str(it["unit_price"])) / Decimal(100))
                n_item += 1
            except Exception:
                pass
    return o, n_sub, n_item


def main():
    for p in (SRC, CHK):
        if not os.path.exists(p):
            print("MISSING %s" % p)
            return 2
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    base = json.load(io.open(SRC, encoding="utf-8"))

    rc0, out0 = run(SRC)
    print("基准（真实件）        rc=%d  期望 0" % rc0)

    a, n_sub, n_item = scale(base, sub_only=False)
    pa = os.path.join(TMP, "variant_a_systematic.json")
    io.open(pa, "w", encoding="utf-8").write(json.dumps(a, ensure_ascii=False))
    rca, outa = run(pa)
    print("变体 A 系统性错        rc=%d  期望 0（若无分辨力）  子目 %d 条、清单单价 %d 条同步 /100"
          % (rca, n_sub, n_item))

    b, n_sub_b, _ = scale(base, sub_only=True)
    pb = os.path.join(TMP, "variant_b_local.json")
    io.open(pb, "w", encoding="utf-8").write(json.dumps(b, ensure_ascii=False))
    rcb, outb = run(pb)
    print("变体 B 局部错          rc=%d  期望 1（必须能抓）      子目 %d 条 /100"
          % (rcb, n_sub_b))

    if rc0 != 0:
        verdict, code = "BASE_NOT_GREEN", 2
    elif rcb != 1:
        verdict, code = "CHECK_BROKEN", 2
    elif rca == 0:
        verdict, code = "PASS", 0
    else:
        verdict, code = "REFUTED", 1

    print("")
    print("RECONCILE_BLINDSPOT=%s rc(base,A,B)=(%d,%d,%d)" % (verdict, rc0, rca, rcb))
    if verdict == "PASS":
        print("效力：本实证只证明该判据无分辨力，不涉及任何金额正确性。")
        print("      => T09_RECONCILE 只能标「自洽性检查」，不得用于「金额正确」。")
    elif verdict == "REFUTED":
        print("效力：A 被抓住说明该判据不止自洽，文书自评需重标；但两侧仍同源，不是外部锚。")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    rep = os.path.join(OUT, "reconcile_blindspot_%s.md" % stamp)
    with io.open(rep, "w", encoding="utf-8") as f:
        f.write("# chk_t09_reconcile 分辨力实证（%s）\n\n" % stamp)
        f.write("- 数据：`%s`\n" % os.path.relpath(SRC, WS))
        f.write("- 判据脚本：`%s`\n\n" % os.path.relpath(CHK, WS))
        f.write("| 变体 | 改法 | rc | 期望 |\n|---|---|---|---|\n")
        f.write("| 基准 | 真实件 | %d | 0 |\n" % rc0)
        f.write("| A | 子目量 /100 且清单单价同步 /100（%d 子目 / %d 单价） | %d | 0 |\n"
                % (n_sub, n_item, rca))
        f.write("| B | 只子目量 /100（%d 子目） | %d | 1 |\n\n" % (n_sub_b, rcb))
        f.write("**RECONCILE_BLINDSPOT=%s**\n\n" % verdict)
        f.write("## 变体 A 输出尾部\n\n```\n%s\n```\n\n" % outa.strip()[-1500:])
        f.write("## 变体 B 输出尾部\n\n```\n%s\n```\n\n" % outb.strip()[-1500:])
    print("产物：%s" % os.path.relpath(rep, WS))
    return code


if __name__ == "__main__":
    sys.exit(main())
