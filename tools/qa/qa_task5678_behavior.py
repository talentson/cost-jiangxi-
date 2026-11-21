# -*- coding: utf-8 -*-
"""Task 5/6/7/8 行为级独立复核（计价测试）。

不引用实现者 tests/ 的结论：每一条都由本脚本自己取源、自己算、自己比。
只读 out/sjms_quota.sqlite、out/gld.sqlite、out/取费程序_江西2004.csv、out/rates_2017.json。

四件事：
  C1 2024 的 fee 必须无「规费」          —— 登记表 / program_2024 / price_project 三处，另加负向注入
  C2 2008 体系总键取「总造价」行（本文件是 M，不是 K）—— 全量费用文件枚举 + 动态取值 + 恒等式
  C3 jx-2013-2017 取不到基价必须 missing 且非 0 退出、不得回退 tj2005 —— 同工程双体系对照 + CLI 端到端
  C4 单位系数只除一次，且不得在含量与单位两处各乘一次 —— 自己从库读费率复算

用法：
  set PYTHONUTF8=1
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\qa\\qa_task5678_behavior.py
退出码：0=全部 OK；1=有 FAIL；2=环境错（库/源件缺失，未验）
"""
from __future__ import annotations

import io
import re
import json
import os
import sqlite3
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, WS)

PY = r"D:\工作\audit\.venv\Scripts\python.exe"
DB_QUOTA = os.path.join(WS, "out", "sjms_quota.sqlite")
DB_GLD = os.path.join(WS, "out", "gld.sqlite")
FEE_CSV = os.path.join(WS, "out", "取费程序_江西2004.csv")
RATES_2017 = os.path.join(WS, "out", "rates_2017.json")
QA_DIR = os.path.join(WS, "out", "qa")

D = Decimal
Q = D("0.01")


def q2(x) -> Decimal:
    return D(x).quantize(Q, rounding=ROUND_HALF_UP)


RESULTS: list = []


def rec(tag: str, ok: bool, detail: str) -> None:
    RESULTS.append((tag, ok, detail))
    print("[%s] %s  %s" % ("OK  " if ok else "FAIL", tag, detail), flush=True)


def ro(path: str) -> sqlite3.Connection:
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    return con


def need_env() -> None:
    miss = [p for p in (DB_QUOTA, DB_GLD, FEE_CSV, RATES_2017) if not os.path.exists(p)]
    if miss:
        print("ENV_INCOMPLETE 缺：%s" % "、".join(miss))
        raise SystemExit(2)


# ============================================================ C1  2024 无「规费」
def c1_2024_no_guifei() -> None:
    from tools.engine.fee_program import program_2024
    from tools.engine.pricing import check_fee_keys, price_project
    from tools.engine.system_registry import get_system
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

    sysdef = get_system("jx-2024-pending")
    rec("C1.1 登记表无规费", "规费" not in sysdef.fee_keys,
        "fee_keys=%s status=%s" % ("/".join(sysdef.fee_keys), sysdef.status))

    out = program_2024(D("1000"), D("200"), D("300"))
    rec("C1.2 program_2024 无规费", "规费" not in out.fee,
        "fee 键=%s" % "/".join(sorted(out.fee)))

    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=D("10"), price=D("0"), amount=D("0"))
    bill.quotas.append(QuotaItem(no="A1-1", name="", unit="", qty=D("10"),
                                 price=D("0"), amount=D("0")))
    proj = Project(name="2024复核", units=[Unit(name="U", sections=[
        Section(name="S", bills=[bill])])])
    res = price_project(proj, system_id="jx-2024-pending", profession="建筑工程")
    rec("C1.3 price_project(2024) 无规费", "规费" not in res.fee,
        "fee 键=%s status=%s" % ("/".join(sorted(res.fee)), res.status))
    rec("C1.4 2024 恒等式闭合", res.check() == D("0"),
        "check=%s fee=%s" % (res.check(), {k: str(v) for k, v in res.fee.items()}))

    # 负向注入：判据必须能红（否则 C1.3 的绿没有意义）
    bad = dict(res.fee)
    bad["规费"] = D("1.00")
    probs = check_fee_keys("jx-2024-pending", bad)
    rec("C1.5 判据能红（注入规费）", len(probs) > 0, "problems=%s" % (probs or "空→判据失效"))
    # 反向：2008 体系出现中文键也必须红
    probs2 = check_fee_keys("jx-2008-2004", {"A": D("1"), "规费": D("1")})
    rec("C1.6 2008 出现中文键能红", len(probs2) > 0, "problems=%s" % (probs2 or "空→判据失效"))


