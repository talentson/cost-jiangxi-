# -*- coding: utf-8 -*-
"""表-09 官方 RPT 模板对照判据：含风险 vs 不含风险，差的是「两整行」而非列。

为什么要有它（2026-11-19）：
  块 A 原想靠两份 xls 比金额，但 xls 一直没到。改为直接对照官方 RPT 模板——
  这两份 RPT 并未加密：外层 ZIP → 内层 ZIP → UTF-8 XML（`flag_bits` 全 0）。
  一次人工对照得出的结论必须固化成判据，否则下次只能再人工看一遍。

判据（三条，任一不符即红）：
  ① 两份 `DetailGrid` 的 `ColCount` 相同，且 `RowCount` 相差恰为 2；
  ② 多出的那两行 `c0 == '风险费用'`，且**只有 c9、c10 非空**（单价段 c4–c7 必须为空）；
  ③ c9/c10 的公式必须分别是 MaterialRiskAmount / MachineRiskAmount 除以清单工程量，
     且除零兜底写成 `IIF(Quantity=0,1,Quantity)`（官方模板自己防的，别改成跳过）。

刻意不判的事：**「风险费进不进综合单价」**。小计行不引用风险费、综合单价直接取
`[所有清单措施.Rate]` 字段，模板层判不了——谁判谁在编。

用法：python tools\\reports\\chk_t09_rpt_templates.py [--pair A.RPT B.RPT]
  --pair 用来做反例（证明判据能红）：默认比对含风险 / 不含风险。

退出码：0=符合；1=不符（打印差在哪）；2=用法/环境错误（模板缺失或解不开）。
"""
from __future__ import annotations

import io
import os
import sys
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

RPT_DIR = r"D:\Program Files (x86)\GrandSoft\数据库\江西\报表\GBQ4\12清单"
PAIR = ("表-09 综合单价分析表.RPT", "表-09 综合单价分析表（不含风险）.RPT")
RISK_ROW_NAME = "风险费用"
RISK_COLS = (9, 10)
MUST_BE_EMPTY = (1, 2, 3, 4, 5, 6, 7, 8, 11)

OK, BAD = [], []


def _norm(v):
    """静态文字的 Value 带字面单引号（'风险费用'），表达式不带；比较前统一去掉。"""
    t = (v or "").strip()
    if len(t) >= 2 and t[0] == t[-1] == "'":
        t = t[1:-1]
    return t.strip()


def chk(name, cond, detail=""):
    if cond:
        OK.append(name)
        print("%-62s PASS" % name)
    else:
        BAD.append(name)
        print("%-62s FAIL %s" % (name, detail))


def unwrap(path):
    """三层：外层 ZIP → 内层 ZIP → XML 字节。任何一层不是 ZIP 就说明格式变了。"""
    raw = open(path, "rb").read()
    if raw[:2] != b"PK":
        raise ValueError("外层不是 ZIP（头 %s）" % raw[:2].hex())
    z = zipfile.ZipFile(io.BytesIO(raw))
    inner = z.read(z.infolist()[0])
    if inner[:2] != b"PK":
        raise ValueError("内层不是 ZIP（头 %s）" % inner[:2].hex())
    z2 = zipfile.ZipFile(io.BytesIO(inner))
    return z2.read(z2.infolist()[0])


def grid(xml_bytes):
    root = ET.fromstring(xml_bytes)
    g = root.find("./DetailBands/DetailGrid")
    if g is None:
        raise ValueError("找不到 DetailGrid")
    cols, rows = int(g.get("ColCount")), int(g.get("RowCount"))
    cells = [c.get("Value") or "" for c in g.iter("Cell")]
    if len(cells) != cols * rows:
        raise ValueError("Cell 数 %d ≠ %d×%d（行主序不成立，网格可能改了结构）"
                         % (len(cells), cols, rows))
    return cols, rows, [cells[i * cols:(i + 1) * cols] for i in range(rows)]


