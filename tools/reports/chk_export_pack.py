# -*- coding: utf-8 -*-
r"""导出包门禁：扫 `out\reports\export_pack\*.xlsx`，逐份验出表规格（阶段 4 Task 4.2）。

判据（每条都对应一句规格，不是为了好看）：
  E1  三个必备页在：表-04 / 表-08 / 表-09
  E2  2013 / 2017 / 2024 件：表-04「状态」必须含「待核实」，且不得出现「可用」「审定」
  E3  缺项件（出表说明「总造价能否采信」= 不能）：表-04 的金额格必须是「缺源·不出数」，
      不得是 0 或空 —— 写 0.00 会被读成「算过了，结果是 0」
  E4  出表说明的「原因（与接口同一来源）」与表-04 状态括注**不矛盾**：缺项件原因不得为空
  E5  表-09 不得出现人材机列（本次组价未按子目提供），且表尾必须有「未由本次组价按子目提供」的注

用法：
    python tools\reports\chk_export_pack.py [--dir DIR]
退出码：0=PASS / 1=有红 / 2=用法错误
"""
from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import load_workbook

try:                                    # 作为脚本直接跑：脚本目录已在 sys.path
    from argv_strict import parse as parse_strict
except ImportError:                     # 作为包导入（pytest）
    from tools.reports.argv_strict import parse as parse_strict

MISSING = "缺源·不出数"
PENDING = "待核实"
FORBIDDEN = ("可用", "审定")
PENDING_CALIBERS = ("2013", "2017", "2024")
DEFAULT_DIR = Path("out") / "reports" / "export_pack"

OK: list[str] = []
BAD: list[str] = []


def _kv(ws, col_key=1, col_val=2, limit=40) -> dict:
    out = {}
    for r in range(1, min(ws.max_row, limit) + 1):
        k = ws.cell(r, col_key).value
        if isinstance(k, str) and k.strip():
            out[k.strip()] = ws.cell(r, col_val).value
    return out


def check_one(path: Path) -> None:
    tag = path.name
    wb = load_workbook(path)
    try:
        names = set(wb.sheetnames)
        for need in ("表-04", "表-08", "表-09"):
            if need not in names:
                BAD.append("E1 %s 缺页 %s（现有 %s）" % (tag, need, ",".join(wb.sheetnames)))
                return

        t04 = _kv(wb["表-04"])
        caliber = str(t04.get("口径") or t04.get("计价口径") or "")
        status = str(t04.get("状态") or "")
        note = _kv(wb["出表说明"], limit=20) if "出表说明" in names else {}
        can_use = str(note.get("总造价能否采信") or "")
        reason = str(note.get("原因（与接口同一来源）") or "")

        if caliber in PENDING_CALIBERS:
            if PENDING not in status:
                BAD.append("E2 %s 口径 %s 状态未含「待核实」：%r" % (tag, caliber, status))
            hit = [w for w in FORBIDDEN if w in status]
            if hit:
                BAD.append("E2 %s 抬头出现禁用词 %s：%r" % (tag, "/".join(hit), status))
        else:
            OK.append("E2 %s 口径 %s（非待核实口径，按 result.status）" % (tag, caliber or "未标"))

        if can_use == "不能":
            money_cells = [t04.get(k) for k in ("分部分项", "措施", "其他", "规费", "税金", "总造价")]
            money_cells = [v for v in money_cells if v is not None]
            zero = [v for v in money_cells if isinstance(v, (int, float)) and float(v) == 0.0]
            blank = [v for v in money_cells if v == ""]
            if not money_cells:
                BAD.append("E3 %s 缺项件找不到金额行（表-04 布局变了？）" % tag)
            if zero or blank:
                BAD.append("E3 %s 缺项件的金额格出现 0/空 %s —— 必须写「%s」"
                           % (tag, (zero + blank)[:3], MISSING))
            if reason in ("", "（无）"):
                BAD.append("E4 %s 缺项件却没写出原因（接口与抬头必须同源）" % tag)
        else:
            OK.append("E3 %s 总造价能否采信=%s（不适用缺源判据）" % (tag, can_use or "未标"))

        ws9 = wb["表-09"]
        text9 = "\n".join(str(c.value) for row in ws9.iter_rows() for c in row if c.value is not None)
        for col in ("人工费", "材料费", "机械费"):
            if col in text9:
                BAD.append("E5 %s 表-09 出现人材机列「%s」（本次组价未按子目提供）" % (tag, col))
        if "未由本次组价按子目提供" not in text9:
            BAD.append("E5 %s 表-09 缺表尾注（人材机组成未提供）" % tag)

        # E6 披露与事实不许矛盾：已取到价的件，抬头不得说「未取到任何定额价」
        pair = str(note.get("清单子目数 / 已取到价") or "")
        priced = 0
        if "/" in pair:
            try:
                priced = int(pair.split("/")[1].strip())
            except ValueError:
                priced = 0
        if priced > 0 and "未取到任何定额价" in status:
            BAD.append("E6 %s 已取到价 %d 条，抬头却写「未取到任何定额价」：%r"
                       % (tag, priced, status))
        else:
            OK.append("E6 %s 披露与事实一致（已取到价 %d 条 / 抬头 %r）" % (tag, priced, status[:24]))
    finally:
        wb.close()


