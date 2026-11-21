# -*- coding: utf-8 -*-
"""2004 序列级费率入库与对账（Task 5 前置，引擎侧）。

背景（2026-11-18 数据侧交付）：江西2004 四个序列级费率文件是纯 UTF-8 XML，
费率格 base64+zlib，解出「专业 × 工程所在地 × 工程类别」三维费率。
它与 `.DJ` 侧是**互补不是冗余**：`.DJ` 给基数公式，序列级给费率本体。

引擎侧要守住的三件事：
  ① 入库可复现、幂等（重跑行数不变）
  ② 对账能真的比出差异：同一专业，一类工程 0 处不符；二类工程**必须**比出不符
     （程序里烘死的是某一类，若两类都"一致"，说明判据没在比）
  ③ 没映射上的程序行必须**列出来**，不许静默跳过
"""
import csv
import io
import os
import shutil
import sqlite3
import subprocess
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
GSP = os.path.join(WS, "out", "fee_2004_gsp")
LONG = os.path.join(GSP, "费率映射_长表.csv")
DICT = os.path.join(GSP, "字典表.csv")
DB = os.path.join(WS, "out", "gld_derived.sqlite")

pytestmark = pytest.mark.skipif(not (os.path.isfile(LONG) and os.path.isfile(DICT)),
                                reason="缺 out/fee_2004_gsp 抽取产物")


def _rows(path):
    return list(csv.DictReader(io.open(path, encoding="utf-8-sig")))


def _run_loader(db):
    r = subprocess.run([PY, os.path.join(WS, "tools", "engine", "load_fee_rate_2004.py"),
                        "--db", db], cwd=WS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r


def test_loader_is_idempotent(tmp_path):
    """重跑两次行数不变：加载器必须 drop 自己的表再建，不追加。"""
    db = str(tmp_path / "d.sqlite")
    r1 = _run_loader(db)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    con = sqlite3.connect(db)
    n1 = con.execute("select count(*) from fee_rate_2004").fetchone()[0]
    n2 = con.execute("select count(*) from fee_rate_dict_2004").fetchone()[0]
    con.close()
    assert n1 == len(_rows(LONG)) + (len(_rows(HOLD)) if os.path.isfile(HOLD) else 0), \
        "表行数 = 长表 + 待核实占位行（%d vs %d+%d）" % (
            n1, len(_rows(LONG)), len(_rows(HOLD)) if os.path.isfile(HOLD) else 0)
    assert n2 == len(_rows(DICT)), (n2, len(_rows(DICT)))

    r2 = _run_loader(db)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    con = sqlite3.connect(db)
    assert con.execute("select count(*) from fee_rate_2004").fetchone()[0] == n1
    assert con.execute("select count(*) from fee_rate_dict_2004").fetchone()[0] == n2
    con.close()


def test_bom_column_is_read(tmp_path):
    """源 CSV 首列带 BOM；读错会得到 `\\ufeff文件` 这个键，整表 0 行的假绿。"""
    db = str(tmp_path / "d.sqlite")
    assert _run_loader(db).returncode == 0
    con = sqlite3.connect(db)
    cols = [d[1] for d in con.execute("pragma table_info(fee_rate_2004)")]
    con.close()
    assert not any("\ufeff" in c for c in cols), cols


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_crosscheck_agrees_on_class_one():
    """建筑工程 / 一般计税 / 一类工程：程序里的费率与序列级字典逐项一致。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="一类工程")
    assert res["compared"] >= 5, res
    assert res["mismatches"] == [], res["mismatches"]


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_crosscheck_must_go_red_on_other_class():
    """二类工程的费率与程序里烘死的一类不同 → 必须比出不符。

    这条是对账的**灵敏度**证明：若一类二类都"一致"，说明判据根本没在读字典。
    """
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="二类工程")
    assert res["mismatches"], "二类工程应当比出费率不符，否则判据不灵敏"


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_unmapped_rows_are_reported():
    """程序里有、字典没有对应名的行（如「增值税（销项税额)」的别名差异）必须列出。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="一类工程")
    assert "unmapped" in res
    assert isinstance(res["unmapped"], list)
    # 三桶守恒：已比 + 未映射 + 多档 = 程序里全部带费率的行，不丢行、不重复计
    assert (res["compared"] + len(res["unmapped"]) + len(res["ambiguous"])
            == res["rate_rows"]), res


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_crosscheck_reports_mismatch_detail():
    """不符行要带得上具体数字，不能只说「有差错」。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="二类工程")
    m = res["mismatches"][0]
    for k in ("code", "name", "program_rate", "dict_rate", "dict_name"):
        assert k in m, (k, m)


# ---------------------------------------------------------------- 造价行名与条件维度
def test_all_professions_load_or_say_why():
    """6 个专业 × 2 种计税都必须能装出程序。

    2026-11-18 实测缺陷：造价行名叫法不统一（工程造价 17 / 总造价 27 / 工程总造价 25），
    旧检测只认 `startswith("总造价")`，导致 市政建筑/市政安装/园林绿化/装饰/安装
    这 5 个专业 × 2 税 = 16 个组合**根本组不了价**。这条用例把 12 个组合一次锁住。
    """
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    bad = []
    for prof in ("建筑工程", "装饰工程", "安装工程", "市政建筑工程",
                 "市政安装工程", "园林绿化工程"):
        for tax in ("一般计税", "简易计税"):
            try:
                prog = FP.load_program_2004(prof, tax)
            except Exception as exc:                       # noqa: BLE001
                bad.append((prof, tax, "%s: %s" % (type(exc).__name__, exc)))
                continue
            if not any(w in prog.steps[[s.code for s in prog.steps].index(prog.total_key)].name
                       for w in ("造价",)):
                bad.append((prof, tax, "total_key 指向的不是造价行：%s" % prog.total_key))
    assert bad == [], bad


def test_site_only_rate_condition_is_usable():
    """费率表里 761 行只带「工程所在地」不带「工程类别」；这些必须能用，否则漏档。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="一类工程")
    names = {u["name"] for u in res["unmapped"]}
    assert "环保、文明、安全施工费明细" not in names, res["unmapped"]


