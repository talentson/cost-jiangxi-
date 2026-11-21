# -*- coding: utf-8 -*-
"""三套体系端到端验收矩阵（计价测试独立复跑，不引用别人的跑数）。

每个体系一行，四列固定：退出码 / 表内费用行写法 / 有无「规费」/ 是否回退 tj2005
外加：恒等式 check、缺项条数、抬头状态。

用法：
  python tools\\qa\\qa_matrix_3systems.py 修前
  python tools\\qa\\qa_matrix_3systems.py 修后
产物：out\\qa\\验收矩阵_<标签>_<时间戳>.md / .json
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "pricing_cli.py")
SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
QA = os.path.join(WS, "out", "qa")
SYS = ("jx-2008-2004", "jx-2013-2017", "jx-2024-pending")


def run(args: list) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")
    return subprocess.run([PY] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=WS)


def style_of(v: str) -> str:
    """费用行写法分类：数字 / 缺源 / 0.00 / 空 / 其它。

    「0.00」单列，因为它是今天争的那一类——**看起来像算出来的 0**。
    """
    s = (v or "").strip()
    if not s:
        return "空"
    if "缺源" in s or "不出数" in s:
        return "缺源"
    try:
        d = Decimal(s.replace(",", ""))
        return "0.00" if d == 0 else "数字"
    except Exception:
        return "其它"


def read_t04(path: str) -> dict:
    """读表-04：抬头状态 + 费用行原文（不改件，只读）。"""
    import openpyxl
    out = {"exists": os.path.exists(path), "header": {}, "fee_rows": [], "sheets": []}
    if not out["exists"]:
        return out
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out["sheets"] = list(wb.sheetnames)
    name = "表-04" if "表-04" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[name]
    started = False
    for row in ws.iter_rows(values_only=True):
        cells = ["" if c is None else str(c).strip() for c in row]
        if not any(cells):
            continue
        if not started:
            if "费用代号" in cells:
                started = True
                continue
            if len(cells) >= 2 and cells[0] and cells[1]:
                out["header"][cells[0]] = cells[1]
            continue
        if len(cells) >= 3 and cells[0]:
            out["fee_rows"].append([cells[0], cells[1], cells[2]])
    wb.close()
    return out


def snap() -> dict:
    """产品文件指纹：跑前跑后各取一次，跑中被改即 UNSTABLE（同基线那条纪律）。"""
    fp = {}
    for top in ("tools/pricing_cli.py", "tools/engine", "tools/model", "tools/interface"):
        p = os.path.join(WS, *top.split("/"))
        if os.path.isfile(p):
            st = os.stat(p)
            fp[top] = "%d|%d" % (int(st.st_mtime), st.st_size)
            continue
        for dp, dn, fn in os.walk(p):
            dn[:] = [d for d in dn if d not in ("__pycache__",)]
            for f in fn:
                if f.endswith(".py"):
                    q = os.path.join(dp, f)
                    st = os.stat(q)
                    fp[os.path.relpath(q, WS).replace("\\", "/")] = \
                        "%d|%d" % (int(st.st_mtime), st.st_size)
    return fp


def replay(path: str) -> int:
    """把新判据套到归档档上，证明判据**能红**（不靠复活旧代码）。

    与数据侧 B1/B2「用旧值证明新判据能红」同一手法：
    归档档里存着当时的抬头原文与 stderr 原文，判据重放即可看出当时会不会红。
    """
    import re as _re
    d = json.load(io.open(path, encoding="utf-8"))
    print("REPLAY %s（标签=%s 时刻=%s）" % (os.path.basename(path), d.get("label"),
                                           d.get("run_at")))
    print("=" * 74)
    nfail = 0
    for sid in SYS:
        c = d["systems"].get(sid)
        if not c:
            continue
        hs = (c.get("header_status_raw") or c.get("header_status") or "").strip()
        stderr = c.get("stderr") or []
        print("-- %s rc=%s 抬头=%r" % (sid, c.get("rc"), hs))
        if int(c.get("rc") or 0) != 0:
            ok = ("（" in hs and "）" in hs)
            print("   %s 抬头原因：%s" % ("OK  " if ok else "FAIL", "已带" if ok else "只给状态名，无原因"))
            nfail += 0 if ok else 1
        m = _re.search(r"表-04 抬头状态=([^\s（]+)", "\n".join(stderr))
        said = m.group(1) if m else None
        actual = hs.split("（")[0].strip()
        print("   stderr 说=%r ｜ 件里=%r" % (said, actual))
        if said in ("None", "", "null"):
            print("   FAIL stderr 与件里不符（第二个真相）")
            nfail += 1
        elif said is None:
            print("   UNVER stderr 未出现该句")
        elif said != actual:
            print("   FAIL stderr 与件里不符")
            nfail += 1
        else:
            print("   OK   一致")
    print("=" * 74)
    print("REPLAY_FAIL=%d  → %s" % (nfail, "判据能红" if nfail else "这个档当年也是绿的"))
    return 0 if nfail else 2


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--replay":
        return replay(sys.argv[2])
    label = sys.argv[1] if len(sys.argv) > 1 else "未标"
    os.makedirs(QA, exist_ok=True)
    fp0 = snap()
    work = os.path.join(QA, "验收矩阵_%s_%s" % (label, datetime.now().strftime("%Y%m%d_%H%M%S")))
    os.makedirs(work, exist_ok=True)
    rec = {"label": label, "run_at": datetime.now().isoformat(timespec="seconds"),
           "sample": SAMPLE, "work": work, "import": {}, "systems": {}}

    print("RUN_AT %s  LABEL=%s" % (rec["run_at"], label))
    print("样本 %s" % SAMPLE)
    print("=" * 78)

    # ① import（不带 --system）
    jp = os.path.join(work, "工程.json")
    cp = run([CLI, "import", SAMPLE, "--out", jp])
    data = json.load(io.open(jp, encoding="utf-8")) if os.path.exists(jp) else {}
    bills = sum(len(s.get("bills") or [])
                for u in (data.get("units") or [])
                for s in (u.get("sections") or []))
    quotas = sum(len(b.get("quotas") or [])
                 for u in (data.get("units") or [])
                 for s in (u.get("sections") or [])
                 for b in (s.get("bills") or []))
    rec["import"] = {"rc": cp.returncode, "system_id": data.get("system_id"),
                     "bills": bills, "quotas": quotas,
                     "stderr": [l for l in (cp.stderr or "").splitlines() if l.strip()]}
    print("import            rc=%s  system_id=%s  清单=%d 挂定额=%d"
          % (cp.returncode, data.get("system_id"), bills, quotas))
    print("                  stderr=%s" % (rec["import"]["stderr"] or "无"))

    # ② 三套体系各跑一次
    for sys_id in SYS:
        ox = os.path.join(work, "表04_%s.xlsx" % sys_id)
        cp = run([CLI, "price", jp, "--system", sys_id,
                  "--profession", "建筑工程", "--out", ox])
        t04 = read_t04(ox)
        rows = t04["fee_rows"]
        names = [r[1] for r in rows]
        styles = [style_of(r[2]) for r in rows]
        from collections import Counter
        sc = Counter(styles)
        # 表内费用行的写法：有没有把「没算」写成 0.00
        zero_rows = [r for r in rows if r[2] in ("0.00", "0", "0.0")]
        nonzero_rows = [r for r in rows if r[2] not in ("0.00", "0", "0.0", "")]
        stdout = [l for l in (cp.stdout or "").splitlines() if l.strip()]
        stderr = [l for l in (cp.stderr or "").splitlines() if l.strip()]
        rec["systems"][sys_id] = {
            "rc": cp.returncode,
            "out_exists": t04["exists"],
            "sheets": t04["sheets"],
            "disclosure_sheets": [s for s in t04["sheets"] if s != "表-04"],
            "header_status": t04["header"].get("状态", ""),
            "header": t04["header"],
            "fee_rows": rows,
            "zero_rows": len(zero_rows),
            "nonzero_rows": len(nonzero_rows),
            "has_guifei": any("规费" in n for n in names),
            "has_zengzhishui": any("增值税" in n for n in names),
            "stdout_head": stdout[:6],
            "stderr": stderr,
            "style_counts": dict(sc),
            "style_by_row": [[r[1], r[2], s] for r, s in zip(rows, styles)],
            "note_in_reasons": [l for l in stderr
                                if ("费用定额" in l or "基数" in l) and "缺" not in l],
        }

        # ── 写法硬判据（Chief 定：表内每个 0.00 都必须能答「算出来的 0，还是没算」）
        v = []
        st = rec["systems"][sys_id]
        if sys_id == "jx-2008-2004":
            if sc.get("缺源", 0):
                v.append("FAIL 2008 被污染：出现「缺源」写法 %d 行（它的 0.00 是算出来的 0）" % sc["缺源"])
            if sc.get("数字", 0) <= 0:
                v.append("FAIL 2008 无任何数字金额")
            if not [s for s in t04["sheets"] if s != "表-04"]:
                v.append("FAIL 2008 的 0.00 无兜底页可答（既无未计取也无缺项页）")
            if not v:
                v.append("OK 2008：数字 %d 行 / 0.00 %d 行（0.00 由「%s」页答）"
                         % (sc.get("数字", 0), sc.get("0.00", 0),
                            "、".join(s for s in t04["sheets"] if s != "表-04")))
        else:
            if sc.get("0.00", 0) or sc.get("数字", 0):
                v.append("FAIL %s 仍用 0.00/数字 冒充未算出的费用：0.00 %d 行、数字 %d 行"
                         % (sys_id, sc.get("0.00", 0), sc.get("数字", 0)))
            if sc.get("缺源", 0) != len(rows):
                v.append("FAIL %s 只有 %d/%d 行写了「缺源·不出数」"
                         % (sys_id, sc.get("缺源", 0), len(rows)))
            if not v:
                v.append("OK %s：%d 行全部「缺源·不出数」" % (sys_id, len(rows)))
        st["write_verdict"] = v

        # ── 抬头两条（Chief 2026-11-18 派工：这两条现在应为红）
        hs = (t04["header"].get("状态") or "").strip()
        # ① 抬头必须带原因（不能只给一个状态名）
        has_reason = ("（" in hs and "）" in hs)
        # ② stderr 里报的「表-04 抬头状态=X」必须与件里的值一致（不许第二个真相）
        import re as _re
        m = _re.search(r"表-04 抬头状态=([^\s（]+)", "\n".join(stderr))
        said = m.group(1) if m else None
        # 件里状态可能带原因后缀，取状态名部分比
        actual = hs.split("（")[0].strip()
        st["header_status_raw"] = hs
        st["header_has_reason"] = has_reason
        st["stderr_said_header"] = said
        st["header_name"] = actual
        hv = []
        if int(cp.returncode) != 0:
            hv.append(("OK " if has_reason else "FAIL ") +
                      "抬头原因：%s（rc=%s 必须带原因，同一件事不许两种形态）"
                      % (repr(hs) if not has_reason else "已带", cp.returncode))
        if said is None:
            hv.append("UNVER stderr 未出现「表-04 抬头状态=」，无从比对")
        elif said in ("None", "", "null"):
            hv.append("FAIL stderr 报「抬头状态=%s」，件里实际是「%s」——第二个真相" % (said, actual))
        elif said != actual:
            hv.append("FAIL stderr 报「抬头状态=%s」，件里实际是「%s」" % (said, actual))
        else:
            hv.append("OK stderr 与件里抬头一致（%s）" % actual)
        st["header_verdict"] = hv
        print("-" * 78)
        print("%-16s rc=%s  表=%s  抬头状态=%s" % (sys_id, cp.returncode,
                                                 "有" if t04["exists"] else "无",
                                                 t04["header"].get("状态", "")))
        print("   表内费用行：%s" % ("；".join("%s %s=%s" % tuple(r) for r in rows) or "（无）"))
        print("   含规费=%s ｜ 0.00 行 %d 个 ｜ 非 0 行 %d 个"
              % (rec["systems"][sys_id]["has_guifei"], len(zero_rows), len(nonzero_rows)))
        print("   stderr=%s" % (stderr[:2] or "无"))

    # ③ 是否回退 tj2005：2013/2024 出现任何可追溯到 2004 定额的金额即为回退
    a2008 = rec["systems"]["jx-2008-2004"]
    for sys_id in ("jx-2013-2017", "jx-2024-pending"):
        cur = rec["systems"][sys_id]
        leaked = [r for r in cur["fee_rows"] if r[2] not in ("0.00", "0", "0.0", "")]
        cur["fallback_tj2005"] = bool(leaked)
        cur["fallback_evidence"] = leaked
    rec["systems"]["jx-2008-2004"]["fallback_tj2005"] = None

    print("=" * 78)
    print("2008 主线条：总造价=%s ｜ check=%s"
          % (next((r[2] for r in a2008["fee_rows"] if r[0] in ("M", "总造价")), "?"),
             "见表"))

    # ⑤ 措辞一致性（必须在落盘前算，否则进不了 json）
    def _reason_of(recs, sid):
        hs = (recs.get(sid, {}).get("header_status_raw")
              or recs.get(sid, {}).get("header_status") or "")
        return hs.split("（", 1)[1].rstrip("）") if "（" in hs else None
    r13, r24 = _reason_of(rec["systems"], "jx-2013-2017"), _reason_of(rec["systems"], "jx-2024-pending")
    rec["header_reason_consistency"] = {"jx-2013-2017": r13, "jx-2024-pending": r24,
                                        "same": (r13 is not None and r13 == r24)}

    # ④ 落盘
    fp1 = snap()
    changed = sorted(k for k in set(fp0) | set(fp1) if fp0.get(k) != fp1.get(k))
    rec["changed_during_run"] = changed
    rec["stable"] = not changed
    rec["verdict"] = ("版本记录可用" if not changed
                      else "**跑中被改，此档不作版本记录**：%s" % "、".join(changed[:5]))
    print("跑中改动 %d 个产品文件 → %s" % (len(changed), rec["verdict"]))
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    js = os.path.join(QA, "验收矩阵_%s_%s.json" % (label, ts))
    with io.open(js, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    md = os.path.join(QA, "验收矩阵_%s_%s.md" % (label, ts))
    L = []
    L.append("# 三套体系验收矩阵（%s）\n" % label)
    L.append("- 跑数时刻：%s（我实跑，不引用别人的跑数）" % rec["run_at"])
    L.append("- 样本：`%s`" % SAMPLE)
    L.append("- import（不带 `--system`）：rc=%s ｜ system_id=%s ｜ 清单 %d ｜ 挂定额 %d"
             % (rec["import"]["rc"], rec["import"]["system_id"], bills, quotas))
    L.append("- import stderr：%s\n" % ("；".join(rec["import"]["stderr"]) or "无"))
    L.append("- 跑中改动产品文件 %d 个 → **%s**\n" % (len(changed), rec["verdict"]))
    L.append("| 体系 | 退出码 | 费用行写法（判据） | 表内费用行金额 | 含「规费」 | 回退 tj2005 | 抬头状态 | 0.00 的兜底页 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for sys_id in SYS:
        c = rec["systems"][sys_id]
        sc = c["style_counts"]
        style = "数字 %d／0.00 %d／缺源 %d／空 %d" % (sc.get("数字", 0), sc.get("0.00", 0),
                                                     sc.get("缺源", 0), sc.get("空", 0))
        vals = "；".join("%s=%s" % (r[0], r[2]) for r in c["fee_rows"]) or "（无费用行）"
        fb = "—（本体系即 2004）" if sys_id == "jx-2008-2004" else \
            ("**是**" if c.get("fallback_tj2005") else "否")
        dsc = "、".join(c["disclosure_sheets"]) or "无"
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                 % (sys_id, c["rc"], style, vals, "是" if c["has_guifei"] else "否", fb,
                    c["header_status"] or "—", dsc))
    L.append("")
    L.append("### 写法硬判据\n")
    for sys_id in SYS:
        for line in rec["systems"][sys_id]["write_verdict"]:
            L.append("- **%s** %s" % (sys_id, line))
    L.append("")
    L.append("### 抬头硬判据（带原因 ／ stderr 与件一致）\n")
    for sys_id in SYS:
        for line in rec["systems"][sys_id]["header_verdict"]:
            L.append("- **%s** %s" % (sys_id, line))
    L.append("")
    # 同一事实必须同一措辞：2013 与 2024 都因「取不到任何定额价」失败时，原因文本必须相同
    hrc = rec["header_reason_consistency"]
    L.append("- **措辞一致性** %s 2013=%r ／ 2024=%r"
             % ("OK" if hrc["same"] else "FAIL 同一件事两种形态",
                hrc["jx-2013-2017"], hrc["jx-2024-pending"]))
    L.append("")
    for sys_id in SYS:
        c = rec["systems"][sys_id]
        L.append("## %s\n" % sys_id)
        L.append("- rc=%s ｜ 产出件=%s ｜ 表页=%s"
                 % (c["rc"], "有" if c["out_exists"] else "无", c["sheets"]))
        L.append("- 表内费用行 %d 行：其中 `0.00` **%d** 行、非 0 **%d** 行"
                 % (len(c["fee_rows"]), c["zero_rows"], c["nonzero_rows"]))
        L.append("- stderr：%s" % ("；".join(c["stderr"][:3]) or "无"))
        L.append("- stdout：%s" % ("；".join(c["stdout_head"][:3]) or "无"))
        L.append("")
    with io.open(md, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("产物 %s / %s" % (os.path.basename(md), os.path.basename(js)))
    print("工作目录 %s" % work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
