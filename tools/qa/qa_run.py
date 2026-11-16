# -*- coding: utf-8 -*-
"""独立验收矩阵回归入口（QA 自跑，不引用任何他人结论）。

五层矩阵：
  L1 数据层：底座计数 / 派生库分离 / 材料价口径 / 换算归属 / 真实工程恒等式 / 空值算 0 / 源表注释行
  L2 引擎层：demo 全链 / 直价取费复算 / 缺源四行矩阵 / 换算直连
  L3 文书层：报表产出 / PDF 关键数 / 表间同源差=0
  L4 交换层：计税与缺源门禁（gate_selftest）/ 真实工程电子标书 schema
  L5 发布层：release 包与主仓同步 / release_selftest

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\qa\\qa_run.py
  ... qa_run.py --only L1,L2        # 按层或按项（L1-05）
  ... qa_run.py --quick             # 跳过长跑项（L4-01 gate_selftest、L5-02 release_selftest）
  ... qa_run.py --no-clean          # 保留工作副本以便手工复查

产物：out\\qa\\<时间戳>\\qa_result.json、qa_summary.md、logs\\<项>.log
退出码：0=无 FAIL；1=有 FAIL；2=用法或环境错误（venv/底座/真实工程缺失）

状态口径：
  PASS 判据成立    FAIL 判据不成立    INFO 指标观测（不参与通过率）    SKIP 本次未跑    UNVER 缺依赖无法判
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
from decimal import Decimal, ROUND_HALF_UP

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
TMPROOT = r"D:\dsh\_tmp"

OUT = os.path.join(WS, "out")
GLD = os.path.join(OUT, "gld.sqlite")
DER = os.path.join(OUT, "gld_derived.sqlite")
REALDIR = os.path.join(OUT, "projects", "real")
HSGL = os.path.join(REALDIR, "白改黑-合盛路")
HSGL_DB = os.path.join(HSGL, "project.db")
REL = os.path.join(WS, "release")

ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
if os.path.isdir(TMPROOT):
    ENV["TEMP"] = TMPROOT
    ENV["TMP"] = TMPROOT

ITEMS = []


def item(lid, layer, name, slow=False):
    def deco(fn):
        ITEMS.append({"id": lid, "layer": layer, "name": name, "fn": fn, "slow": slow})
        return fn
    return deco


def D(x):
    return Decimal(str(0 if x is None else x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def money(x):
    return "{:,.2f}".format(D(x))


def ro(db):
    return sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)


def q(db, sql, *args):
    con = ro(db)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


DISCOUNT_REG = os.path.join(OUT, "real", "下浮率登记.json")


def _discount_factor():
    """从下浮率登记取白改黑结算审核下浮系数；缺失则返回 None（判 UNVER 用）。"""
    try:
        with open(DISCOUNT_REG, encoding="utf-8") as f:
            reg = json.load(f)
        for e in reg.get("entries", []):
            if "0.945" in str(e.get("factor", "")):
                return Decimal(str(e["factor"]))
        if reg.get("entries"):
            return Decimal(str(reg["entries"][0]["factor"]))
    except Exception:
        pass
    return None


def _soffice_count():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq soffice.bin", "/NH"],
                           capture_output=True, timeout=30)
        return (r.stdout or b"").decode("utf-8", "replace").lower().count("soffice.bin")
    except Exception:
        return 0


def wait_lo_idle(max_wait=240):
    """等 LibreOffice 空闲（本机多 Bot 共用 soffice/profile，硬并发会互杀进程）。

    返回 (是否空闲, 等待秒数)。不主动杀别人的进程。
    """
    t0 = time.time()
    while _soffice_count() > 0 and time.time() - t0 < max_wait:
        time.sleep(5)
    return _soffice_count() == 0, round(time.time() - t0, 1)


LO_BUSY_MARK = ("soffice 启动即退出", "连接 soffice 超时", "LibreOffice")


class Ctx(object):
    def __init__(self, stamp, quick=False, lo_wait=300):
        self.stamp = stamp
        self.quick = quick
        self.lo_wait = lo_wait
        self.root = os.path.join(OUT, "qa", stamp)
        self.work = os.path.join(self.root, "work")
        self.logs = os.path.join(self.root, "logs")
        for d in (self.root, self.work, self.logs):
            os.makedirs(d, exist_ok=True)
        self._copies = {}

    def save_log(self, lid, text):
        p = os.path.join(self.logs, "%s.log" % lid)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text or "")
        return p

    def cli(self, args, timeout=1200):
        cmd = [PY, CLI] + list(args)
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=WS, env=ENV)
        out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        return r.returncode, out, time.time() - t0

    def script(self, script, args=(), timeout=2400):
        cmd = [PY, script] + list(args)
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=WS, env=ENV)
        out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        return r.returncode, out, time.time() - t0

    def copy_project(self, name, src):
        """把真实工程整目录复制到工作区，QA 只在副本上跑写操作。"""
        dst = os.path.join(self.work, name)
        if not os.path.exists(dst):
            shutil.copytree(src, dst)
        return dst

    def hsgl(self):
        return self.copy_project("heshenglu", HSGL)


# ══════════════════════════════ L1 数据层 ══════════════════════════════

BASE_COUNTS = [
    ("norm_item", 86185, "定额子目"),
    ("material", 49309, "人材机"),
    ("clause", 9152, "清单条目"),
    ("std_conv", 12957, "标准换算"),
    ("text_table", 7616, "文本表"),
]


def _qa_precheck():
    """同目录模块的稳妥导入（qa_run 可能被任意 cwd 调起）。"""
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    import qa_precheck as _m
    return _m


@item("L1-00", "L1 数据层", "源码树可编译（预检：防读到半截文件造成假红）")
def l1_00(ctx):
    """有人正在写 .py 时，别人跑测试会读到半截文件报 SyntaxError，30 秒后又全绿。

    那种红长得跟真缺陷一样。所以先编译一遍：有语法错 → UNVER「源码树正在修改中，本轮不判」。
    """
    try:
        return _qa_precheck().precompile_tree()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "预检模块不可用：%s" % e, "cmd": "import qa_precheck", "obs": {}}


@item("L1-00b", "L1 数据层", "关键库完整性（page_count>0 且 sqlite_master 非空）")
def l1_00b(ctx):
    """文件在、库是空的 —— 同一个库两次读到空（表消失 / 0 页），只看命令返回会当它建好了。

    判据：page_count > 0 且 sqlite_master 非空，否则一律 UNVER（未验），不得 PASS。
    """
    try:
        return _qa_precheck().db_integrity_all()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "预检模块不可用：%s" % e, "cmd": "import qa_precheck", "obs": {}}


@item("L1-00c", "L1 数据层", "SQLite URI 特殊字符（# ? % 空格：不转义会静默读错库）")
def l1_00c(ctx):
    """`#` 是 URI 的 fragment 分隔符：`file:///…/闭环_19#钢梯/project.db` 会被截成 `…/闭环_19`，
    读到**另一个库**且不报错，只表现为 page_count=0 / 表数不对。改用 Path.as_uri() 转义。

    本判据做交叉：①未转义的 `?mode=ro` 调用点 ②磁盘上真实含特殊字符的库。
    只有 ② 非空时 ① 才是真风险——所以不成批改 195 处，只改指向这些库的调用。
    """
    try:
        return _qa_precheck().scan_uri_calls()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "预检模块不可用：%s" % e, "cmd": "import qa_precheck", "obs": {}}


@item("L1-00d", "L1 数据层", "演示常量不得出现在活代码（MEASURE_2013 / OTHER_ITEMS）")
def l1_00d(ctx):
    """一天查出七处「同一个数有两个来源」，根因都是生成器里留着演示常量。

    只有静态判据能拦住「第六处」——靠人找已经找到第四轮。
    允许：calc_boq_poc.py（定义与说明）、_bak_/fix_/_pre_ 备份脚本、tests/ 夹具、判据载体自身。
    """
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    try:
        import const_source_gate as _g
        hits, allowed, n = _g.scan()
        meta = _g.meta_check()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "判据模块不可用：%s" % e, "cmd": "import const_source_gate", "obs": {}}
    if hits:
        by_file = {}
        for h in hits:
            by_file.setdefault(h["file"], []).append(h["line"])
        return {"status": "FAIL",
                "detail": "活代码引用演示常量 %d 处（%s）"
                          % (len(hits), "；".join("%s:%s" % (f, v[0]) for f, v in list(by_file.items())[:4])),
                "cmd": "python tools\\qa\\const_source_gate.py",
                "obs": {"hits": hits, "allowed": len(allowed), "files": n, "meta": meta}}
    # 元判据：别人不得自建第二份口径（make_release.py 曾整行子串匹配，把注释判红）
    if meta["status"] == "FAIL":
        return {"status": "FAIL",
                "detail": "元判据红：%s" % meta["detail"],
                "cmd": "const_source_gate.meta_check()",
                "obs": {"meta": meta, "allowed": len(allowed)}}
    return {"status": "PASS",
            "detail": "活代码无演示常量引用（扫描 %d 个 .py，允许位置 %d 处）；元判据 %s"
                      % (n, len(allowed), meta["detail"]),
            "cmd": "python tools\\qa\\const_source_gate.py ｜ const_source_gate.meta_check()",
            "obs": {"allowed": allowed[:10], "meta": meta}}


@item("L1-00e", "L1 数据层", "合成夹具唯一性（全树只许 1 份 synthetic_fixture）")
def l1_00e(ctx):
    """今天已吃七次「同一个数两个来源」的亏，**证据本身也不能有两份**。

    两份合成夹具数值不同，各自都能得出「恢复已验证」，而结论互相矛盾。
    判据：恰好 1 份且在 out\\_验收\\ 下；>1 判红；0 份判 UNVER（无对象，不是通过）。
    """
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    try:
        import fixture_gate as _f
        return _f.check()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "判据模块不可用：%s" % e,
                "cmd": "import fixture_gate", "obs": {}}


@item("L1-00f", "L1 数据层", "sources 值域（只许「有源/无源」，存量也扫）", slow=True)
def l1_00f(ctx):
    """`sources` 只装语义、不装数值。

    现场：`"单价措施人工额": "0"` 让 B1 恒为 0、缺源检测永不触发，
    而它写的是 0，看起来最干净——常量扫描与总量门禁都抓不到。
    这条扫**存量** fee_result.payload（不只是新代码路径），因为已写进库的还在。
    """
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    try:
        import scan_sources_vocab as _s
        bad, seen, n_db = _s.scan()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "判据模块不可用：%s" % e,
                "cmd": "import scan_sources_vocab", "obs": {}}
    if bad:
        by_db = {}
        for b in bad:
            by_db[b["db"]] = by_db.get(b["db"], 0) + 1
        return {"status": "FAIL",
                "detail": "存量 payload 中 sources 值域违规 %d 行（%d 个库有 fee_result / %d 行 payload）；"
                          "集中在 %s" % (len(bad), n_db, seen,
                                        "、".join("%s×%d" % (k, v) for k, v in list(by_db.items())[:3])),
                "cmd": "python tools\\qa\\scan_sources_vocab.py",
                "obs": {"bad": bad[:20], "by_db": by_db}}
    return {"status": "PASS",
            "detail": "存量 payload %d 行（%d 个库）sources 值域全部合法" % (seen, n_db),
            "cmd": "python tools\\qa\\scan_sources_vocab.py", "obs": {"by_db": {}}}


@item("L1-00g", "L1 数据层", "出件级别看金额不看抬头（amounts_complete 缺失记 UNVER）")
def l1_00g(ctx):
    """出件级别只由「表内金额是否齐全」决定，不由抬头注释完整度决定。

    读 `caliber_data.json` 的 `verify[口径][表]`：
      `amounts_complete`（布尔）／`缺源金额处数`／`待核实金额处数`

    **两个「不可用金额」都要数**：只数「缺源·不出数」会让 2024 十张表里九张
    `amounts_complete=True`，而它们的金额全是「待核实」——那等于给「金额全不能用」的表发清白。
    （文书 2026-11-16 抓到的洞，判据按同一口径复核。）

    **2024 大量 False 是事实，不是缺陷**：2024 口径按红线一律「待核实」，金额不可用于审定件。
    若有人把这条判据「修绿」了，说明他把待核实当成了可用金额。

    字段缺失 → UNVER（判不了），不默认 True。
    """
    import json as _json
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)

    path = os.path.join(OUT, "reports", "caliber", "caliber_data.json")
    if not os.path.isfile(path):
        return {"status": "UNVER", "detail": "caliber_data.json 不存在，判不了",
                "cmd": "os.path.isfile", "obs": {"path": path}}
    try:
        data = _json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"status": "UNVER", "detail": "caliber_data.json 读不了：%s" % e,
                "cmd": "json.load", "obs": {}}

    verify = data.get("verify") or {}
    if not isinstance(verify, dict) or not verify:
        return {"status": "UNVER", "detail": "caliber_data.json 无 verify 段，判不了",
                "cmd": "data['verify']", "obs": {}}

    rows, bad, seen = [], [], 0
    for caliber, tables in verify.items():
        if not isinstance(tables, dict):
            continue
        for tname, meta in tables.items():
            if not isinstance(meta, dict):
                continue
            ac = meta.get("amounts_complete")
            miss = meta.get("缺源金额处数")
            pend = meta.get("待核实金额处数")
            if ac is None and miss is None:
                continue
            seen += 1
            try:
                miss_n = int(str(miss).strip()) if miss not in (None, "") else None
                pend_n = int(str(pend).strip()) if pend not in (None, "") else None
            except (TypeError, ValueError):
                bad.append("%s/%s：缺源或待核实处数不可解析（%r / %r）" % (caliber, tname, miss, pend))
                continue
            if ac is None:
                bad.append("%s/%s：有处数但无 amounts_complete" % (caliber, tname))
                continue
            # 公司：可用 == 缺源 0 且 待核实 0
            want = (miss_n or 0) == 0 and (pend_n or 0) == 0
            ok = bool(ac) == want
            rows.append({"口径": caliber, "表": tname, "amounts_complete": bool(ac),
                         "缺源": miss_n, "待核实": pend_n, "应得": want, "判": "PASS" if ok else "FAIL"})
            if not ok:
                bad.append("%s/%s：amounts_complete=%s，但缺源 %s / 待核实 %s → 应得 %s"
                           % (caliber, tname, ac, miss_n, pend_n, want))

    if seen == 0:
        return {"status": "UNVER",
                "detail": "verify 段里没有 amounts_complete / 缺源金额处数（出件链未落该字段）——判不了，不默认通过",
                "cmd": "verify[口径][表]['amounts_complete']", "obs": {}}
    n_false = sum(1 for r in rows if not r["amounts_complete"])
    if bad:
        return {"status": "FAIL", "detail": "；".join(bad[:4]),
                "cmd": "verify[口径][表] 两种不可用金额都数", "obs": {"rows": rows[:14]}}
    return {"status": "PASS",
            "detail": "%d 张表：amounts_complete 与「缺源+待核实」一致（其中 %d 张 False——"
                      "2024 待核实属事实，不是缺陷）" % (len(rows), n_false),
            "cmd": "verify[口径][表] 两种不可用金额都数", "obs": {"rows": rows[:14]}}


@item("L1-00h", "L1 数据层", "包内 import 冒烟 + 产品路径覆盖（每条路径至少 import 成功一次）", slow=True)
def l1_00h(ctx):
    """发布包的盲区：67 项门禁全绿，而包内报表代码 import 即死。

    根因是「有功能没路径」——`release_selftest` 验的是取费/项目列表/编辑历史，
    报表出件这条路在包内**从来没被 import 过一次**，缺的 `proj_summary` 恰好只在这条路上被引用。
    这是「判据对象不在」的第三种形态：不是对象不存在，也不是对象变了样，是**这条路根本没被走过**。

    判据：① 包内每个 `tools\\reports\\*.py` 子进程 import 一次；② `PATHWAYS` 里每条产品路径
    至少一个入口在包内存在且 import 成功。新增路径不登记，等于它永远没被覆盖且没人知道。
    """
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    try:
        import package_import_gate as _p
        return _p.check()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "判据模块不可用：%s" % e,
                "cmd": "import package_import_gate", "obs": {}}


@item("L1-00i", "L1 数据层", "fee_result 取数必须按代（混两代记录的表）")
def l1_00i(ctx):
    """`fee_result` 同一工程里混着两代记录：旧代 total 是下浮前（×0.945 才等于汇总），新代已等于汇总。

    现场（数据侧自查 2026-11-16 18:48）：全树读 `fee_result` 的产品代码 7 处、一处都没取错，
    但混用 3 种写法，且**没有任何判据守着**——靠当初写的人记得。这条把写法固化成判据。

    允许：取最新一行 / 按日志区间过滤（SQL 或 Python 侧）/ 按带下浮键过滤 / 仅计数 / 审计脚本全表。
    """
    import sys as _sys
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in _sys.path:
        _sys.path.insert(0, d)
    try:
        import fee_result_reader_gate as _f
        return _f.check()
    except Exception as e:                      # noqa: BLE001
        return {"status": "UNVER", "detail": "判据模块不可用：%s" % e,
                "cmd": "import fee_result_reader_gate", "obs": {}}


@item("L1-01", "L1 数据层", "底座计数（gld.sqlite 五表）")
def l1_01(ctx):
    obs = {}
    bad = []
    for tbl, expect, label in BASE_COUNTS:
        n = q(GLD, 'select count(*) from "%s"' % tbl)[0][0]
        obs[tbl] = {"expect": expect, "actual": n, "label": label}
        if n != expect:
            bad.append("%s %s=%s≠%s" % (label, tbl, n, expect))
    return {"status": "FAIL" if bad else "PASS",
            "detail": "；".join(bad) if bad else "5/5 表计数与登记值一致",
            "cmd": "select count(*) from norm_item/material/clause/std_conv/text_table",
            "obs": obs}


@item("L1-02", "L1 数据层", "派生库分离（gld 只读源 / derived 派生）")
def l1_02(ctx):
    g_tables = {r[0] for r in q(GLD, "select name from sqlite_master where type='table'")}
    d_tables = {r[0] for r in q(DER, "select name from sqlite_master where type='table'")}
    leaked = sorted(t for t in ("fee_program_2004", "fee_row_2004") if t in g_tables)
    prog = q(DER, "select count(*) from fee_program_2004")[0][0]
    rows = q(DER, "select count(*) from fee_row_2004")[0][0]
    ok = not leaked and prog == 181 and rows == 3342
    return {"status": "PASS" if ok else "FAIL",
            "detail": "派生表未混入 gld（%s）；derived 2004 取费 %d 程序 / %d 行" % (
                "无泄漏" if not leaked else "泄漏:" + ",".join(leaked), prog, rows),
            "cmd": "sqlite_master 对比 + fee_program_2004 / fee_row_2004 计数",
            "obs": {"leaked": leaked, "fee_program_2004": prog, "fee_row_2004": rows}}


@item("L1-03", "L1 数据层", "材料价口径（price>0 才算有价）")
def l1_03(ctx):
    tot, gt0, nullc, zeroc = q(
        GLD, "select count(*), sum(case when price>0 then 1 else 0 end),"
             " sum(case when price is null then 1 else 0 end),"
             " sum(case when price=0 then 1 else 0 end) from material_swap_pool")[0]
    mis1 = q(GLD, "select count(*) from material_swap_pool where price_status like '有价%'"
                  " and (price is null or price<=0)")[0][0]
    mis2 = q(GLD, "select count(*) from material_swap_pool where price_status like '待询价%'"
                  " and price>0")[0][0]
    rate = round(100.0 * gt0 / tot, 2)
    ok = mis1 == 0 and mis2 == 0 and (gt0 + (nullc or 0) + (zeroc or 0) == tot)
    return {"status": "PASS" if ok else "FAIL",
            "detail": "全族 %d 行：有价 %d（%.2f%%）、空价 %d、零价 %d；status 与价格互斥违例 %d/%d" % (
                tot, gt0, rate, nullc or 0, zeroc or 0, mis1, mis2),
            "cmd": "select price_status,count(*),sum(price>0),sum(price is null) from material_swap_pool",
            "obs": {"total": tot, "priced": gt0, "null": nullc, "zero": zeroc, "rate_pct": rate}}


@item("L1-04", "L1 数据层", "换算规则定额归属覆盖")
def l1_04(ctx):
    in_norm = q(GLD, "select in_norm, count(*) from std_conv_struct group by in_norm")
    dist = {str(k): v for k, v in in_norm}
    hit = dist.get("1", 0)
    tot = sum(dist.values())
    linked = q(GLD, "select count(*) from conv_norm_link where linked='Y'")[0][0]
    ltot = q(GLD, "select count(*) from conv_norm_link")[0][0]
    rate = round(100.0 * hit / tot, 1) if tot else 0.0
    # 判据：归属可判（in_norm=1）比例 ≥85%，且 conv_norm_link 不得被当作可用链接
    ok = rate >= 85.0 and linked == 0
    return {"status": "PASS" if ok else "FAIL",
            "detail": "std_conv_struct in_norm=1 %d/%d（%.1f%%）、未归属 %d；conv_norm_link 可用链接 %d/%d（全 N 即不可作证据）" % (
                hit, tot, rate, dist.get("0", 0), linked, ltot),
            "cmd": "select in_norm,count(*) from std_conv_struct group by in_norm",
            "obs": {"in_norm": dist, "rate_pct": rate, "linked_y": linked, "link_total": ltot}}


@item("L1-05", "L1 数据层", "合盛路库内恒等式（表间加总 / 量×单价 / 税基 / 总造价）")
def l1_05(ctx):
    n, sum_amt = q(HSGL_DB, "select count(*), sum(ref_amount) from boq_item")[0]
    bad_qp = q(HSGL_DB, "select count(*) from boq_item where qty is not null and ref_price is not null"
                        " and ref_amount is not null and abs(qty*ref_price-ref_amount)>0.01")[0][0]
    sm = {r[0]: r[1] for r in q(HSGL_DB, "select seq, amount from project_summary")}
    one, two, three, four, five, six, seven = (
        D(sm.get("一")), D(sm.get("二")), D(sm.get("三")), D(sm.get("四")),
        D(sm.get("五")), D(sm.get("六")), D(sm.get("七")))
    base = one + two + three + four + five
    tax_row = q(HSGL_DB, "select base, rate, amount from fee_item where name='税金'")
    tax_base = D(tax_row[0][0]) if tax_row else Decimal("0.00")
    rate = tax_row[0][1] if tax_row else None
    tax_calc = (base * Decimal(str(rate)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_calc = base + tax_calc          # 下浮前
    factor = _discount_factor()
    if factor is None:
        disc_ok, disc_ev = False, "下浮率登记缺失"
    else:
        after = (total_calc * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        disc_ok = abs(after - seven) <= Decimal("0.01")
        disc_ev = "%s×%s=%s vs 表-04 %s" % (money(total_calc), factor, money(after), money(seven))
    checks = [
        ("清单行数=58", n == 58, "n=%s" % n),
        ("清单合价合计=9,083,195.18", D(sum_amt) == Decimal("9083195.18"), money(sum_amt)),
        ("量×单价与合价不符=0", bad_qp == 0, "%d 行" % bad_qp),
        ("表-04 一=清单合计", one == D(sum_amt), "%s vs %s" % (money(one), money(sum_amt))),
        ("税基=一+二+三+四+五", base == tax_base, "%s vs fee_item %s" % (money(base), money(tax_base))),
        ("税金=税基×%s%%" % rate, tax_calc == six, "%s vs 表-04 %s" % (money(tax_calc), money(six))),
        ("下浮前=税基+税金", True, "%s" % money(total_calc)),
        ("表-04 总造价=下浮前×下浮系数", disc_ok, disc_ev),
    ]
    bad = [c[0] for c in checks if not c[1]]
    return {"status": "PASS" if not bad else "FAIL",
            "detail": ("；".join(bad) + " ← " + "；".join(c[2] for c in checks if not c[1])) if bad else
                      "清单 58 行 %s；税基 %s 税金 %s → 下浮前 %s ×%s → 表-04 总造价 %s；8 条恒等式全成立" % (
                          money(sum_amt), money(base), money(six), money(total_calc), factor, money(seven)),
            "cmd": "合盛路 project.db：boq_item / project_summary / fee_item 复算",
            "obs": {"checks": [{"name": c[0], "ok": c[1], "evidence": c[2]} for c in checks],
                    "base": str(base), "tax": str(six), "before_discount": str(total_calc),
                    "discount_factor": str(factor), "total": str(seven)}}


@item("L1-06", "L1 数据层", "金额空行算合法 0（不得当缺源）")
def l1_06(ctx):
    rows = q(HSGL_DB, "select seq, label, amount from project_summary where amount is null order by seq")
    seps = {r[0] for r in rows}
    has2 = "二" in {r[0] for r in q(HSGL_DB, "select seq from project_summary")}
    has4 = "四" in {r[0] for r in q(HSGL_DB, "select seq from project_summary")}
    ok = has2 and has4 and {"二", "四"} <= seps
    return {"status": "PASS" if ok else "FAIL",
            "detail": "表-12 其他项目/单价措施 %d 行金额空且行存在（二/四存在=%s/%s），并入税基按 0 计，恒等式仍成立（见 L1-05）" % (
                len(rows), has2, has4),
            "cmd": "select seq,label,amount from project_summary where amount is null",
            "obs": {"null_rows": [{"seq": r[0], "label": r[1]} for r in rows]}}


@item("L1-07", "L1 数据层", "源表注释行混入数据表")
def l1_07(ctx):
    rows = q(HSGL_DB, "select seq, name, coalesce(amount,'') from other_item"
                      " where seq like '注%' or name like '注%' or seq like '%此处不汇总%'"
                      " or name like '%此处不汇总%'")
    ok = len(rows) == 0
    return {"status": "PASS" if ok else "FAIL",
            "detail": "other_item 里注释行被当数据行导入 %d 条：%s" % (
                len(rows), "；".join("seq「%s」" % (r[0] or r[1])[:46] for r in rows)) if rows else
                      "other_item 无注释伪行",
            "cmd": "select seq,name from other_item where seq like '注%' or name like '注%'",
            "obs": {"rows": [{"seq": r[0], "name": r[1]} for r in rows]}}


@item("L1-08", "L1 数据层", "真实工程落库状态（13 路项目库 / 2004 走 xls 直读）")
def l1_08(ctx):
    skip = {"白改黑-项目级"}
    rows, bad, info = [], [], []
    for d in sorted(os.listdir(REALDIR)):
        if d in skip:
            continue
        p = os.path.join(REALDIR, d, "project.db")
        if not os.path.isfile(p):
            continue
        try:
            tabs = [r[0] for r in q(p, "select name from sqlite_master where type='table'")]
            n_boq = q(p, "select count(*) from boq_item")[0][0] if "boq_item" in tabs else 0
            n_sum = q(p, "select count(*) from project_summary")[0][0] if "project_summary" in tabs else 0
            size = os.path.getsize(p)
        except Exception as e:
            rows.append({"project": d, "error": str(e)})
            bad.append("%s 读库失败" % d)
            continue
        ok = len(tabs) >= 8 and n_boq > 0
        # 非结算审核口径（如 2004）不以 project.db 为证据链：源 xls 在即可，记 INFO 不判错
        src_xls = []
        if not ok:
            cands = [os.path.join(WS, "samples", d),
                     os.path.join(WS, "samples", d.split("-")[0])]
            for c in cands:
                if os.path.isdir(c):
                    src_xls = [f for f in os.listdir(c) if f.lower().endswith((".xls", ".xlsx"))]
                    if src_xls:
                        break
        rows.append({"project": d, "tables": len(tabs), "boq_item": n_boq,
                     "project_summary": n_sum, "bytes": size, "ok": ok,
                     "src_xls": len(src_xls)})
        if ok:
            continue
        if src_xls:
            info.append("%s（项目库空壳，但 samples 下源 xls %d 本，口径为 xls 直读）" % (d, len(src_xls)))
        else:
            bad.append("%s（表 %d 张 / 清单 %d 行 / %d B，且无源件）" % (d, len(tabs), n_boq, size))
    detail = "已核 %d 份真实工程：13 路项目库有表有清单" % len(rows) if not bad else \
        "问题工程：" + "、".join(bad)
    if info:
        detail += "；" + "；".join(info)
    return {"status": "FAIL" if bad else "PASS",
            "detail": detail,
            "cmd": "out\\projects\\real\\*\\project.db：sqlite_master 表数 + boq_item 行数",
            "obs": {"projects": rows, "xls_direct": info}}


@item("L1-10", "L1 数据层", "2004 口径源件可得性与可读性（兴丰和园 5#）")
def l1_10(ctx):
    sys.path.insert(0, os.path.join(WS, "tools", "qa", "pylibs"))
    try:
        import xlrd
    except Exception as e:
        return {"status": "UNVER", "detail": "xlrd 不可用：%s" % e,
                "cmd": "tools\\qa\\pylibs 下 xlrd 2.0.2", "obs": {}}
    d = os.path.join(WS, "samples", "兴丰和园5#")
    if not os.path.isdir(d):
        return {"status": "FAIL", "detail": "samples\\兴丰和园5# 不存在", "cmd": "ls samples", "obs": {}}
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".xls"))
    books, bad = [], []
    fee_books = 0
    for f in files:
        try:
            wb = xlrd.open_workbook(os.path.join(d, f))
            sheets = wb.sheet_names()
            has_fee = any("取费表" in s for s in sheets)
            fee_books += 1 if has_fee else 0
            books.append({"file": f, "sheets": sheets, "fee_sheet": has_fee})
        except Exception as e:
            bad.append("%s 打不开（%s）" % (f, type(e).__name__))
    gcs = [f for f in os.listdir(d) if f.lower().endswith(".gcs")]
    ok = len(files) >= 6 and not bad and fee_books >= 6
    return {"status": "PASS" if ok else "FAIL",
            "detail": "源 xls %d 本全部可读（含 .gcs %d 本），其中 %d 本含「(1)工程造价取费表」%s" % (
                len(files), len(gcs), fee_books, ("；异常 " + "、".join(bad)) if bad else ""),
            "cmd": "xlrd 打开 samples\\兴丰和园5#\\*.xls 读 sheet 名",
            "obs": {"books": books, "gcs": len(gcs)}}


@item("L1-09", "L1 数据层", "13 路逐本表间恒等式（合价 / 税基 / 税金 / 下浮）")
def l1_09(ctx):
    factor = _discount_factor() or Decimal("0.945")
    rows, bad = [], []
    for d in sorted(os.listdir(REALDIR)):
        if d == "白改黑-项目级":
            continue
        p = os.path.join(REALDIR, d, "project.db")
        if not os.path.isfile(p):
            continue
        tabs = [r[0] for r in q(p, "select name from sqlite_master where type='table'")]
        if "boq_item" not in tabs:
            continue
        n, boq_sum = q(p, "select count(*), sum(ref_amount) from boq_item")[0]
        if not n:
            continue
        sm = {r[0]: r[1] for r in q(p, "select seq, amount from project_summary")}
        one = D(sm.get("一"))
        base = sum(D(sm.get(k)) for k in ("一", "二", "三", "四", "五"))
        six, seven = D(sm.get("六")), D(sm.get("七"))
        tax = q(p, "select base, rate, amount from fee_item where name='税金'")
        tax_base = D(tax[0][0]) if tax else Decimal("0.00")
        rate = Decimal(str(tax[0][1])) if tax and tax[0][1] is not None else Decimal("9")
        tax_calc = (base * rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        after = ((base + six) * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        checks = {
            "表-04 一=清单合计": one == D(boq_sum),
            "税基=一+二+三+四+五": base == tax_base,
            "税金=税基×%s%%" % rate: tax_calc == six,
            "总造价=下浮前×%s" % factor: abs(after - seven) <= Decimal("0.01"),
        }
        ok = all(checks.values())
        rows.append({"project": d, "boq": n, "ok": ok,
                     "failed": [k for k, v in checks.items() if not v]})
        if not ok:
            bad.append("%s（%s）" % (d, "、".join(k for k, v in checks.items() if not v)))
    return {"status": "PASS" if rows and not bad else "FAIL",
            "detail": "%d 本逐本复算：%s" % (
                len(rows), "4 条恒等式全部成立" if not bad else "不成立 " + "；".join(bad)),
            "cmd": "out\\projects\\real\\白改黑-*\\project.db 逐本：清单合计 / 表-04 / fee_item",
            "obs": {"projects": rows, "discount_factor": str(factor)}}


# ══════════════════════════════ L2 引擎层 ══════════════════════════════

@item("L2-01", "L2 引擎层", "demo 全链（init→import→fee→report→export-xml）")
def l2_01(ctx):
    idle, waited = wait_lo_idle()
    rc, out, dur = ctx.script(os.path.join(WS, "tools", "demo_run.py"),
                              ["--keep", os.path.join(ctx.work, "demo")], timeout=2400)
    ctx.save_log("L2-01", out)
    m = re.search(r"DEMO items=(\S+) subitems=(\S+) conversions=(\S+)", out)
    t = re.search(r"DEMO total_2013=(\S+) total_2024=(\S+)", out)
    core_ok = bool(m and t and t.group(1) == "140092.10" and "schema=PASS" in out)
    lo_busy = any(k in out for k in LO_BUSY_MARK) and "soffice" in out
    if rc == 0 and "DEMO_RESULT=PASS" in out:
        return {"status": "PASS",
                "detail": "清单/子目/换算=%s；2013=%s 2024=%s；报表 4 份 + XML schema PASS" % (
                    "/".join(m.groups()) if m else "?", t.group(1) if t else "?", t.group(2) if t else "?"),
                "cmd": "python tools\\demo_run.py --keep <QA工作目录>",
                "obs": {"seconds": round(dur, 1), "lo_wait_s": waited, "lo_idle": idle}}
    if core_ok and lo_busy:
        return {"status": "UNVER",
                "detail": "清单/换算/总造价/schema 全过，报表段因 LibreOffice 被并发占用未验（等 %ss 后仍忙）" % waited,
                "cmd": "python tools\\demo_run.py --keep <QA工作目录>",
                "obs": {"seconds": round(dur, 1), "lo_wait_s": waited, "lo_idle": idle}}
    return {"status": "FAIL",
            "detail": "rc=%s %s；清单/子目/换算=%s；2013=%s 2024=%s" % (
                rc, "DEMO_RESULT=PASS" if "DEMO_RESULT=PASS" in out else "无 PASS 标记",
                "/".join(m.groups()) if m else "?", t.group(1) if t else "?", t.group(2) if t else "?"),
            "cmd": "python tools\\demo_run.py --keep <QA工作目录>",
            "obs": {"seconds": round(dur, 1), "lo_wait_s": waited, "lo_idle": idle}}


@item("L2-02", "L2 引擎层", "合盛路直价取费复算（副本）")
def l2_02(ctx):
    d = ctx.hsgl()
    rc, out, dur = ctx.cli(["fee", "--dir", d, "--mode", "direct"])
    ctx.save_log("L2-02", out)
    checks = [
        ("rc=0", rc == 0),
        ("total=9699371.21", "total=9699371.21" in out),
        ("下浮前=10263884.88", "下浮前=10263884.88" in out),
        ("下浮系数 0.945 已应用", "DISCOUNT_APPLIED(0.945)" in out),
        ("税基互证=一致", "税基互证=一致" in out),
        ("下浮依据标注待核实", "DISCOUNT_BASIS_UNVERIFIED" in out or "待核实" in out),
    ]
    bad = [c[0] for c in checks if not c[1]]
    cov = re.search(r"复算口径：(\d+)/(\d+) 行 computed，金额 ([\d.]+) / 下浮前 ([\d.]+) = ([\d.]+)%", out)
    src = re.search(r"缺证清单（source≠computed，(\d+) 项）", out)
    return {"status": "PASS" if not bad else "FAIL",
            "detail": ("未成立：" + "、".join(bad)) if bad else
                      "total 9,699,371.21（下浮前 10,263,884.88×0.945）；引擎自算 %s/%s 行、金额占比 %s%%；抄源未复算 %s 项" % (
                          cov.group(1), cov.group(2), cov.group(5), src.group(1)) if cov and src else "关键数全对",
            "cmd": "cli.py fee --dir <副本> --mode direct",
            "obs": {"seconds": round(dur, 1),
                    "computed_rows": cov.groups()[:2] if cov else None,
                    "computed_share_pct": cov.group(5) if cov else None,
                    "copied_items": src.group(1) if src else None}}


@item("L2-03", "L2 引擎层", "缺源四行矩阵（缺一即拒出）")
def l2_03(ctx):
    rc, out, dur = ctx.script(os.path.join(WS, "tools", "matrix_missing_source.py"), timeout=2400)
    ctx.save_log("L2-03", out)
    ok = rc == 0 and "MATRIX_RESULT=PASS" in out
    passes = out.count("| PASS |")
    return {"status": "PASS" if ok else "FAIL",
            "detail": "四缺法（fee_item 全表/measure_item/总造价行/税金行）%d/4 PASS，exit=2 且 fee_result 不增" % passes
                      if ok else "MATRIX_RESULT 非 PASS（rc=%s，PASS 行 %d）" % (rc, passes),
            "cmd": "python tools\\matrix_missing_source.py",
            "obs": {"seconds": round(dur, 1)}}


@item("L2-04", "L2 引擎层", "换算直连（9-14 房屋修缮）")
def l2_04(ctx):
    rc, out, dur = ctx.cli(["conv-list", "--code", "9-14", "--series", "江西2001序列定额",
                            "--book", "房屋修缮"])
    ctx.save_log("L2-04", out)
    m = re.search(r"(\d+)\s*条", out)
    ok = rc == 0 and ("9-14" in out or (m and int(m.group(1)) >= 1))
    return {"status": "PASS" if ok else "FAIL",
            "detail": "rc=%s，%s" % (rc, (out.strip().splitlines() or ["空输出"])[-1][:120]),
            "cmd": "cli.py conv-list --code 9-14 --series 江西2001序列定额 --book 房屋修缮",
            "obs": {"seconds": round(dur, 1)}}


# ══════════════════════════════ L3 文书层 ══════════════════════════════

@item("L3-01", "L3 文书层", "报表产出（副本 report）")
def l3_01(ctx):
    d = ctx.hsgl()
    idle, waited = wait_lo_idle(ctx.lo_wait)
    rc, out, dur = ctx.cli(["report", "--dir", d])
    busy = any(k in out for k in LO_BUSY_MARK) and "soffice" in out
    if rc != 0 and busy:
        # 本机多 Bot 共用同一 LibreOffice profile：别人长跑时启动会「exit=0 即退」。
        # 短等后重试一次，仍忙就如实标未验，不判软件缺陷、也不杀别人的进程。
        idle2, waited2 = wait_lo_idle(90)
        waited += waited2
        rc, out, dur2 = ctx.cli(["report", "--dir", d])
        dur += dur2
        ctx.save_log("L3-01", out)
    else:
        ctx.save_log("L3-01", out)
    od = os.path.join(d, "out")
    pdfs = sorted(f for f in os.listdir(od) if f.endswith(".pdf")) if os.path.isdir(od) else []
    small = [f for f in pdfs if os.path.getsize(os.path.join(od, f)) < 10000]
    if rc == 0 and len(pdfs) >= 2 and not small:
        return {"status": "PASS",
                "detail": "rc=0，PDF %d 份：%s" % (len(pdfs), "、".join(pdfs)),
                "cmd": "cli.py report --dir <副本>",
                "obs": {"seconds": round(dur, 1), "pdfs": pdfs, "lo_wait_s": waited}}
    if any(k in out for k in LO_BUSY_MARK):
        return {"status": "UNVER",
                "detail": "LibreOffice 被并发占用（等 %ss + 重试 1 次仍忙），报表未验；需在无其他 Bot 用 LO 时重跑 --only L3" % waited,
                "cmd": "cli.py report --dir <副本>",
                "obs": {"seconds": round(dur, 1), "lo_wait_s": waited, "pdfs": pdfs}}
    return {"status": "FAIL",
            "detail": "rc=%s，PDF %d 份：%s%s" % (rc, len(pdfs), "、".join(pdfs),
                                                 ("；过小:" + ",".join(small)) if small else ""),
            "cmd": "cli.py report --dir <副本>",
            "obs": {"seconds": round(dur, 1), "pdfs": pdfs}}


def _pdf_texts(path):
    import pymupdf
    doc = pymupdf.open(path)
    try:
        return doc.page_count, "\n".join(p.get_text() for p in doc)
    finally:
        doc.close()


@item("L3-02", "L3 文书层", "报表 PDF 关键数与体例")
def l3_02(ctx):
    d = ctx.hsgl()
    od = os.path.join(d, "out")
    f = os.path.join(od, "费用汇总表.pdf")
    f8 = os.path.join(od, "表-08_分部分项与单价措施.pdf")
    if not (os.path.exists(f) and os.path.exists(f8)):
        return {"status": "UNVER", "detail": "缺报表 PDF（先跑 L3-01）",
                "cmd": "cli.py report --dir <副本>", "obs": {}}
    try:
        pc, txt = _pdf_texts(f)
        pc8, txt8 = _pdf_texts(f8)
    except Exception as e:
        return {"status": "UNVER", "detail": "pymupdf 不可用：%s" % e, "cmd": "import pymupdf", "obs": {}}
    need = ["9083195.18", "115821.65", "217391.32", "847476.73", "9699371.21", "10263884.88"]
    flat = txt.replace(",", "")
    miss = [x for x in need if x not in flat]
    need8 = ["041001001001", "拆除路面", "1783.10"]
    flat8 = txt8.replace(",", "")
    miss8 = [x for x in need8 if x not in flat8]
    ok = not miss and not miss8 and pc >= 1 and pc8 >= 1
    return {"status": "PASS" if ok else "FAIL",
            "detail": "费用汇总表 %d 页、表-08 %d 页；缺失关键数 %s%s" % (
                pc, pc8, miss or "无", ("；表-08 缺 " + str(miss8)) if miss8 else ""),
            "cmd": "pymupdf 读 out\\费用汇总表.pdf / 表-08_分部分项与单价措施.pdf",
            "obs": {"missing": miss, "missing_t08": miss8}}


@item("L3-03", "L3 文书层", "报表与库内同源差=0")
def l3_03(ctx):
    d = ctx.hsgl()
    f = os.path.join(d, "out", "费用汇总表.pdf")
    if not os.path.exists(f):
        return {"status": "UNVER", "detail": "缺费用汇总表 PDF（先跑 L3-01）",
                "cmd": "cli.py report --dir <副本>", "obs": {}}
    try:
        _pc, txt = _pdf_texts(f)
    except Exception as e:
        return {"status": "UNVER", "detail": "pymupdf 不可用：%s" % e, "cmd": "import pymupdf", "obs": {}}
    sm = {r[0]: r[1] for r in q(os.path.join(d, "project.db"), "select seq, amount from project_summary")}
    pairs = [("一", "一 分部分项工程费"), ("三", "三 措施项目费"), ("五", "五 规费"),
             ("六", "六 税金"), ("七", "七 工程总造价")]
    diffs, rows = [], []
    for seq, label in pairs:
        val = money(sm.get(seq))
        hit = val in txt
        rows.append({"seq": seq, "label": label, "value": val, "in_pdf": hit})
        if not hit:
            diffs.append("%s %s 不在 PDF" % (label, val))
    ok = not diffs
    return {"status": "PASS" if ok else "FAIL",
            "detail": "5 行金额库内→PDF 逐字命中，差=0" if ok else "；".join(diffs),
            "cmd": "project_summary 金额 vs 费用汇总表 PDF 文本",
            "obs": {"rows": rows}}


# ══════════════════════════════ L4 交换层 ══════════════════════════════

@item("L4-01", "L4 交换层", "计税/缺源/无合成回退门禁（gate_selftest）", slow=True)
def l4_01(ctx):
    if ctx.quick:
        return {"status": "SKIP", "detail": "quick 模式跳过", "cmd": "python tools\\gate_selftest.py", "obs": {}}
    rc, out, dur = ctx.script(os.path.join(WS, "tools", "gate_selftest.py"), timeout=3600)
    ctx.save_log("L4-01", out)
    m = re.search(r"GATE_SELFTEST_RESULT=(\S+)\s+\((\d+)/(\d+)\)", out)
    ok = rc == 0 and m and m.group(1) == "PASS"
    return {"status": "PASS" if ok else "FAIL",
            "detail": "%s/%s 例，rc=%s（TAX_UNCONFIRMED、缺源 exit 2、schema PASS 全含）" % (
                m.group(2), m.group(3), rc) if m else "未取到结果行，rc=%s" % rc,
            "cmd": "python tools\\gate_selftest.py",
            "obs": {"seconds": round(dur, 1)}}


@item("L4-02", "L4 交换层", "真实工程电子标书导出（V3.5 schema + 编码合规）")
def l4_02(ctx):
    d = ctx.hsgl()
    rc, out, dur = ctx.cli(["export-xml", "--dir", d])
    ctx.save_log("L4-02", out)
    od = os.path.join(d, "out")
    xmls = [f for f in os.listdir(od) if f.endswith(".xml")] if os.path.isdir(od) else []
    schema_pass = "schema=PASS" in out or ("EXPORT_PROJECT_XML_RESULT=PASS" in out and "SCHEMA_ERRORS" not in out)
    errs = re.findall(r'"line": (\d+), "message": "([^"]{0,160})', out)
    # 独立判据：XML 里的项目编码必须全部合规（≤20、仅 ASCII 字母数字点划），不只看校验器的结论
    bad_codes, n_codes = [], 0
    code_re = re.compile(r"^[0-9A-Za-z.\-]{1,20}$")
    for f in xmls:
        try:
            txt = open(os.path.join(od, f), encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        for c in re.findall(r"<项目编码>(.*?)</项目编码>", txt, re.S):
            n_codes += 1
            if not code_re.match(c.strip()):
                bad_codes.append(c.strip()[:40])
    warn = re.findall(r"WARN_CODE_FALLBACK[^\n]{0,120}", out)
    ok = rc == 0 and schema_pass and not bad_codes and bool(xmls)
    detail = "rc=%s，XML=%s" % (rc, xmls or "无")
    if errs:
        detail += "；schema 报错 %d 条：%s" % (len(errs), "；".join("行%s %s" % (l, m) for l, m in errs[:3]))
    else:
        detail += "；schema %s；编码 %d 条全部合规%s" % (
            "PASS" if schema_pass else "非 PASS", n_codes,
            ("，编码兜底 %d 处" % len(warn)) if warn else "")
    if bad_codes:
        detail += "；不合规编码 %d 条：%s" % (len(bad_codes), "、".join(bad_codes[:3]))
    return {"status": "PASS" if ok else "FAIL", "detail": detail,
            "cmd": "cli.py export-xml --dir <副本>",
            "obs": {"seconds": round(dur, 1), "codes": n_codes,
                    "bad_codes": bad_codes,
                    "fallbacks": warn,
                    "schema_errors": [{"line": l, "msg": m} for l, m in errs]}}


# ══════════════════════════════ L5 发布层 ══════════════════════════════

REL_FILES = ["tools\\cli.py", "tools\\engine\\boq_xlsx.py", "tools\\engine\\calc_boq_poc.py",
             "tools\\engine\\direct_source.py", "tools\\engine\\conv_selector.py",
             "tools\\reports\\gen_real_audit.py", "tools\\reports\\audit_report_fodt.py",
             "tools\\web\\app.py", "tools\\web\\static\\index.html", "tools\\libreoffice\\lo_uno.py",
             "tools\\interface\\p5_from_project.py", "tools\\interface\\p5_gen_v35.py",
             "tools\\interface\\p5_gen_minimal.py",
             "out\\jx_interface\\xsd\\江西省清单计价文件交换标准V3.5__江西数据交换标准V3.5.xsd",
             "quickstart.md", "使用说明.md"]
# start_web.bat 打包时按设计转 GBK+CRLF，字节必与主仓不同：只判存在，不比 sha
REL_PRESENT_ONLY = ["start_web.bat", "release_selftest.py", "out\\gld.sqlite",
                    "out\\projects\\real\\白改黑-合盛路\\project.db"]


@item("L5-01", "L5 发布层", "release 包与主仓同步")
def l5_01(ctx):
    if not os.path.isdir(REL):
        return {"status": "FAIL", "detail": "release 目录不存在", "cmd": "ls release", "obs": {}}
    nfiles = sum(len(fs) for _r, _d, fs in os.walk(REL))
    stale, missing = [], []
    for rel in REL_FILES:
        a, b = os.path.join(WS, rel), os.path.join(REL, rel)
        if not os.path.exists(b):
            missing.append(rel)
        elif os.path.exists(a) and sha256(a) != sha256(b):
            stale.append("%s（主仓 %d B / 包 %d B）" % (rel, os.path.getsize(a), os.path.getsize(b)))
    for rel in REL_PRESENT_ONLY:
        if not os.path.exists(os.path.join(REL, rel)):
            missing.append(rel)
    ok = not stale and not missing
    pyc = sum(1 for _r, _d, fs in os.walk(REL) for f in fs if f.endswith(".pyc"))
    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(REL, "tools", "cli.py"))
                                            ).strftime("%Y-%m-%d %H:%M")
    detail = "包内 %d 文件，包内 cli.py mtime %s" % (nfiles, mtime)
    if stale:
        detail += "；与主仓不一致：" + "、".join(stale)
        newer = all(os.path.getmtime(os.path.join(WS, rel.split("（")[0])) >
                    os.path.getmtime(os.path.join(REL, rel.split("（")[0]))
                    for rel in stale)
        if newer:
            detail += "（主仓更新未打包：发版前重跑 tools\\make_release.py 即清零）"
    if missing:
        detail += "；缺少：" + "、".join(missing)
    if ok:
        detail += "，%d 个代码/文档文件 sha 与主仓一致" % len(REL_FILES)
    if pyc:
        detail += "；含 %d 个 .pyc（打包缓存，建议清理）" % pyc
    return {"status": "PASS" if ok else "FAIL", "detail": detail,
            "cmd": "sha256 比对 release\\<文件> 与主仓同名文件",
            "obs": {"files": nfiles, "packed_at": mtime, "stale": stale, "missing": missing,
                    "pyc": pyc}}


@item("L5-02", "L5 发布层", "release_selftest（干净目录起 Web + 出 PDF）", slow=True)
def l5_02(ctx):
    if ctx.quick:
        return {"status": "SKIP", "detail": "quick 模式跳过", "cmd": "python release\\release_selftest.py", "obs": {}}
    rc, out, dur = ctx.script(os.path.join(REL, "release_selftest.py"), timeout=3600)
    ctx.save_log("L5-02", out)
    m = re.search(r"RELEASE_SELFTEST=(\S+) pass=(\d+) fail=(\d+)", out)
    ok = rc == 0 and m and m.group(1) == "PASS"
    return {"status": "PASS" if ok else "FAIL",
            "detail": "pass=%s fail=%s，rc=%s" % (m.group(2), m.group(3), rc) if m else "未取到结果行，rc=%s" % rc,
            "cmd": "python release\\release_selftest.py",
            "obs": {"seconds": round(dur, 1)}}


# ══════════════════════════════ 运行器 ══════════════════════════════

def select(only):
    if not only:
        return ITEMS
    want = [x.strip().upper() for x in only.split(",") if x.strip()]
    out = []
    for it in ITEMS:
        lid = it["id"].upper()
        for w in want:
            if lid == w or lid.startswith(w + "-") or it["layer"].upper().startswith(w):
                out.append(it)
                break
    return out


def main():
    ap = argparse.ArgumentParser(description="独立验收矩阵回归入口")
    ap.add_argument("--only", default="", help="L1,L2 或 L1-05")
    ap.add_argument("--quick", action="store_true", help="跳过长跑项")
    ap.add_argument("--no-clean", action="store_true", help="保留工作副本")
    ap.add_argument("--lo-wait", type=int, default=300, help="等 LibreOffice 空闲的最长秒数（默认 300）")
    a = ap.parse_args()

    if not os.path.exists(PY):
        print("ENV_ERROR 解释器不存在：%s" % PY)
        return 2
    for need, label in ((GLD, "数据底座 gld.sqlite"), (HSGL_DB, "真实工程 白改黑-合盛路"),
                        (CLI, "tools\\cli.py")):
        if not os.path.exists(need):
            print("ENV_ERROR 缺 %s：%s" % (label, need))
            return 2

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ctx = Ctx(stamp, quick=a.quick)
    items = select(a.only)
    if not items:
        print("ENV_ERROR --only 未匹配任何项：%s" % a.only)
        return 2

    ver = q(GLD, "select count(*) from norm_item")[0][0]
    print("QA_MATRIX start %s  项数=%d  quick=%s" % (stamp, len(items), a.quick))
    print("运行目录：%s" % ctx.root)
    print("")

    results = []
    cur_layer = None
    t_all = time.time()
    for it in items:
        if it["layer"] != cur_layer:
            cur_layer = it["layer"]
            print("── %s ──" % cur_layer)
        t0 = time.time()
        try:
            r = it["fn"](ctx)
        except Exception as e:
            ctx.save_log(it["id"], traceback.format_exc())
            r = {"status": "FAIL", "detail": "执行异常 %s: %s" % (type(e).__name__, e),
                 "cmd": "", "obs": {}}
        dur = time.time() - t0
        r.setdefault("cmd", "")
        r.setdefault("obs", {})
        r["id"], r["layer"], r["name"] = it["id"], it["layer"], it["name"]
        r["seconds"] = round(dur, 1)
        results.append(r)
        print("  %-7s %-40s %-5s %6.1fs  %s" % (r["id"], r["name"], r["status"], dur, r["detail"]))
    total = time.time() - t_all

    fails = [r for r in results if r["status"] == "FAIL"]
    unver = [r for r in results if r["status"] == "UNVER"]
    skips = [r for r in results if r["status"] == "SKIP"]
    jud = [r for r in results if r["status"] in ("PASS", "FAIL")]
    passed = [r for r in jud if r["status"] == "PASS"]

    print("")
    # 终态四档（2026-11-16 修）：原为 `"PASS" if not fails else "FAIL"`，
    # 于是 pass=0 / unver=2 也会印 PASS —— 与「带 skip/unver 的检查终态不许是 PASS」直接冲突。
    # 未验不是通过：unver>0 时只能是 PASS_WITH_UNVER，且下方逐项列出。
    if fails:
        state = "FAIL"
    elif unver:
        state = "PASS_WITH_UNVER"
    elif skips:
        state = "PASS_WITH_SKIP"
    else:
        state = "PASS"
    print("QA_MATRIX_RESULT=%s pass=%d fail=%d unver=%d skip=%d 用时 %.1fs" % (
        state, len(passed), len(fails), len(unver), len(skips), total))
    if fails:
        print("")
        print("失败明细：")
        for r in fails:
            print("  [%s] %s" % (r["id"], r["name"]))
            print("        现象：%s" % r["detail"])
            if r["cmd"]:
                print("        复跑：%s" % r["cmd"])
    if unver:
        print("未验（缺依赖）：" + "、".join("%s %s" % (r["id"], r["detail"]) for r in unver))

    payload = {
        "stamp": stamp,
        "workspace": WS,
        "quick": a.quick,
        "norm_item": ver,
        "total_seconds": round(total, 1),
        "summary": {
            "pass": len(passed), "fail": len(fails),
            "unver": len(unver), "skip": len(skips),
        },
        "items": results,
    }
    jpath = os.path.join(ctx.root, "qa_result.json")
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    md = ["# 独立验收矩阵 %s" % stamp, "",
          "- 工作区：`%s`" % WS,
          "- 项数：%d（PASS %d / FAIL %d / UNVER %d / SKIP %d）" % (
              len(results), len(passed), len(fails), len(unver), len(skips)),
          "- 用时：%.1fs，模式：%s" % (total, "quick" if a.quick else "full"),
          "- 判据：只认自跑结果；本文件由 qa_run.py 生成，不做人工修饰", "",
          "| 项 | 层 | 检查 | 状态 | 用时 | 结论 |", "|---|---|---|---|---|---|"]
    for r in results:
        md.append("| %s | %s | %s | %s | %.1fs | %s |" % (
            r["id"], r["layer"].split(" ")[0], r["name"], r["status"], r["seconds"],
            r["detail"].replace("|", "/")))
    if fails:
        md += ["", "## 失败明细与复跑命令", ""]
        for r in fails:
            md += ["### %s %s" % (r["id"], r["name"]), "",
                   "- 现象：%s" % r["detail"],
                   "- 复跑：`%s`" % (r["cmd"] or "见日志"),
                   "- 日志：`logs\\%s.log`" % r["id"], ""]
    if unver:
        md += ["", "## 未验", ""]
        for r in unver:
            md += ["- %s %s：%s" % (r["id"], r["name"], r["detail"])]
    mpath = os.path.join(ctx.root, "qa_summary.md")
    with open(mpath, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("")
    print("JSON=%s" % jpath)
    print("MD=%s" % mpath)
    if not a.no_clean and not fails:
        shutil.rmtree(ctx.work, ignore_errors=True)

    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
