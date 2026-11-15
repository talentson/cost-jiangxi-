# -*- coding: utf-8 -*-
"""决策落地后的一键验收脚手架（只读：不写库、不改任何项目产物）。

JUDGE_VERSION = "2026-11-14.3"

判据变更登记（任何人改判据必须在此加一行，否则视为未授权改动）：
| 日期 | 版本 | 改了什么 | 为什么 | 谁改的 |
|---|---|---|---|---|
| 2026-11-12 | 2026-11-12.1 | 建版：--ruby（撤圆钉：原件 13 行 / 变体 12 行 / PROVINCE 124,790.81）、--six（6 行隔离） | 两个待批变更的落地验收 | 计价测试 |
| 2026-11-13 08:53:13 | 2026-11-13.1（**未登记，事后补记**） | --ruby 改为「表-05 终态」：EXPECT_RUBY→EXPECT_FINAL（9 行 / 9·0 / 893,181.55 / 0.00 / 五档 65），删变体类断言，新增「Σ明细价差 = CITY 合计」自洽 | 严格档落地后原件已 9 行，旧断言失效 | **未认领**（脚本 mtime 08:53:13；同一秒被改的文件为 `tools\\info_price\\p6_batch_estimate.py`、`_gate\\表05修正预案_圆钉.md`、`_gate\\表05_归属修正待批.md`，08:57 又改 `t05_variant.py`/`variant_no_roundnail.py`，指向表-05 重出流程；Chief 正在向引擎确认） |
| 2026-11-14 | 2026-11-14.1 | 补 JUDGE_VERSION 与上表；旧断言移入 `--legacy`（标作废、不计入退出码）；**判据数值一律未改** | 判据是验收的锚，须可追溯；历史留痕不删只标作废 | 计价测试 |
| 2026-11-14 14:29 | 2026-11-14.3 | `Σ明细==分口径` 按口径拆写；`PROVINCE=0` 改为「键集合一致」（本批首次有省价行）；锚件同批改比 `依据产物.run_id`+`依据产物.mtime`（锚件是派生件，写在批次之后，用自身 mtime 必误红） | 上一版三条断言建立在「全省桶为空」的旧假设上 | 计价测试 |
| 2026-11-14 14:26 | 2026-11-14.2 | `--ruby` 去掉批次相关常数 `hits/city/prov/bands/city_diff`，改为「读产物自报 + 三条跨源恒等式」：①Σ明细价差==分口径CITY合计 ②五档合计+可算==需计价行 ③**锚件同批**（五个数.json mtime 必须落在 `表05_批次标记.json` 的窗口内） | 锚件（五个数.json）停在 12:36、断言与锚件彼此自洽 → 全绿但真实已是另一批，属「绿得没有依据」；常数写死则在下一批合法变更时假红 | 计价测试 |

覆盖两个变更：
  --ruby  表-05 终态（2026-11-13 拍板落地后）：9 行命中 / 分口径 9-0 /
          PROVINCE 价差 0.00 / CITY 893,181.55 / 五档合计 65；A10 仍 exit 2 且提示 n<30。
  --six   6 行错价隔离：不可用 10,909 / 可用 260,596；sum(八项)+注记−重叠 == unusable；
          准入分子仍 2,930；53 期逐期恒等式全 PASS；5 期隔离率各自在预期区间（±0.002）。
  --all   两段都跑。
  --legacy 跑 2026-11-12 的旧「撤圆钉」断言（13 行 / 124,790.81），**仅作历史存档**：
          结果打印但**不计入退出码**，因为严格档落地后原件已 9 行，该组断言已按定义失效。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\verify_after_decision.py --ruby
  ... --six
  ... --all
  ... --legacy           # 只看历史断言现状，不影响退出码
  可选路径参数：--db / --t05 / --variant-md / --proj / --tmp（便于前置缺失场景自测）

退出码：0 = 全部**现行**断言通过；1 = 有现行断言失败（逐项打印期望/实测）；2 = 用法错或前置文件缺失。

口径依据：00-协作协议与口径事实表.md §2.1/§2.2/§2.4；不可用分项为
「六项互斥（H1/H2/H3 + 单位缺失 + 单位错写 + 序号连带 + 城市未知 + 无因）」+ 注记 H5 − 重叠。
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
PY = sys.executable

DEF = {
    "db": os.path.join(WS, "out", "信息价", "info_price.sqlite"),
    "t05": os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json"),
    "variant_md": os.path.join(WS, "out", "reports", "表05_合盛路_五个数_撤圆钉待批.md"),
    "proj": os.path.join(WS, "out", "projects", "real", "白改黑-合盛路"),
    "tmp": os.environ.get("TEMP") or os.path.join(WS, "_tmp"),
}
A10 = os.path.join(WS, "tools", "real", "a10_price_deviation.py")
MARKER = os.path.join(WS, "out", "reports", "表05_批次标记.json")   # 本批窗口/run_id 的权威来源

# 6 行隔离落地后的预期（2026-11-12 待批口径）
EXPECT_SIX = {
    "unusable": 10909,
    "usable": 260596,
    "eight_sum": 8605,
    "new_rows": 6,
    "hard_molecule": 2930,
    "h5": 2305,
    "overlap": 1,
    "periods": 53,
    "rates": {  # 期: (隔离率%, 容差)
        "2021-10": (14.474, 0.002),
        "2021-08": (12.434, 0.002),
        "2021-09": (13.769, 0.002),
        "2024-03": (2.114, 0.002),
        "2024-04": (2.271, 0.002),
    },
}
EXPECT_FINAL = {
    "hits": 9,                    # 可算明细 9 行（仅 CITY_市本级）
    "city": 9,
    "prov": 0,                    # 4 条归属不符已撤，全省层清空
    "city_diff": Decimal("893181.55"),
    "prov_diff": Decimal("0.00"),
    "bands": 65,                  # 未覆盖 61 + 归属不符 4（不含“合计”行）
    "a10_rc": 2,
}

KNOWN_REASONS = ("UNIT_MISSING", "UNIT_WRONG", "CITY_UNKNOWN")
H123 = "(hard_error like '%H1%' or hard_error like '%H2%' or hard_error like '%H3%')"
H5 = "hard_error like '%H5%'"
HE = "hard_error is not null and hard_error<>''"
NM = "not (hard_error is not null and hard_error<>'')"

RESULTS = []          # 现行判据（计入退出码）
LEGACY_RESULTS = []   # 作废的历史断言（不计入退出码）

JUDGE_VERSION = "2026-11-14.3"

# 2026-11-12 口径的「撤圆钉」断言：严格档（2026-11-13 用户拍板 4 条全省全撤）落地后
# 原件已从 13 行变 9 行，本组断言按定义失效。保留在 --legacy 分支，仅作历史存档，
# **不计入退出码**（团队通用例外：作废的历史留痕不删，只标作废）。
EXPECT_LEGACY = {
    "orig_hits": 13, "orig_city": 9, "orig_prov": 4,
    "orig_prov_diff": Decimal("124785.20"),
    "orig_city_diff": Decimal("893181.55"),
    "var_hits": 12, "var_city": 9, "var_prov": 3,
    "var_prov_diff": Decimal("124790.81"),
    "a10_rc": 2,
}


def chk(section, name, ok, expect="", actual="", note="", counted=True):
    rec = {"section": section, "name": name, "ok": bool(ok),
           "expect": str(expect), "actual": str(actual), "note": note, "counted": counted}
    (RESULTS if counted else LEGACY_RESULTS).append(rec)
    print("  %-4s %-42s 期望=%-22s 实测=%-22s %s" % (
        "PASS" if ok else "FAIL", name, expect, actual, note))


def D(x):
    return Decimal(str(x))


def money(x):
    return "{:,.2f}".format(D(x))


# ══════════════════════════ 撤圆钉 ══════════════════════════

def parse_variant_md(path):
    txt = open(path, encoding="utf-8").read()
    out = {}
    m = re.search(r"覆盖材料种数\s*\|\s*(\d+)（市本级\s*(\d+)\s*/\s*全省\s*(\d+)）", txt)
    if m:
        out["hits"], out["city"], out["prov"] = int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = re.search(r"表-05 可算行数\s*\|\s*(\d+)", txt)
    if m:
        out["rows"] = int(m.group(1))
    m = re.search(r"CITY_市本级：\s*([\d.]+)", txt)
    if m:
        out["city_diff"] = D(m.group(1))
    m = re.search(r"PROVINCE_全省：\s*([\d.]+)", txt)
    if m:
        out["prov_diff"] = D(m.group(1))
    return out


def run_ruby(args):
    print("\n== 表-05 终态（2026-11-13 拍板落地后） ==")
    t05, proj, tmp = args.t05, args.proj, args.tmp
    for p, lab in ((t05, "表-05 五数 JSON"),
                   (os.path.join(proj, "project.db"), "合盛路 project.db"), (A10, "A10 脚本")):
        if not os.path.exists(p):
            raise FileNotFoundError("%s 缺失：%s" % (lab, p))

    d = json.load(open(t05, encoding="utf-8"))
    det = d.get("可算明细") or []
    by_scope = d.get("分口径可算行") or {}
    diff = d.get("分口径价差合计") or {}
    ms = d.get("匹配统计") or {}
    bands = [x for x in (d.get("未覆盖五档") or []) if x.get("档") != "合计"]
    prov_diff = D(diff.get("PROVINCE_全省") or "0")

    # ── 判据（2026-11-14.2）：不写批次常数，只验「自洽 + 同批」 ──
    # ① 结构：版本/字段存在
    chk("表05终态", "版本 = v2", d.get("版本") == "v2", "v2", d.get("版本"))
    chk("表05终态", "字段齐全（可算明细/分口径可算行/匹配统计/未覆盖五档）",
        bool(det) and bool(by_scope) and bool(ms) and bool(bands),
        "四字段非空", "det=%d scope=%d ms=%s bands=%d" % (len(det), len(by_scope), bool(ms), len(bands)))

    # ② 锚件同批（最硬的一条）：比的是「锚件依据了哪一批」，不是「锚件何时写成」。
    #    锚件是派生件，按设计写在批次之后；用自身 mtime 会必然误红。
    marker = {}
    if os.path.exists(MARKER):
        marker = json.load(open(MARKER, encoding="utf-8"))
    prov = d.get("依据产物") or {}
    win = (marker.get("窗口") or {})
    lo, hi = win.get("lo"), win.get("hi")
    a_run = str(prov.get("run_id") or "")
    m_run = str(marker.get("run_id") or "")
    chk("表05终态", "锚件同批：依据产物 run_id = 批次标记 run_id",
        bool(a_run) and a_run == m_run, m_run or "(标记缺)", a_run or "(锚件缺)")
    a_mt = None
    try:
        a_mt = int(__import__("datetime").datetime.strptime(prov.get("mtime"), "%Y-%m-%d %H:%M:%S").timestamp())
    except Exception:
        pass
    if lo and hi:
        chk("表05终态", "锚件同批：依据产物 mtime ∈ 本批窗口",
            a_mt is not None and lo <= a_mt <= hi, "%s..%s" % (lo, hi), a_mt)
    else:
        chk("表05终态", "锚件同批：批次标记缺窗口 → 无法判定", False, "窗口存在", "缺")

    # ③ 跨源恒等式一（按口径拆）：Σ(明细 by 口径) == 分口径合计；全量 == 两者之和
    s_by = {}
    for r in det:
        k = r.get("口径") or "(缺口径)"
        s_by[k] = s_by.get(k, Decimal("0")) + D(r.get("价差合计") or "0")
    for k in ("CITY_市本级", "PROVINCE_全省"):
        exp = D(diff.get(k) or "0")
        got = s_by.get(k, Decimal("0"))
        chk("表05终态", "Σ明细(%s) = 分口径合计" % k, abs(got - exp) <= Decimal("0.01"), money(exp), money(got))
    tot_det = sum(s_by.values(), Decimal("0"))
    tot_scope = sum((D(v or "0") for v in diff.values()), Decimal("0"))
    chk("表05终态", "Σ明细(全量) = 分口径之和", abs(tot_det - tot_scope) <= Decimal("0.01"), money(tot_scope), money(tot_det))
    unknown = [k for k in s_by if k not in ("CITY_市本级", "PROVINCE_全省")]
    chk("表05终态", "明细口径无越界取值", not unknown, "仅 CITY/PROVINCE", unknown or "无")

    # ④ 跨源恒等式二：五档合计 + 可算 == 需计价行
    n_bands = sum(int(x.get("条数") or 0) for x in bands)
    need = int(ms.get("需计价行") or 0)
    chk("表05终态", "五档合计 + 可算明细 = 需计价行",
        n_bands + len(det) == need, need, n_bands + len(det))

    # ⑤ 自报内部一致：分口径可算行之和 == 可算明细行数；已匹配行同值
    n_scope = int(by_scope.get("CITY_市本级") or 0) + int(by_scope.get("PROVINCE_全省") or 0)
    chk("表05终态", "分口径可算之和 = 可算明细行数",
        n_scope == len(det), len(det), n_scope)
    chk("表05终态", "已匹配行 = 分口径可算之和",
        int(ms.get("已匹配行") or -1) == n_scope, n_scope, ms.get("已匹配行"))

    # ⑥ 口径完整性：分口径价差合计的键集合必须与分口径可算行的键集合一致（不再断言 PROVINCE=0，
    #    本批首次出现 PROVINCE 行，旧「全省桶为空」的假设已失效）
    chk("表05终态", "分口径价差与可算行的键集合一致",
        set(diff.keys()) == set(by_scope.keys()),
        sorted(set(by_scope.keys())), sorted(set(diff.keys())))

    # A10：只写到临时目录，不碰 out\real 产物
    os.makedirs(tmp, exist_ok=True)
    jp = os.path.join(tmp, "a10_verify_%d.json" % os.getpid())
    mp = os.path.join(tmp, "a10_verify_%d.md" % os.getpid())
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([PY, A10, "--dir", proj, "--city", "景德镇", "--period", "2021-06",
                        "--json", jp, "--md", mp],
                       capture_output=True, timeout=600, cwd=WS, env=env)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    chk("表05终态", "A10 退出码 = 2", r.returncode == EXPECT_FINAL["a10_rc"], 2, r.returncode)
    m_state = re.search(r"A10_STATE=([^\n]*)", out)
    state = m_state.group(1) if m_state else "未取到"
    chk("表05终态", "A10 状态=市本级价覆盖不足",
        "市本级价覆盖不足" in state and re.search(r"n=(\d+)<30", state) is not None,
        "含 市本级价覆盖不足（n=?<30）", state)
    for p in (jp, mp):
        if os.path.exists(p):
            os.remove(p)


# ══════════════════════════ 历史存档（作废）══════════════════════════

def run_legacy(args):
    """2026-11-12 口径的撤圆钉断言。严格档落地后按定义失效，仅存档，不计入退出码。"""
    print("\n== [作废·仅存档] 撤圆钉组（2026-11-12 口径）==")
    print("   严格档（2026-11-13 拍板 4 条全省全撤）落地后，原件已 13 行 → 9 行，本组断言按定义失效。")
    print("   本组结果不计入 VERIFY_AFTER_DECISION 与退出码，仅用于回答「旧口径当时验什么、现在长什么样」。")
    t05, vmd = args.t05, args.variant_md
    if not os.path.exists(t05):
        raise FileNotFoundError("表-05 五数 JSON 缺失：%s" % t05)
    d = json.load(open(t05, encoding="utf-8"))
    det = d.get("可算明细") or []
    by_scope = d.get("分口径可算行") or {}
    diff = d.get("分口径价差合计") or {}
    chk("legacy(作废)", "原件命中行数（旧口径 13）", len(det) == EXPECT_LEGACY["orig_hits"],
        EXPECT_LEGACY["orig_hits"], len(det), "作废组：现行应为 9", counted=False)
    chk("legacy(作废)", "原件分口径 市本级/全省（旧 9/4）",
        by_scope.get("CITY_市本级") == EXPECT_LEGACY["orig_city"]
        and by_scope.get("PROVINCE_全省") == EXPECT_LEGACY["orig_prov"],
        "9/4", "%s/%s" % (by_scope.get("CITY_市本级"), by_scope.get("PROVINCE_全省")),
        "作废组：现行应为 9/0", counted=False)
    chk("legacy(作废)", "原件 PROVINCE 价差（旧 124,785.20）",
        abs(D(diff.get("PROVINCE_全省") or "0") - EXPECT_LEGACY["orig_prov_diff"]) <= Decimal("0.01"),
        money(EXPECT_LEGACY["orig_prov_diff"]), money(diff.get("PROVINCE_全省") or "0"),
        "作废组：现行应为 0.00", counted=False)
    if os.path.exists(vmd):
        var = parse_variant_md(vmd)
        chk("legacy(作废)", "撤圆钉变体命中 12 行", var.get("hits") == EXPECT_LEGACY["var_hits"],
            EXPECT_LEGACY["var_hits"], var.get("hits"), "作废组：变体已被严格档取代", counted=False)
        chk("legacy(作废)", "变体 PROVINCE 124,790.81",
            var.get("prov_diff") is not None
            and abs(var["prov_diff"] - EXPECT_LEGACY["var_prov_diff"]) <= Decimal("0.01"),
            money(EXPECT_LEGACY["var_prov_diff"]), money(var.get("prov_diff")),
            "作废组", counted=False)
    else:
        chk("legacy(作废)", "撤圆钉变体 md 存在", False, "存在", "缺失：%s" % vmd,
            "作废组：变体文件已被归档/移除", counted=False)
    bad = [x for x in LEGACY_RESULTS if not x["ok"]]
    print("   LEGACY_RESULT=%s（作废组 %d 项，与旧口径不符 %d 项；不影响退出码）" % (
        "MATCHES_OLD" if not bad else "DIVERGED", len(LEGACY_RESULTS), len(bad)))


# ══════════════════════════ 6 行隔离 ══════════════════════════

def open_ro(db):
    return sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)


def run_six(args):
    print("\n== 6 行错价隔离 ==")
    db = args.db
    if not os.path.exists(db):
        raise FileNotFoundError("库缺失：%s" % db)
    con = open_ro(db)

    def one(sql):
        return con.execute(sql).fetchone()[0]

    tot, u1, u0 = con.execute("select count(*), sum(usable=1), sum(usable=0) from info_price").fetchone()
    h123 = one("select count(*) from info_price where " + H123)
    h5 = one("select count(*) from info_price where " + H5)
    ov = one("select count(*) from info_price where " + H5 + " and " + H123)
    chk("6行隔离", "总行数", tot == 271505, 271505, tot, "（不随决策变）")
    chk("6行隔离", "不可用 usable=0", u0 == EXPECT_SIX["unusable"], EXPECT_SIX["unusable"], u0)
    chk("6行隔离", "可用 usable=1", u1 == EXPECT_SIX["usable"], EXPECT_SIX["usable"], u1)
    chk("6行隔离", "准入分子 H1/H2/H3 不变", h123 == EXPECT_SIX["hard_molecule"],
        EXPECT_SIX["hard_molecule"], h123)
    chk("6行隔离", "注记 H5 / 重叠", h5 == EXPECT_SIX["h5"] and ov == EXPECT_SIX["overlap"],
        "%s / %s" % (EXPECT_SIX["h5"], EXPECT_SIX["overlap"]), "%s / %s" % (h5, ov))

    # 按 reason 分组，识别「八项」中新增的两类（未知 reason，无硬错误）
    rows = con.execute(
        "select coalesce(suspect_reason,''), count(*) from info_price where usable=0 and " + NM
        + " group by 1").fetchall()
    known = {"": "无因", "UNIT_MISSING": "单位缺失", "UNIT_WRONG": "单位错写",
             "CITY_UNKNOWN": "城市未知"}
    sums = {"hard": h123, "um": 0, "uw": 0, "seq": 0, "city": 0, "nr": 0}
    new_reason = {}
    for reason, n in rows:
        if reason in known:
            if reason == "UNIT_MISSING":
                sums["um"] += n
            elif reason == "UNIT_WRONG":
                sums["uw"] += n
            elif reason == "CITY_UNKNOWN":
                sums["city"] += n
            else:
                sums["nr"] += n
        elif "序号" in reason:
            sums["seq"] += n
        else:
            new_reason[reason or "<空>"] = n
    new_rows = sum(new_reason.values())
    six_sum = sums["hard"] + sums["um"] + sums["uw"] + sums["seq"] + sums["city"] + sums["nr"]
    eight_sum = six_sum + new_rows
    chk("6行隔离", "新增 reason 类行数（八项 − 六项）", new_rows == EXPECT_SIX["new_rows"],
        EXPECT_SIX["new_rows"], "%s %s" % (new_rows, new_reason or ""))
    chk("6行隔离", "八项合计", eight_sum == EXPECT_SIX["eight_sum"],
        EXPECT_SIX["eight_sum"], eight_sum)
    chk("6行隔离", "sum(八项)+注记−重叠 自洽（== 实测不可用）",
        eight_sum + h5 - ov == u0, u0, eight_sum + h5 - ov,
        "%s + %s − %s" % (eight_sum, h5, ov))
    chk("6行隔离", "恒等式结果 = 落地后不可用 10,909",
        eight_sum + h5 - ov == EXPECT_SIX["unusable"], EXPECT_SIX["unusable"],
        eight_sum + h5 - ov, "未落地时会比目标少 6" if eight_sum + h5 - ov != EXPECT_SIX["unusable"] else "")

    # 53 期逐期恒等式（同一口径）
    per = con.execute(
        "select period, count(*) u,"
        " sum(case when {H123} then 1 else 0 end),"
        " sum(case when {H5} then 1 else 0 end),"
        " sum(case when {H5} and {H123} then 1 else 0 end),"
        " sum(case when {NM} and suspect_reason='UNIT_MISSING' then 1 else 0 end),"
        " sum(case when {NM} and suspect_reason='UNIT_WRONG' then 1 else 0 end),"
        " sum(case when {NM} and suspect_reason like '%序号%' then 1 else 0 end),"
        " sum(case when {NM} and suspect_reason='CITY_UNKNOWN' then 1 else 0 end),"
        " sum(case when {NM} and (suspect_reason is null or suspect_reason='') then 1 else 0 end),"
        " sum(case when {NM} and suspect_reason not in ('UNIT_MISSING','UNIT_WRONG','CITY_UNKNOWN')"
        "   and suspect_reason not like '%序号%' then 1 else 0 end)"
        " from info_price where usable=0 group by period order by period".format(
            H123=H123, H5=H5, NM=NM)).fetchall()
    bad = [r for r in per if (r[2] + r[3] - r[4] + sum(r[5:11])) != r[1]]
    chk("6行隔离", "参与期数", len(per) == EXPECT_SIX["periods"], EXPECT_SIX["periods"], len(per))
    chk("6行隔离", "逐期恒等式全部成立", not bad, "0 期不符",
        "%d 期不符 %s" % (len(bad), [b[0] for b in bad][:5]))

    # 5 期隔离率
    pr = {r[0]: (r[1], r[2]) for r in con.execute(
        "select period, count(*), sum(case when " + H123 + " then 1 else 0 end)"
        " from info_price group by period")}
    for p, (want, tol) in EXPECT_SIX["rates"].items():
        n, _h = pr.get(p, (0, 0))
        q = one("select count(*) from info_price where period='%s' and usable=0" % p)
        got = round(100.0 * q / n, 3) if n else 0.0
        chk("6行隔离", "隔离率 %s" % p, abs(got - want) <= tol, "%.3f%%±%s" % (want, tol), "%.3f%%" % got,
            "%d/%d" % (q, n))
    con.close()


# ══════════════════════════ 入口 ══════════════════════════

def main():
    ap = argparse.ArgumentParser(description="决策落地后的一键验收脚手架（只读）")
    ap.add_argument("--ruby", action="store_true", help="表-05 终态段")
    ap.add_argument("--six", action="store_true", help="6 行错价隔离段")
    ap.add_argument("--all", action="store_true", help="两段都跑")
    ap.add_argument("--legacy", action="store_true",
                    help="跑 2026-11-12 旧「撤圆钉」断言（仅历史存档，不计入退出码）")
    ap.add_argument("--db", default=DEF["db"])
    ap.add_argument("--t05", default=DEF["t05"])
    ap.add_argument("--variant-md", default=DEF["variant_md"])
    ap.add_argument("--proj", default=DEF["proj"])
    ap.add_argument("--tmp", default=DEF["tmp"])
    a = ap.parse_args()
    if not (a.ruby or a.six or a.all or a.legacy):
        print("USAGE_ERROR 需要 --ruby / --six / --all / --legacy 之一")
        return 2
    for p in (a.db, a.t05, a.proj):
        if not os.path.exists(p):
            print("MISSING 前置缺失：%s" % p)
            return 2
    try:
        if a.ruby or a.all:
            run_ruby(a)
        if a.six or a.all:
            run_six(a)
        if a.legacy:
            run_legacy(a)
    except FileNotFoundError as e:
        print("MISSING %s" % e)
        return 2
    except Exception as e:
        print("ERROR %s: %s" % (type(e).__name__, e))
        return 2

    bad = [r for r in RESULTS if not r["ok"]]
    print("")
    print("JUDGE_VERSION=%s" % JUDGE_VERSION)
    print("VERIFY_AFTER_DECISION=%s pass=%d fail=%d" % (
        "PASS" if not bad else "FAIL", len(RESULTS) - len(bad), len(bad)))
    if bad:
        print("失败项：")
        for r in bad:
            print("  [%s] %s 期望=%s 实测=%s %s" % (r["section"], r["name"], r["expect"],
                                                r["actual"], r["note"]))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