def test_policy_scoped_rate_is_ambiguous_not_guessed():
    """扬尘费按「计取/不计取/高值」分档，不是按所在地/类别 —— 不挑一个，报多档。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("建筑工程", tax_method="一般计税",
                                   site="市区", project_class="一类工程")
    amb = {a["name"]: a for a in res["ambiguous"]}
    assert "环保、文明、安全施工费明细" in amb, res
    a = amb["环保、文明、安全施工费明细"]
    assert sorted(a["dict_rate"]) == ["1.2", "1.97"], a
    assert a["program_matches"], "程序值 1.2 应能在多档里找到同名档，但不据此宣布通过"


def test_class_specific_value_wins_over_site_only():
    """同一费率名既有类别精确值又有不分档值 → 用精确值（更具体的维度优先）。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    one = FP._dict_rates("建筑工程", "一般计税", "市区", "一类工程")
    two = FP._dict_rates("建筑工程", "一般计税", "市区", "二类工程")
    assert one["管理费"][0]["rate"] != two["管理费"][0]["rate"], \
        "管理费必须按工程类别分档（一类 8.03 / 二类 7.51），否则精确值没生效"


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_rate_values_within_domain():
    """全表费率必须落在 [0,100]：费率是百分数，越界即解码错位。

    这条是 2026-11-18 两次事故的回归闸：安装工程 管理费曾读出 **482344.96**、利润读出
    **2539.52**，两者当时都通过了「失败格=0」和「是个像样的 double」两道检查，
    只有值域能一眼挡住。数据侧修后全表 max=50。
    """
    from decimal import Decimal
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    try:
        rows = con.execute("select specialty,ratio_name,rate,cond,status "
                           "from fee_rate_2004").fetchall()
    finally:
        con.close()
    assert rows, "费率表是空的（loader 没跑？）"
    bad, checked = [], 0
    for spec, name, rate, cond, status in rows:
        if (status or "").strip():
            # 待核实格：费率**按设计留空**，不参与值域（留空正是它的正确形态）
            assert str(rate).strip() == "", "待核实格的费率必须留空：%s %s" % (spec, name)
            continue
        checked += 1
        try:
            v = Decimal(str(rate))
        except Exception:
            bad.append((spec, name, rate, cond, "无法解析"))
            continue
        if v < 0 or v > 100:
            bad.append((spec, name, rate, cond, "越界"))
    assert checked > 2000, "参与值域核对的行太少（%d），可能过滤过头" % checked
    assert bad == [], "费率越界 %d 条（前 5）：%s" % (len(bad), bad[:5])


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_corrected_cells_agree_with_program():
    """三处曾读错的格：修正后必须与 .DJ 程序同值 / 数值趋势恢复单调。

    ① 安装工程 管理费 482344.96 → 34.23（.DJ 程序同项 34.23）
    ② 安装工程 利润   2539.52   → 33.28（.DJ 程序同项 33.28）
    ③ 装饰工程 附加税费 市区 0/0/0/2 → 2.1/2.07/2.03/2.0（趋势：市区 > 县镇 > 非市区）
    """
    sys.path.insert(0, WS)
    from decimal import Decimal
    from tools.engine import fee_program as FP
    az = FP.crosscheck_2004_rates("安装工程", tax_method="一般计税",
                                  site="市区", project_class="一类工程")
    assert az["mismatches"] == [], az["mismatches"]
    zs = FP.crosscheck_2004_rates("装饰工程", tax_method="一般计税",
                                  site="市区", project_class="一类工程")
    assert zs["mismatches"] == [], zs["mismatches"]

    city = FP._dict_rates("装饰工程", "一般计税", "市区", "一类工程")
    county = FP._dict_rates("装饰工程", "一般计税", "县、镇", "一类工程")
    assert Decimal(city["附加税费"][0]["rate"]) > Decimal(county["附加税费"][0]["rate"]), \
        "装饰附加税费应 市区 > 县镇；相等或反了说明解码又错位"