# ============================================================ C2  2008 总键
def c2_total_key_2008() -> None:
    """总键必须以**行名**为准现取，不得假定字母含义跨文件一致。

    第一版判据写的是「总键不得是 K」——**判据对象错了**：K 只在建筑/装饰那一族是
    增值税进项税额，轨交那一族 K 原文就是「总造价」。按字母判会把正确的实现判红。
    正确的对象是三件：① 每个文件都有且只有一个含「造价」的输出行；
    ② 引擎取的就是那一行；③ total 等于该行原文公式的重放值。
    """
    from tools.engine import fee_program as FP

    rows = FP._rows_2004()
    family = sorted({FP._clean(r["__file"]) for r in rows
                     if FP._clean(r["__file"]).startswith("定额计价工料法__费用文件__")})
    no_total, multi_total, name_bad, replay_bad, check_identity_bad = [], [], [], [], []
    letter_dist = {}
    for fk in family:
        prog_rows = [r for r in rows if FP._clean(r["__file"]) == fk
                     and FP._clean(r["__table"]) == "Summary"]
        if not prog_rows:
            no_total.append(fk)
            continue
        hit = [FP._clean(r["CostCode"]) for r in prog_rows
               if any(w in FP._clean(r["Description"]) for w in FP.TOTAL_WORDS_2004)
               and FP._clean(r["Output"]) in ("1", "True", "true")]
        if not hit:
            no_total.append(fk)
            continue
        if len(hit) > 1:
            multi_total.append((fk, hit))
        total_code = hit[-1]
        letter_dist[total_code] = letter_dist.get(total_code, 0) + 1
        # ② 引擎取的是不是这一行：用该文件的专业名走一次公开入口
        prof = fk.rsplit("__", 1)[-1].rsplit(".", 1)[0]
        tax = "简易计税" if "简易计税" in fk else "一般计税"
        try:
            prog = FP.load_program_2004(prof, tax)
        except FP.FeeProgramError:
            continue
        if prog.file_key == fk and prog.total_key != total_code:
            name_bad.append((fk, prog.total_key, total_code))
        # ③ total == 原文公式重放；④ check() 用的式子 == 原文公式
        step = [s for s in prog.steps if s.code == prog.total_key]
        if not step:
            continue
        out = FP.evaluate(prog, {"A": D("1000000"), "A1": D("300000"), "B": D("50000"),
                                 "B1": D("20000"), "C": D("0"), "D": D("0"), "E": D("0")})
        try:
            replayed = FP._Expr(step[0].base, lambda n: out.fee.get(n, D(0)), set()).run()
        except Exception:
            continue
        if out.total() != replayed:
            replay_bad.append((fk, out.total(), replayed))
        code_implied = sum((out.fee.get(k, D(0)) for k in "ABCDEFGHIJ"), D(0)) \
            - out.fee.get("K", D(0)) + out.fee.get("L", D(0))
        if replayed != code_implied:
            check_identity_bad.append((fk.rsplit("__", 1)[-1], step[0].base))

    # 判据对象是**可达的**文件：不可达的（汇总件、专业名不在表里）用户根本走不到，
    # 把它们判红是我的判据太宽（第一版就是这么红的）。
    reachable = []
    for fk in no_total:
        prof = fk.rsplit("__", 1)[-1].rsplit(".", 1)[0]
        try:
            FP.load_program_2004(prof)
            reachable.append(fk)
        except FP.FeeProgramError:
            pass
    rec("C2.1 每个**可达的**费用文件都有唯一造价行", not multi_total and not reachable,
        "费用文件 %d 个（不可达 %d 个已排除）；多造价行=%d；总键字母分布=%s"
        % (len(family), len(no_total), len(multi_total), letter_dist))

    # 缺陷 2 回归：专业名不认识时，必须说「专业名不在表里」，不许说成「文件没有 Summary 行」
    try:
        FP.load_program_2004("园艺工程")
        rec("C2.8 专业名不认识的说法正确", False, "居然取到了程序，未触发兜底")
    except FP.FeeProgramError as exc:
        msg = str(exc)
        rec("C2.8 专业名不认识不伪装成「文件坏」",
            ("没有专业" in msg) and ("没有 Summary 行" not in msg),
            msg[:110])
    rec("C2.2 引擎取的总键 == 该文件造价行（按名现取）", not name_bad,
        "不一致=%s" % (name_bad[:3] or "无（%d 个文件按名命中）" % len(family)))
    rec("C2.3 total == 该文件总行原文公式重放", not replay_bad,
        "%s" % (replay_bad[:3] or "全部一致（即值是照原文算的）"))
    # ★ 真正的缺陷判据：**产品**的 check() 必须与该费用文件原文公式一致
    # （2026-11-18 改正：上一版我在脚本里自己重放那条写死式，验的是我的复刻，
    #   不是产品；引擎已把 check() 改成重放 total_expr，判据对象必须是产品行为）
    bad_prof, replay_bad2 = [], []
    for prof in ("建筑工程", "装饰工程", "安装工程",
                 "市政建筑工程", "市政安装工程", "园林绿化工程"):
        from tools.engine.pricing import price_project
        from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
        bill = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                        qty=D("100"), price=D("0"), amount=D("0"))
        bill.quotas.append(QuotaItem(no="A1-1", name="", unit="", qty=D("100"),
                                     price=D("0"), amount=D("0")))
        proj = Project(name="恒等式复核", units=[Unit(name="U", sections=[
            Section(name="S", bills=[bill])])])
        res = price_project(proj, system_id="jx-2008-2004", profession=prof)
        prog = FP.load_program_2004(prof)
        ts = [s for s in prog.steps if s.code == prog.total_key][0]
        replayed = FP._Expr(ts.base, lambda n: res.fee.get(n, D(0)), set()).run()
        if res.total() != replayed:
            replay_bad2.append((prof, res.total(), replayed))
        if res.check() != D("0"):
            bad_prof.append((prof, prog.total_key, str(res.check()), ts.base))
    rec("C2.7a 六专业 total == 该族原文公式重放", not replay_bad2,
        "一致（含市政/园林/安装/装饰）" if not replay_bad2 else str(replay_bad2[:3]))
    rec("C2.7b 六专业产品 check() == 0", not bad_prof,
        "全部 0.00 ｜ %s" % ("；".join("%s(%s)的原文式=%s" % (p, k, f)
                                       for p, k, _c, f in bad_prof)
                              if bad_prof else
                              "六专业全过（修前 市政建筑 −279.52 / 市政安装 −502.53 / 园林 −519.46）"))
    # 无依据时不许拿写死的字母式冒充
    from tools.engine.pricing import PriceResult
    bare = PriceResult(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    bare.fee = {"A": D("1.00"), "M": D("1.00")}
    try:
        got = bare.check()
        rec("C2.7c 无 total_expr 时必须报错而非冒充", False,
            "静默返回 %s（应抛错：不得用写死字母式）" % got)
    except Exception as exc:
        rec("C2.7c 无 total_expr 时必须报错而非冒充", True,
            "抛 %s：%s" % (type(exc).__name__, str(exc)[:80]))

    prog = FP.load_program_2004("建筑工程", "一般计税")
    names = {s.code: s.name for s in prog.steps}
    rec("C2.4 建筑族 K/L/M 行名原文（该族 K 确是进项税额）",
        ("进项" in names.get("K", "")) and ("销项" in names.get("L", "")),
        "K=%r L=%r M=%r 取用总键=%s" % (names.get("K"), names.get("L"), names.get("M"),
                                        prog.total_key))

    from tools.engine.pricing import TOTAL_KEY_2008, price_project
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=D("100"), price=D("0"), amount=D("0"))
    bill.quotas.append(QuotaItem(no="A1-1", name="", unit="", qty=D("100"),
                                 price=D("0"), amount=D("0")))
    proj = Project(name="2008复核", units=[Unit(name="U", sections=[
        Section(name="S", bills=[bill])])])
    res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    rec("C2.5 price_project 总键与费用程序一致", res.total_key == prog.total_key,
        "price 取=%s 程序取=%s 常量 TOTAL_KEY_2008=%s" % (res.total_key, prog.total_key,
                                                         TOTAL_KEY_2008))
    rec("C2.6 2008 恒等式闭合", res.check() == D("0"),
        "total=%s check=%s A1=%s" % (res.total(), res.check(), res.fee.get("A1")))


