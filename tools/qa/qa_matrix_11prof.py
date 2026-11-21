# -*- coding: utf-8 -*-
"""11 专业组价矩阵（Chief 2026-11-19 派工：原 6 + 新 5，每专业三项）。

每专业三项判据：
  A 能出件        rc=0 且表-04 存在
  B cross_lib_hits 为空   （非空 = 用了别库的价，等于没接通）
  C 金额**自洽**（不是金额正确）  人工项 = 人工费 ÷ 单位系数 × 清单量
     ★ 期望值来源＝**引擎自己的换算规则**，没有外部锚 ⇒ 只能证「引擎与我的重述一致」。
       2026-11-19 实测：引擎把单位系数除了两次，本判据全程绿灯。

取样规则：**用该专业自己映射库里的编号**（否则 B 必然不空，测不出"接通"）。
「可用编号」在四条件（编号非空/基价>0/名称含汉字/非标记）之外，
**再加一条排除乱码**——2026-11-19 实测 sz2006 的 30 条"可用"名称全是
`烫烫B濦`/`櫃櫃祦@`/`\\徛踅楡` 这类 GBK 误解码残留，四条件口径会把它算成可用。

只读；不改产品代码。
"""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

from tools.engine.pricing import PROFESSION_LIB, price_project      # noqa: E402
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit  # noqa: E402
from tools.pricing_cli import project_to_dict                        # noqa: E402

PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "pricing_cli.py")
DB = os.path.join(WS, "out", "sjms_quota.sqlite")
QA = os.path.join(WS, "out", "qa")
Q = Decimal("0.01")

CJK = re.compile(r"[\u4e00-\u9fff]")
MARK = re.compile(r"^J?基价$|^台班$")
# 乱码判据（2026-11-19 加强）：名称只允许 CJK + 常见中文标点/数字/斜杠，
# 出现任何 ASCII 字母或其他符号即判乱码。
# 起因：第一版只挡 [烫櫃瓽徛醶甗旲蕘曌] 与 [@\^~{}<>|#]，于是
#   `烫烫B濦`（含 B）、`呺Q高烜`（含 Q）都漏过去了，sz2006 的乱码条目被当成可用。
ALLOWED_EXTRA = set("（）()、，。·-～/%+　 ")
def name_ok(n: str) -> bool:
    s = (n or "").strip()
    if not s or not CJK.search(s):
        return False
    if MARK.match(s):
        return False
    for ch in s:
        if CJK.match(ch) or ch.isdigit() or ch in ALLOWED_EXTRA:
            continue
        return False                     # ASCII 字母 / @ \ ^ 等一律出局
    return True

# 本章样例前缀（数据侧 01 §47.7 那张表）
CHAPTER = {
    "桩基工程": "A2-",
    "金属结构制作安装工程": "A6-",
    "混凝土木构件制作安装工程": "A4-",   # A4 + A5 两章，先取 A4
    "人工大型土石方工程": "A1-",
    "机械大型土石方工程": "A1-",
}
# 指定取样（Chief 的 K1 表给的编号；机械土石方必须用 A1-100：
# 单位系数 1000，1 m³ → 定额量 0.001，正是引擎 q2→q6 修的那个"静默归零"坑）
SAMPLE_OVERRIDE = {
    "机械大型土石方工程": "A1-100",
}

ALL11 = ["建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程", "园林绿化工程",
         "桩基工程", "金属结构制作安装工程", "混凝土木构件制作安装工程",
         "人工大型土石方工程", "机械大型土石方工程"]


def dec(v):
    return Decimal(str(v if v is not None else 0)).quantize(Q, rounding=ROUND_HALF_UP)


def sample_for(lib: str, prefix: str | None = None):
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute("select 编号,名称,基价,单位系数,人工费,材料费,机械费 "
                           "from quota where 库=?", (lib,)).fetchall()
    finally:
        con.close()
    ok, garbled, nocost = [], 0, 0
    for r in rows:
        n = (r["名称"] or "").strip()
        code = (r["编号"] or "").strip()
        if not code or float(r["基价"] or 0) <= 0:
            continue
        if prefix and not code.startswith(prefix):
            continue
        if not name_ok(n):               # ← 加强后的乱码判据
            garbled += 1
            continue
        if dec(r["单位系数"]) == 0:      # 系数 0 = 补零占位，不该拿来当样例
            nocost += 1
            continue
        ok.append(r)
    return (ok[0] if ok else None), len(ok), garbled, nocost


def mk(code: str) -> Project:
    b = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                 qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    b.quotas.append(QuotaItem(no=code, name="", unit="", qty=Decimal("100"),
                              price=Decimal("0"), amount=Decimal("0")))
    return Project(name="11专业矩阵", units=[Unit(name="U", sections=[
        Section(name="S", bills=[b])])])


