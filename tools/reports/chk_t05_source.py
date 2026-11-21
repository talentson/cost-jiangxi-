# -*- coding: utf-8 -*-
"""表-05 来源行门禁：每条命中必须能凭「来源行」回到库内唯一一行；命中行分层须与页属性一致。

判据（0=通过 1=不合格 2=缺件）：
  S1 每条 可算/可算（换算） 行都有非空「来源行」，且形如 `id=<数字>｜期次=…`
  S2 来源行里的 id 在 info_price 内存在，且 期次/页/城市/口径与该行一致（唯一性回溯）
  S3 明细区之外（汇总区 A1–A6）数值未被本列改动：A5 里的「可算 N 行」与可算行数一致
  S4 若 `_gate\\L3L4_列名城市映射.csv` 存在：命中行 `PROVINCE_全省` 但该页被判为非全省表
     → 必须已登记进 `_gate\\SCOPE_SUSPECT.csv`；文件不存在 → 该条 SKIP 并写明
用法：python tools\\reports\\chk_t05_source.py [xlsx 路径]
"""
import csv
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
XLSX = (sys.argv[1] if len(sys.argv) > 1 else
        os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out",
                     "表-05_主要材料及价差_合盛路.xlsx"))
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
GATE = os.path.join(WS, "out", "信息价", "_gate")
MAPF = os.path.join(GATE, "L3L4_列名城市映射.csv")
SUSP = os.path.join(GATE, "SCOPE_SUSPECT.csv")
OK, BAD, SKIP = [], [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-56s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def ins(row):
    """命中判据：同期信息价格必须是**数字**；文字占位（无同期/待核实/本市无该档/无用量）一律不算命中。"""
    v = row.get("info_price")
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):          # xlsx 里金额可能落成文本，纯数字文本算命中
        return bool(re.match(r"^-?\d+(\.\d+)?$", v.strip().replace(",", "")))
    return False