def risk_formulas(xml_bytes):
    """从模板 XML 里取出两条风险费公式原文（不手抄，现场读）。"""
    root = ET.fromstring(xml_bytes)
    g = root.find("./DetailBands/DetailGrid")
    cols = int(g.get("ColCount"))
    cells = [c.get("Value") or "" for c in g.iter("Cell")]
    row = cells[5 * cols:6 * cols] if len(cells) >= 6 * cols else []
    mat = [c for c in row if "MaterialRiskAmount" in c]
    mac = [c for c in row if "MachineRiskAmount" in c]
    return (mat[0] if mat else ""), (mac[0] if mac else "")


def synthetic():
    """Chief 2026-11-19 定的合成算例：R=1000、Q=100 → 增量 10.00。

    要点：**参考实现从模板公式的语义直译，不另外写一套业务规则**；
    然后造三个改坏公式的变体，证明本判据能把它们挑出来（不能挑出来 = 判据无效）。
    """
    try:
        mat, mac = risk_formulas(unwrap(os.path.join(RPT_DIR, PAIR[0])))
    except Exception as e:                                     # noqa: BLE001
        print("环境错误：读模板公式失败：%s" % e)
        return 2
    ok_shape = all("IIF(" in f and "Quantity]=0,1," in f and "/" in f
                   for f in (mat, mac))
    print("模板公式（现场读取）：")
    print("  材料：%s" % mat)
    print("  机械：%s" % mac)
    print("公式形状（含 IIF 除零兜底）：%s" % ("PASS" if ok_shape else "FAIL"))
    if not ok_shape:
        return 1

    # 参考实现：直译模板公式  value = R / IIF(Q == 0, 1, Q)
    def ref(r, q):
        return (Decimal(r) / Decimal(q if q else 1)).quantize(Decimal("0.01"), ROUND_HALF_UP)

    cases = [(1000, 100, Decimal("10.00")), (1000, 0, Decimal("1000.00")),
             (0, 100, Decimal("0.00")), (1000, 7, Decimal("142.86"))]
    bad = 0
    print()
    print("合成算例（R=风险额，Q=清单工程量）：")
    for r, q, want in cases:
        got = ref(r, q)
        good = got == want
        bad += 0 if good else 1
        print("  R=%-5s Q=%-4s 期望 %-8s 得 %-8s %s" % (r, q, want, got, "PASS" if good else "FAIL"))

    # 变异：三种改坏的公式都必须被判据挑出来
    mutants = [
        ("把风险额×工程量（R×Q）", lambda r, q: (Decimal(r) * Decimal(q if q else 1)).quantize(Decimal("0.01"))),
        ("不除量直接当增量（R）", lambda r, q: Decimal(r).quantize(Decimal("0.01"))),
        ("除零不兜底（Q=0 抛错）", lambda r, q: (_ for _ in ()).throw(ZeroDivisionError()) if q == 0
         else (Decimal(r) / Decimal(q)).quantize(Decimal("0.01"))),
    ]
    print()
    print("变异（改坏公式必须被抓到）：")
    for name, fn in mutants:
        caught = 0
        for r, q, want in cases:
            try:
                if fn(r, q) != want:
                    caught += 1
            except Exception:                                  # noqa: BLE001
                caught += 1
        ok = caught > 0
        bad += 0 if ok else 1
        print("  %-24s 与参考不符 %d/%d 处  %s"
              % (name, caught, len(cases), "✔ 能红" if ok else "✘ 假绿"))

    print()
    print("T09_RISK_SYNTHETIC=%s fail=%d（R=1000/Q=100 → 10.00；不依赖任何真实件）"
          % ("PASS" if bad == 0 else "FAIL", bad))
    return 0 if bad == 0 else 1