def run_cli(prof: str, code: str, work: str):
    p = mk(code)
    p.system_id = "jx-2008-2004"
    jp = os.path.join(work, "%s.json" % prof)
    io.open(jp, "w", encoding="utf-8").write(
        json.dumps(project_to_dict(p), ensure_ascii=False))
    ox = os.path.join(work, "%s.xlsx" % prof)
    for f in (ox,):
        if os.path.exists(f):
            os.remove(f)
    env = dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")
    cp = subprocess.run([PY, CLI, "price", jp, "--system", "jx-2008-2004",
                         "--profession", prof, "--out", ox],
                        capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    status = ""
    if os.path.exists(ox):
        import openpyxl
        wb = openpyxl.load_workbook(ox, read_only=True, data_only=True)
        ws = wb["表-04"]
        for row in ws.iter_rows(values_only=True):
            cs = ["" if c is None else str(c).strip() for c in row]
            if len(cs) >= 2 and cs[0] == "状态":
                status = cs[1]
                break
        wb.close()
    return cp.returncode, os.path.exists(ox), status, (cp.stderr or "")


def main() -> int:
    work = os.path.join(QA, "_m11_%s" % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(work, exist_ok=True)
    print("RUN_AT %s ｜ PROFESSION_LIB %d 条"
          % (__import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             len(PROFESSION_LIB)))
    print("=" * 108)
    print("%-24s %-8s %-10s %-6s %-6s %-30s %-8s %s"
          % ("专业", "映射库", "取样编号", "rc", "出件", "状态", "跨库", "金额复算"))
    print("-" * 108)
    rows_out, bad = [], []
    for prof in ALL11:
        lib = PROFESSION_LIB.get(prof)
        if lib is None:
            print("%-24s %-8s %s" % (prof, "—", "未映射（PROFESSION_LIB 未配置）→ A/B/C 均无法判"))
            rows_out.append({"专业": prof, "映射库": None, "结论": "未映射"})
            continue
        smp, n_ok, n_gar, n_nocost = sample_for(lib, CHAPTER.get(prof))
        forced = SAMPLE_OVERRIDE.get(prof)
        if forced:
            con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
            con.row_factory = sqlite3.Row
            try:
                smp = con.execute("select 编号,名称,基价,单位系数,人工费,材料费,机械费 "
                                  "from quota where 库=? and 编号=? limit 1",
                                  (lib, forced)).fetchone()
            finally:
                con.close()
        if smp is None:
            print("%-24s %-8s %s" % (prof, lib,
                                     "该库（%s）无可用编号：可用 0 ｜ 排除乱码 %d ｜ 排除系数0 %d"
                                     % (CHAPTER.get(prof) or "全库", n_gar, n_nocost)))
            rows_out.append({"专业": prof, "映射库": lib, "结论": "库无可用编号",
                             "乱码": n_gar, "系数0": n_nocost})
            bad.append((prof, "库无可用编号（乱码 %d / 系数0 %d）" % (n_gar, n_nocost)))
            continue
        code = smp["编号"]
        rc, exists, status, stderr = run_cli(prof, code, work)
        res = price_project(mk(code), system_id="jx-2008-2004", profession=prof)
        hits = list(getattr(res, "cross_lib_hits", None) or [])
        # C 金额复算：人工项 = 人工费 ÷ 单位系数 × 清单量
        f = dec(smp["单位系数"]) if dec(smp["单位系数"]) != 0 else Decimal("1")
        expect_a1 = (dec(smp["人工费"]) / f * Decimal("100")).quantize(Q, rounding=ROUND_HALF_UP)
        got_a1 = res.fee.get("A1")
        ok_c = (got_a1 == expect_a1)
        ok_a = (rc == 0 and exists)
        ok_b = (hits == [])
        # D：zero_assumed 非空 ⇒ 状态不得为「可用」（Chief 2026-11-19 采纳的收口标准）
        zs = list(getattr(res, "zero_assumed", None) or [])
        ok_d = not (zs and res.status == "可用")
        mark = lambda b: "OK" if b else "**红**"
        print("%-24s %-8s %-10s %-6s %-6s %-30s %-8s %s"
              % (prof, lib, code, rc, "有" if exists else "无", (status or "—")[:30],
                 "空" if ok_b else "非空%d" % len(hits),
                 "OK(%s=%s)" % ("A1", got_a1) if ok_c else "**红**(期望%s/得%s)"
                 % (expect_a1, got_a1)))
        if not ok_a:
            bad.append((prof, "A 不能出件 rc=%s" % rc))
        if not ok_b:
            bad.append((prof, "B 跨库 %s" % hits[:1]))
        if not ok_c:
            bad.append((prof, "C 金额复算不符 期望%s 得%s" % (expect_a1, got_a1)))
        if not ok_d:
            bad.append((prof, "D zero_assumed 非空(%d 项)却落成「可用」" % len(zs)))
        rows_out.append({"专业": prof, "映射库": lib, "取样": code, "rc": rc,
                         "出件": exists, "状态": status, "cross_lib_hits": hits,
                         "期望A1": str(expect_a1), "实得A1": str(got_a1),
                         "A": ok_a, "B": ok_b, "C": ok_c, "D": ok_d,
                         "zero_assumed": zs,
                         "stderr": [l for l in stderr.splitlines() if l.strip()][:2]})

    print("=" * 108)
    print("判据效力：A/B/D 为结构性；C 为**自洽性检查**（期望值来源＝引擎规则，无外部锚），\n          不计入「金额正确」。见 out\\qa\\判据效力分级_20261119.md")
    print("红项 %d 条：" % len(bad))
    for p, w in bad:
        print("   %-24s %s" % (p, w))
    out = os.path.join(QA, "11专业矩阵_%s.json"
                       % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S"))
    json.dump(rows_out, io.open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("产物 %s" % os.path.basename(out))
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