def main():
    if not os.path.exists(XLSX):
        print("MISSING %s" % XLSX)
        return 2
    from openpyxl import load_workbook
    sh = load_workbook(XLSX).active
    HEAD = "来源行（id｜期次｜页｜seq｜city｜scope）"
    # 表头行**按内容定位**，不写死 row=7：
    # 2026-11-19 实测该文件说明行有 6 行、表头在第 7 行，但表-05 的说明/抬头行数改过几次；
    # 一旦行数变，「row=7」会静默读到数据行，判据仍然"通过"——这是按行位取数的典型失效。
    hdr = None
    for r in range(1, min(sh.max_row, 30) + 1):
        vals = [str(sh.cell(row=r, column=c).value) for c in range(1, 16)]
        if HEAD in vals:
            hdr, heads = r, vals
            break
    if hdr is None:
        chk("S0 明细页含「来源行」列（表头按内容定位）", False,
            "前 30 行内找不到该列名")
        print("T05_SOURCE_CHECK=FAIL 无来源行列")
        return 1
    chk("S0 表头按内容定位成功（在第 %d 行）" % hdr, True)
    col = heads.index(HEAD) + 1

    rows, blank, badfmt = [], [], []
    for r in range(hdr + 1, sh.max_row + 1):
        name = sh.cell(row=r, column=3).value
        if not name or str(name).startswith("合计"):
            continue
        price_cell = sh.cell(row=r, column=8).value
        src = sh.cell(row=r, column=col).value
        if not ins({"info_price": price_cell}):
            continue
        rows.append((r, name, src))
        if not src or str(src).strip() in ("", "—"):
            blank.append(name)
        elif not re.match(r"^id=\d+｜期次=\S+｜p\d+｜seq=\S+｜\S+｜\S+$", str(src)):
            badfmt.append((name, src))

    chk("S1 每条命中都有非空「来源行」", not blank, "缺：%s" % blank[:5])
    chk("S2 来源行格式 `id=…｜期次=…｜p…｜seq=…｜city｜scope`", not badfmt,
        "格式异常：%s" % badfmt[:3])

    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    mism = []
    for _r, name, src in rows:
        m = re.match(r"^id=(\d+)｜期次=(\S+)｜p(\d+)｜seq=(\S+)｜(\S+)｜(\S+)$", str(src))
        if not m:
            continue
        rid, issue, page, seq, city, scope = m.groups()
        got = con.execute("select issue,page,city,price_scope from info_price where id=?",
                          (rid,)).fetchone()
        if not got:
            mism.append((name, "id 不存在 %s" % rid))
        elif (str(got[0]), str(got[1]), str(got[2]), str(got[3])) != (issue, page, city, scope):
            mism.append((name, "回查不一致 %s vs %s" % ((issue, page, city, scope), got)))
    con.close()
    chk("S3 来源行可回溯到库内唯一一行且四项一致", not mism, "不一致：%s" % mism[:3])

    a5 = str(sh["A5"].value or "")
    m = re.search(r"可算 (\d+) 行", a5)
    chk("S4 汇总区未受新列影响（A5 可算行数 = 命中行数）",
        bool(m) and int(m.group(1)) == len(rows),
        "A5=%s / 明细命中 %d" % (m.group(1) if m else "-", len(rows)))

    # S6 明细区必须逐行展开（防「循环不递增 → 材料全挤在第 8 行」这类回归）。
    # 只数**连续明细块**：从第 8 行起直到首个空名行/合计行；块后可以有换算明细等其它区块。
    detail = []
    for r in range(8, sh.max_row + 1):
        nm = sh.cell(row=r, column=3).value
        first = sh.cell(row=r, column=1).value
        if nm is None or str(nm).strip() == "" or str(first).startswith("合计"):
            break
        detail.append(nm)
    chk("S6 明细块连续且行数 ≥90（坍缩回归：只有 1 行即红）",
        len(detail) >= 90, "连续明细行数 %d（阈值 90）" % len(detail))

    if os.path.isfile(MAPF):
        with open(MAPF, encoding="utf-8-sig") as fh:
            mp = list(csv.DictReader(fh))
        CITY_VERDICTS = ("CITY", "CITY_TABLE", "单市表", "县市表", "县区表", "城市表")
        verdict = {}
        for e in mp:
            page = str(e.get("页") or e.get("page") or "").strip()
            per = str(e.get("期次") or "").strip()
            v = str(e.get("判定") or "").strip().upper()
            if page:
                verdict[(per, page)] = v
        judged = [v for v in verdict.values() if v and v != "UNKNOWN"]
        if not judged:
            SKIP.append("S5 L3L4 映射表判定全为 UNKNOWN（无 OCR 词流），分层校验跳过")
            print("%-56s SKIP 映射表判定全为 UNKNOWN" % "S5 全省层页属性校验")
        else:
            reg = set()
            if os.path.isfile(SUSP):
                with open(SUSP, encoding="utf-8-sig") as fh:
                    for e in csv.DictReader(fh):
                        reg.add(str(e.get("source_id") or ""))
            miss = []
            for _r, n, s in rows:
                if "PROVINCE_全省" not in str(s):
                    continue
                m2 = re.search(r"期次=(\S+?)｜p(\d+)｜", str(s))
                m3 = re.search(r"id=(\d+)", str(s))
                if not (m2 and m3):
                    continue
                per, page = m2.group(1), m2.group(2)
                v = verdict.get((per, page)) or verdict.get(("", page)) or ""
                if v in CITY_VERDICTS and m3.group(1) not in reg:
                    miss.append((n, s))
            chk("S5 全省层命中行的页属性与口径一致（或已登记 SCOPE_SUSPECT）", not miss,
                "未登记：%s" % miss[:3])
    else:
        SKIP.append("S5 缺 %s，分层页属性校验跳过" % os.path.basename(MAPF))
        print("%-56s SKIP 缺 %s" % ("S5 全省层页属性校验", os.path.basename(MAPF)))

    print()
    print("T05_SOURCE_CHECK=%s (%d 过 / %d 红 / %d 跳过)"
          % ("PASS" if not BAD else "FAIL:" + ",".join(BAD), len(OK), len(BAD), len(SKIP)))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