# ---------------------------------------------------------------- 待核实格必须穿到下游
HOLD = os.path.join(GSP, "待核实格_占位行.csv")
FINGER = os.path.join(GSP, "产物指纹.json")


@pytest.mark.skipif(not os.path.isfile(HOLD), reason="缺 待核实格_占位行.csv")
def test_hold_rows_are_loaded_not_dropped(tmp_path):
    """占位行必须随长表一起装载：只装长表，这格在下游就表现为「该档不存在」并从此消失。"""
    db = str(tmp_path / "d.sqlite")
    assert _run_loader(db).returncode == 0
    con = sqlite3.connect(db)
    rows = con.execute("select specialty,ratio_name,status,rate from fee_rate_2004 "
                       "where status is not null and status <> ''").fetchall()
    con.close()
    assert len(rows) == len(_rows(HOLD)), (rows, len(_rows(HOLD)))
    assert all(r[3] in (None, "") for r in rows), "待核实格的费率必须留空，不得填推测值"
    assert any(r[0] == "暗挖工程" for r in rows), rows


@pytest.mark.skipif(not (os.path.isfile(HOLD) and os.path.isfile(DB)), reason="缺待核实产物")
def test_hold_bucket_is_separate_from_unmapped():
    """「已列明的待核实」与「字典确无此名」必须是两个桶，不能混成一个「未映射」。

    暗挖工程/一般计税 的「安全防护、文明施工措施费」是**已列明的待核实格**；
    它既不该进 unmapped（会被当成缺配而没人再管），也不该进 mismatches（没有值可比）。
    """
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    res = FP.crosscheck_2004_rates("暗挖工程", tax_method="一般计税",
                                   site="市区", project_class="一类工程")
    hold_names = {h["name"] for h in res["holds"]}
    assert "安全防护、文明施工措施费" in hold_names, res["holds"]
    assert "安全防护、文明施工措施费" not in {u["name"] for u in res["unmapped"]}, res["unmapped"]
    h = [x for x in res["holds"] if x["name"] == "安全防护、文明施工措施费"][0]
    assert h["status"] == "待核实"
    assert h.get("reason") or h.get("evidence"), "待核实必须带原因或旁证，否则无法追"


@pytest.mark.skipif(not os.path.isfile(DB), reason="缺 out/gld_derived.sqlite")
def test_four_buckets_conserve():
    """四桶守恒：已比 + 未映射 + 多档 + 待核实 = 程序里全部带费率的行。"""
    sys.path.insert(0, WS)
    from tools.engine import fee_program as FP
    for prof in ("建筑工程", "暗挖工程", "市政建筑工程"):
        res = FP.crosscheck_2004_rates(prof, tax_method="一般计税",
                                       site="市区", project_class="一类工程")
        assert (res["compared"] + len(res["unmapped"]) + len(res["ambiguous"])
                + len(res["holds"]) == res["rate_rows"]), \
            "%s 四桶不守恒：%s" % (prof, {k: res[k] if isinstance(res[k], int)
                                          else len(res[k])
                                          for k in ("rate_rows", "compared",
                                                    "unmapped", "ambiguous", "holds")})


@pytest.mark.skipif(not os.path.isfile(FINGER), reason="缺 产物指纹.json")
def test_loader_records_content_fingerprint(tmp_path):
    """装载要按**内容**对齐，不看 mtime：指纹一致打 OK，被改过能报 MISMATCH。

    mtime 差 ≠ 内容差（实测长表 mtime 比库新 10 分钟但内容一致），
    光带「mtime + 装载时刻」会误判过期；指纹是可对齐的那把尺子。
    """
    import json
    import shutil
    src = tmp_path / "src"
    shutil.copytree(GSP, str(src))
    db = str(tmp_path / "d.sqlite")
    from tools.engine import load_fee_rate_2004 as L
    rc = L.load(db, str(src))
    assert rc == 0
    # 篡改一个被登记的产物 → 必须报 MISMATCH（内容对不上）
    p = src / "费率映射_长表.csv"
    p.write_text(p.read_text(encoding="utf-8-sig") + "\n", encoding="utf-8")
    import io as _io
    import contextlib as _ctx
    buf = _io.StringIO()
    with _ctx.redirect_stdout(buf):
        L.load(db, str(src))
    out = buf.getvalue()
    assert "FINGERPRINT=MISMATCH" in out, out
    assert "费率映射_长表.csv" in out, out
    fp = json.load(open(FINGER, encoding="utf-8-sig"))   # 指文件带 BOM，用 utf-8-sig
    assert fp["文件"]["费率映射_长表.csv"]["sha256"], "指纹件结构变了，判据要跟着改"