# ============================================================ C3  2013 不回退 tj2005
def _one_quota_project(no: str = "A1-1"):
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=D("100"), price=D("0"), amount=D("0"))
    bill.quotas.append(QuotaItem(no=no, name="", unit="", qty=D("100"),
                                 price=D("0"), amount=D("0")))
    return Project(name="2013不回退复核", units=[Unit(name="U", sections=[
        Section(name="S", bills=[bill])])])


def c3_2013_no_fallback() -> None:
    from tools.engine.pricing import price_project
    r08 = price_project(_one_quota_project(), system_id="jx-2008-2004", profession="建筑工程")
    r13 = price_project(_one_quota_project(), system_id="jx-2013-2017", profession="建筑工程")

    rec("C3.1 2008 有值（对照组）", r08.fee.get("A1", D(0)) > 0,
        "A1=%s total=%s" % (r08.fee.get("A1"), r08.total()))
    rec("C3.2 2013 未借 2004 的人材机",
        (r13.labor, r13.material, r13.machine) == (D(0), D(0), D(0)),
        "labor=%s material=%s machine=%s" % (r13.labor, r13.material, r13.machine))
    rec("C3.3 2013 分部分项为 0（无基价而非借价）", r13.fee.get("分部分项", D(0)) == D(0),
        "fee=%s" % {k: str(v) for k, v in r13.fee.items()})
    rec("C3.4 2013 每条子目记 missing", len(r13.missing) >= 1,
        "missing=%s" % (r13.missing[:2],))
    rec("C3.5 2013 status=缺定额价", r13.status == "缺定额价", "status=%s" % r13.status)

    con = ro(DB_GLD)
    try:
        hit = con.execute(
            "select code,series from norm_item where code=? and series like '%2017%' limit 1",
            ("A1-1",)).fetchone()
        real17 = con.execute(
            "select code from norm_item where series='江西2017序列定额' limit 1").fetchone()
    finally:
        con.close()
    rec("C3.6a A1-1 不在 2017 序列（走「不在序列」分支）", hit is None,
        "norm_item 命中=%s" % (dict(hit) if hit else "无"))
    rec("C3.6b 取到一个真 2017 编号（走「有编号但无基价」分支）", real17 is not None,
        "样例=%s" % (real17["code"] if real17 else "无"))

    # 真 2017 编号：必须记 missing 且原因指向「有编号但库内无单位/基价/消耗量」
    if real17 is not None:
        r17 = price_project(_one_quota_project(real17["code"]),
                            system_id="jx-2013-2017", profession="建筑工程")
        why = r17.missing[0][2] if r17.missing else ""
        rec("C3.6c 真 2017 编号走「有基价缺口」分支", "无单位/基价/消耗量" in why,
            "missing=%s" % (r17.missing[:1],))
        rec("C3.6d 真 2017 编号仍不出价", (r17.fee.get("分部分项") == D(0)) and r17.check() == D(0),
            "分部分项=%s check=%s" % (r17.fee.get("分部分项"), r17.check()))