def _mk(path: Path, *, caliber: str, status: str, can_use: str, reason: str,
        money=0.0, t09_note: bool = True, priced: str = "1 / 0") -> None:
    """造一份最小件（自测用）：只放判据要看的那几格。"""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "表-04"
    ws.append(["口径", caliber])
    ws.append(["状态", status])
    for k in ("分部分项", "措施", "其他", "规费", "税金", "总造价"):
        ws.append([k, money])
    wb.create_sheet("表-08").append(["序号", "项目编码", "合价"])
    w9 = wb.create_sheet("表-09")
    w9.append(["序号", "定额编号", "合价"])
    w9.append(["注：人材机组成未由本次组价按子目提供，本表不设该列。"] if t09_note else ["（无注）"])
    n = wb.create_sheet("出表说明")
    n.append(["总造价能否采信", can_use])
    n.append(["原因（与接口同一来源）", reason])
    n.append(["清单子目数 / 已取到价", priced])
    wb.save(path)
    wb.close()


def selftest() -> int:
    """五个反例必须全红 —— 门禁自己不验一遍，等于没有门禁。"""
    import tempfile
    global OK, BAD
    cases = [
        ("2013 抬头写「可用」", dict(caliber="2013", status="可用", can_use="能", reason=""), 0),
        ("2013 抬头缺待核实", dict(caliber="2013", status="正常", can_use="能", reason=""), 0),
        ("缺项件金额写 0", dict(caliber="2013", status="待核实（未取到价）", can_use="不能",
                          reason="缺定额价", money=0.0), 0),
        ("缺项件无原因", dict(caliber="2013", status="待核实（未取到价）", can_use="不能",
                        reason="（无）", money="缺源·不出数"), 0),
        ("表-09 缺表尾注", dict(caliber="2008", status="可用", can_use="能", reason="",
                          t09_note=False), 0),
        ("已取到价却写「未取到任何定额价」",
         dict(caliber="2013", status="待核实（该体系未取到任何定额价）", can_use="不能",
              reason="缺源组成项：税金", money="缺源·不出数", priced="3 / 3"), 0),
    ]
    fails = 0
    with tempfile.TemporaryDirectory() as td:
        for i, (label, kw, _x) in enumerate(cases):
            p = Path(td) / ("case%d.xlsx" % i)
            _mk(p, **kw)
            OK.clear(); BAD.clear()
            check_one(p)
            if BAD:
                print("  ✓ 反例%d 抓到：%s" % (i + 1, label))
            else:
                print("  ✗ 反例%d 漏掉：%s" % (i + 1, label))
                fails += 1
        # 正例：合法的 2013 待核实件必须通过
        p = Path(td) / "good.xlsx"
        _mk(p, caliber="2013", status="待核实", can_use="不能", reason="缺定额价",
            money="缺源·不出数")
        OK.clear(); BAD.clear()
        check_one(p)
        if BAD:
            print("  ✗ 正例被误杀：%s" % BAD[:2]); fails += 1
        else:
            print("  ✓ 正例通过：2013 待核实件")
    print("EXPORT_PACK_SELFTEST=%s fail=%d" % ("PASS" if not fails else "FAIL", fails))
    return 0 if not fails else 1


def main(path: Path) -> int:
    if not path.exists():
        print("EXPORT_PACK_CHECK=FAIL 目录不存在：%s" % path)
        print("用法：python tools\\reports\\chk_export_pack.py [--dir DIR] [--selftest]")
        return 1
    files = sorted(path.glob("*.xlsx"))
    if not files:
        print("EXPORT_PACK_CHECK=SKIP 目录内无 xlsx：%s" % path)
        return 0
    for f in files:
        check_one(f)
    print("EXPORT_PACK_CHECK=%s files=%d pass=%d fail=%d"
          % ("PASS" if not BAD else "FAIL", len(files), len(OK), len(BAD)))
    for line in OK:
        print("  OK   " + line)
    for line in BAD:
        print("  RED  " + line)
    print("效力：自洽性检查（件内抬头与缺源写法的规格符合）——不证明金额算得对；"
          "金额是否正确由定价链路自己的判据负责。")
    return 0 if not BAD else 1


if __name__ == "__main__":
    opt = parse_strict(sys.argv[1:], {"--dir": 1, "--selftest": 0},
                       usage="chk_export_pack.py [--dir DIR] [--selftest]")
    if opt.get("--selftest"):
        sys.exit(selftest())
    sys.exit(main(Path(opt.get("--dir") or DEFAULT_DIR)))