def main(argv=()):
    from argv_strict import parse
    opt = parse(argv, {"--synthetic": 0, "--pair": 2},
                usage="chk_t09_rpt_templates.py [--synthetic] [--pair A.RPT B.RPT]",
                prog="chk_t09_rpt_templates.py")
    if opt.get("--synthetic"):
        return synthetic()
    pair = PAIR
    if opt.get("--pair"):
        pair = tuple(opt["--pair"])
        print("（自定义 pair：%s 对比 %s）" % pair)
    for fn in pair:
        if not os.path.exists(os.path.join(RPT_DIR, fn)):
            print("用法错误：模板不存在 %s" % os.path.join(RPT_DIR, fn))
            return 2
    try:
        c1, r1, m1 = grid(unwrap(os.path.join(RPT_DIR, pair[0])))
        c2, r2, m2 = grid(unwrap(os.path.join(RPT_DIR, pair[1])))
    except Exception as e:                                     # noqa: BLE001
        print("环境错误：解包/解析失败：%s" % e)
        return 2

    print("含风险 %d 列 × %d 行 ｜ 不含风险 %d 列 × %d 行" % (c1, r1, c2, r2))

    # ① 列数相同、行数差 2
    chk("① 两份列数相同（ColCount=%d）" % c1, c1 == c2, "不含风险为 %d" % c2)
    chk("① 行数相差恰为 2（%d − %d）" % (r1, r2), r1 - r2 == 2, "实际差 %d" % (r1 - r2))

    # 找出多出来的风险费用行
    risk_rows = [i for i, row in enumerate(m1, 1) if _norm(row[0]) == RISK_ROW_NAME]
    chk("② 含风险版恰有 2 个「%s」行（两个清单区块各一）" % RISK_ROW_NAME,
        len(risk_rows) == 2, "实际 %s" % risk_rows)
    chk("② 不含风险版 0 个「%s」行" % RISK_ROW_NAME,
        not [i for i, row in enumerate(m2, 1) if _norm(row[0]) == RISK_ROW_NAME])

    for r in risk_rows:
        row = m1[r - 1]
        filled = [i for i, v in enumerate(row) if v.strip()]
        chk("② R%d「%s」只填 c9/c10（实际填了 %s）" % (r, RISK_ROW_NAME, filled),
            filled == [0] + list(RISK_COLS), "填了 %s" % filled)
        chk("② R%d 单价段 c4–c7 全空" % r,
            all(not row[i].strip() for i in (4, 5, 6, 7)))
        chk("③ R%d c9 公式＝MaterialRiskAmount ÷ 清单量（含除零兜底）" % r,
            "MaterialRiskAmount" in row[9] and "IIF(" in row[9] and "Quantity]=0,1," in row[9],
            row[9][:70])
        chk("③ R%d c10 公式＝MachineRiskAmount ÷ 清单量（含除零兜底）" % r,
            "MachineRiskAmount" in row[10] and "IIF(" in row[10] and "Quantity]=0,1," in row[10],
            row[10][:70])

    # 边界：小计行不得引用风险费用（若哪天有人把风险费塞进 Sum，这里要红）
    sub_rows = [i for i, row in enumerate(m1, 1) if _norm(row[2]) == "小计"]
    chk("边界 小计行不引用风险费用（%d 行）" % len(sub_rows),
        bool(sub_rows) and not any("RiskAmount" in c for i in sub_rows for c in m1[i - 1]),
        "小计行出现了 RiskAmount")

    # 判据自身的诚实性（Chief 2026-11-19 定）：本判据只读 RPT 模板，**没有任何金额**，
    # 因此判不了「风险额 = 0 时的退化复绿」。这句话必须每次都印出来，
    # 否则它的 PASS 会被下游读成「风险费逻辑已验证」——那是它给不出的结论。
    print("")
    print("范围声明：本判据只比模板结构与公式，不含金额；「风险额=0 的退化复绿·未验证」")
    print("          不在本判据范围，由 tools\\reports\\chk_t09_dual_caliber.py 判")
    print("          （它在本件上输出 PASS_WITH_DEGRADED，不写 PASS）。")
    # 结论词不许出现裸 PASS（Chief 2026-11-19 定）：
    # 本判据不含金额，判不了「风险额=0 的退化复绿」，它的 PASS 只代表模板结构与公式对，
    # 不代表风险费逻辑已验证。所以通过与失败用两个不同的词，杜绝 grep PASS 时误读。
    print("\nT09_RPT_TEMPLATE=%s pass=%d fail=%d（模板层·不含金额·不证明「风险费逻辑已验证」）"
          % ("PASS_TEMPLATE_ONLY" if not BAD else "FAIL", len(OK), len(BAD)))
    # 效力词（06 文档 §19）：锚是厂商模板原件，属外部锚，但只到「结构/公式」这一层。
    print("效力：与官方模板原件一致（锚＝GrandSoft 12清单 RPT），只覆盖结构与公式，不含任何金额。")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