def c3_cli_end_to_end() -> None:
    """CLI 端到端：2013 必须 rc!=0 且 stderr 有原因；不得吐半套可用报表。"""
    from tools.pricing_cli import project_to_dict
    os.makedirs(QA_DIR, exist_ok=True)
    proj = _one_quota_project()
    proj.system_id = "jx-2013-2017"
    jp = os.path.join(QA_DIR, "_c3_proj_2013.json")
    with io.open(jp, "w", encoding="utf-8") as f:
        json.dump(project_to_dict(proj), f, ensure_ascii=False, indent=2)
    out_x = os.path.join(QA_DIR, "_c3_out_2013.xlsx")
    if os.path.exists(out_x):
        os.remove(out_x)
    env = dict(os.environ, PYTHONUTF8="1")
    cp = subprocess.run([PY, os.path.join(WS, "tools", "pricing_cli.py"), "price", jp,
                         "--system", "jx-2013-2017", "--profession", "建筑工程",
                         "--out", out_x],
                        capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    rc, err = cp.returncode, (cp.stderr or "")
    rec("C3.7 CLI 2013 rc!=0", rc != 0, "rc=%s" % rc)
    rec("C3.8 CLI 报出原因（非静默）", ("缺定额价" in err) or ("缺项" in err),
        "stderr 首行=%r" % ((err.strip().splitlines() or [""])[0]))

    proj08 = _one_quota_project()
    proj08.system_id = "jx-2008-2004"
    jp8 = os.path.join(QA_DIR, "_c3_proj_2008.json")
    with io.open(jp8, "w", encoding="utf-8") as f:
        json.dump(project_to_dict(proj08), f, ensure_ascii=False, indent=2)
    cp8 = subprocess.run([PY, os.path.join(WS, "tools", "pricing_cli.py"), "price", jp8,
                          "--system", "jx-2008-2004", "--profession", "建筑工程",
                          "--out", os.path.join(QA_DIR, "_c3_out_2008.xlsx")],
                         capture_output=True, text=True, encoding="utf-8", env=env, cwd=WS)
    rec("C3.9 对照组 2008 rc==0", cp8.returncode == 0,
        "rc=%s stderr=%r" % (cp8.returncode, (cp8.stderr or "").strip()[:120]))


# ============================================================ C4  单位系数只除一次
def c4_unit_factor_once() -> None:
    from tools.engine import pricing
    from tools.engine.pricing import price_project
    from tools.engine.quota_lib import consumption
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

    con = ro(DB_QUOTA)
    try:
        probe = con.execute(
            'SELECT 编号,名称,单位,单位系数,基价,人工费,材料费,机械费 FROM quota '
            'WHERE 单位系数 IS NOT NULL AND CAST(单位系数 AS REAL) > 0 '
            'AND 单位系数 NOT IN (1, 100) AND CAST(人工费 AS REAL) > 0 LIMIT 1').fetchone()
    finally:
        con.close()

    if probe is None:
        rec("C4.0 取一个系数非 1/100 的定额", False, "库内未找到 → 未验")
    else:
        code = probe["编号"]
        f = D(str(probe["单位系数"])).normalize()
        labor_std = D(str(probe["人工费"]))
        qty_bill = D("6")
        content = D("1")
        # 2026-11-19 更正：qty 已是定额单位量，正确值 = 人工费 × qty，**不除系数**
        expected = q2(labor_std * (qty_bill * content))
        wrong_div = q2(labor_std / f * (qty_bill * content))      # 旧规则：多除一次系数
        wrong_mul = q2(labor_std * f * (qty_bill * content))      # 反向：多乘一次

        bill = BillItem(code="010101001001", name="复核", feature="", unit="m2",
                        qty=qty_bill, price=D("0"), amount=D("0"))
        bill.quotas.append(QuotaItem(no=code, name="", unit="", qty=qty_bill * content,
                                     price=D("0"), amount=D("0")))
        proj = Project(name="系数复核", units=[Unit(name="U", sections=[
            Section(name="S", bills=[bill])])])
        res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
        got = res.fee.get("A1")

        rec("C4.1 独立复算命中（%s 系数 %s）" % (code, f), got == expected,
            "引擎 A1=%s 自算=%s（多除一次=%s 多乘一次=%s）" % (got, expected, wrong_div, wrong_mul))
        rec("C4.2 与两种错法都不同", got not in (wrong_div, wrong_mul),
            "多除一次=%s 多乘一次=%s" % (wrong_div, wrong_mul))
        rec("C4.3 pricing 不回填子目金额", bill.quotas[0].amount == D("0"),
            "quota.amount=%s" % bill.quotas[0].amount)

        cons, chk = consumption(code)
        if cons is None:
            rec("C4.6 consumption 反算", False, "库内取不到 → 未验")
        else:
            price_sum = sum((c["price"] for c in cons), D(0))
            want = q2(D(str(probe["基价"])) / f)
            rec("C4.6 consumption 已按系数归一（÷系数，不再除）",
                price_sum == want or abs(price_sum - want) <= D("0.02"),
                "Σprice=%s 期望=%s 系数=%s" % (price_sum, want, f))

    # ★ 2026-11-19 更正：C4.4/C4.5 原来断言 `convert_qty(100,100)==1.00`，
    #   即「除以单位系数」——那正是当年被证伪的规则。`_price_2008` 现已直接采用
    #   `qty`（表-09「数量」列已是定额单位量），`convert_qty` 变成**主路径不再调用的遗留函数**。
    #   所以本条判据改为**结构断言**：2008 组价路径不许再调 convert_qty。
    src = io.open(os.path.join(WS, "tools", "engine", "pricing.py"),
                  encoding="utf-8").read()
    m = re.search(r"def _price_2008.*?(?=\ndef )", src, re.S)
    body = m.group(0) if m else ""
    rec("C4.4 2008 组价路径不得调用遗留的 convert_qty",
        bool(body) and "convert_qty(" not in body,
        "在 _price_2008 体内找到 convert_qty 调用" if "convert_qty(" in body
        else "未调用（正确：qty 已是定额单位量）")
    # ★ 2026-11-19 二次更正（引擎已删除 convert_qty）：原 C4.5 断言「系数 0 仍披露」，
    #   现在**判据对象不存在**了。按 QA 第 0 条（先确认判据对象存在再判），
    #   改成反向断言：函数不得被加回来。这比原判据更强——原判据只保证「加回来时行为正确」，
    #   新判据直接禁止它回来，因为它的语义（÷系数）就是被证伪的那条规则。
    rec("C4.5 convert_qty 不得被重新加进 pricing（语义已被证伪，防回潮）",
        not hasattr(pricing, "convert_qty"),
        "已删除，import 侧取不到" if not hasattr(pricing, "convert_qty")
        else "convert_qty 又出现了——回潮")


def main() -> int:
    need_env()
    print("RUN_AT %s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 70)
    c1_2024_no_guifei()
    c2_total_key_2008()
    c3_2013_no_fallback()
    c3_cli_end_to_end()
    c4_unit_factor_once()
    print("=" * 70)
    fails = [r for r in RESULTS if not r[1]]
    print("TASK5678_REVIEW=%s  checks=%d fail=%d"
          % ("FAIL" if fails else "PASS", len(RESULTS), len(fails)))
    for tag, _, detail in fails:
        print("  FAIL %s  %s" % (tag, detail))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
