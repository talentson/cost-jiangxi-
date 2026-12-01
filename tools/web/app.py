# -*- coding: utf-8 -*-
"""P6.2 Web 最小界面（只读 + 点选）· FastAPI 后端

只读口径：
  - `out\\gld.sqlite` 一律 `mode=ro` 打开（数据侧独占写）；
  - `project.db` 只读打开（mode=ro），界面不做任何写入；「加换算」只做**预览**，不落库；
  - 2024 口径一律带 `status=待核实` 标签，禁止在此生成审定件。

启动：
  $env:PYTHONUTF8='1'; $env:TEMP='D:\\dsh\\计价软件\\_tmp'; $env:TMP=$env:TEMP
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' -m uvicorn app:app --app-dir D:\\dsh\\计价软件\\tools\\web --port 8765
  → http://127.0.0.1:8765/
"""
import importlib.util
import io
import json
import os
import platform
import re
import subprocess
import threading
import time
import traceback
import urllib.parse
import sqlite3
import sys
import zipfile

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

HERE = os.path.dirname(os.path.abspath(__file__))
# 可移植：默认取 app.py 上两级（release 根 / 工作区根），可用 JXJIA_WS 覆盖
WS = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE))
GLD = os.path.join(WS, "out", "gld.sqlite")
# 信息价库（只读展示用）：库 + 逐期可靠性 CSV + 2021-06 定稿块 JSON
INFO_DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
INFO_CSV = os.path.join(WS, "out", "信息价", "_gate", "逐期隔离与推断.csv")
INFO_FIXED = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
INFO_CITY_JSON = os.path.join(WS, "out", "信息价", "_gate", "城市列位校验.json")
INFO_FIXED_STRICT = os.path.join(WS, "out", "信息价", "_gate",
                                      "表05_归属修正待批.json")
INFO_FIVE_TIER = os.path.join(WS, "out", "信息价", "_gate",
                                    "表05_合盛路_未覆盖五档.json")
INFO_CALIBER = "不可用行按无价处理，不参与价差与 A10；usable=1 才进池"
INFO_BUDGET_MS = 3000
# 示例工程优先：真实合盛路 → 演示工程
_cands = [os.path.join(WS, "out", "demo_project"),
          os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")]
DEFAULT_PROJECT = next((c for c in _cands if os.path.exists(os.path.join(c, "project.db"))),
                       _cands[-1])
CALIBER = {"2013": "可用", "2024": "待核实"}

app = FastAPI(title="江西计价引擎 · 最小界面", version="0.2")

# ---------------- 可读错误信封（不把 Python 栈吐到页面） ----------------
LOG_DIR = os.path.join(WS, "out", "web_log")
DIAG_DIR = os.path.join(WS, "out", "diagnostics")
AUDIT_LOG = os.path.join(WS, "out", "web_edit_audit.log")

HINTS = {
    400: "检查输入项的格式；界面只做候选展示，不做猜测补全。",
    403: "该路径/类型不在允许范围（只允许 workspace\\out 下的 pdf/ods/odt/xlsx/png）。",
    404: "目标不存在：确认工程目录里是否有 project.db，或先跑一次 selftest 生成样例。",
    422: "参数没通过校验：看一眼提示里的字段名，通常是空值或类型不对。",
    500: "把诊断编号复制到反馈里，或点右上「诊断包」导出后发给维护者。",
}
_STACK_PAT = re.compile(r"(Traceback \(most recent call last\)|File \"[^\"]+\", line \d+|\n\s+at .*\(.*:\d+:\d+\)|sqlite3\.\w+Error|pydantic[\.\w]*Error)")

# 参数校验报错本地化（pydantic 英文消息不直接丢给用户）
_MSG_CN = {
    "String should have at least 1 character": "不能为空",
    "Field required": "缺少必填参数",
    "Input should be a valid integer": "应为整数",
    "Input should be a valid number": "应为数字",
    "Input should be a valid string": "应为字符串",
    "Input should be greater than or equal to 0": "不能小于 0",
}


def _rid():
    return time.strftime("%Y%m%d-%H%M%S-") + ("%06d" % (int(time.time() * 1000) % 1000000))


def _clean(msg, limit=300):
    """去掉栈痕迹与超长内容，只留人能读的一句。"""
    s = str(msg or "").replace("\n", " ").strip()
    if _STACK_PAT.search(s):
        cut = s.split("Traceback")[0].strip()
        s = (cut or "内部错误（详情见诊断包）")
    return s[:limit]


def _err_body(code, message, hint="", diag_id=""):
    body = {"ok": False, "error": {"code": code, "message": _clean(message),
                                   "hint": hint or HINTS.get(500, "")}}
    if diag_id:
        body["error"]["diag_id"] = diag_id
    return body


@app.exception_handler(HTTPException)
async def _on_http_error(request: Request, exc: HTTPException):
    detail = exc.detail
    code = "E_HTTP_%s" % exc.status_code
    return JSONResponse(status_code=exc.status_code,
                        content=_err_body(code, detail, HINTS.get(exc.status_code, "")))


@app.exception_handler(RequestValidationError)
async def _on_validation_error(request: Request, exc: RequestValidationError):
    parts = []
    for e in (exc.errors() or [])[:4]:
        loc = ".".join(str(x) for x in (e.get("loc") or []) if x != "body")
        msg = _MSG_CN.get(e.get("msg") or "", e.get("msg") or "")
        parts.append("%s %s" % (loc or "参数", msg))
    return JSONResponse(status_code=422,
                        content=_err_body("E_PARAM", "；".join(parts) or "参数校验失败",
                                          HINTS[422]))


@app.exception_handler(Exception)
async def _on_any_error(request: Request, exc: Exception):
    rid = _rid()
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with io.open(os.path.join(LOG_DIR, "err_%s.log" % rid), "w", encoding="utf-8") as f:
            f.write("diag_id=%s\ntime=%s\nmethod=%s\nurl=%s\n\n" % (
                rid, time.strftime("%Y-%m-%d %H:%M:%S"),
                getattr(request, "method", ""), getattr(request, "url", "")))
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except Exception:
        pass
    return JSONResponse(status_code=500,
                        content=_err_body("E_INTERNAL", "界面内部错误，已记录（%s）" % rid,
                                          HINTS[500], rid))


def _audit(action, target, result="OK", note=""):
    """界面侧动作留痕（append-only，不写工程库）。"""
    try:
        os.makedirs(os.path.dirname(AUDIT_LOG), exist_ok=True)
        with io.open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write("%s\t%s\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                             action, target, result, note))
    except Exception:
        pass



# ---------------- 载入引擎/CLI/换算选择器 ----------------
def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sys.path.insert(0, os.path.join(WS, "tools", "engine"))
CLI = _load_module("jxjia_cli", os.path.join(WS, "tools", "cli.py"))
CS = _load_module("conv_selector", os.path.join(WS, "tools", "engine", "conv_selector.py"))
SEL = CS.ConvSelector()


def _ro_uri(path):
    """只读 URI：路径要整体 quote（目录名含 # ? % 时不会被 URI 截断）。"""
    return "file:" + urllib.parse.quote(os.path.abspath(path).replace("\\", "/")) + "?mode=ro"


def _ro(path):
    con = sqlite3.connect(_ro_uri(path), uri=True)
    con.row_factory = sqlite3.Row
    return con


def _project_dir(d):
    d = d or DEFAULT_PROJECT
    d = os.path.abspath(d)
    if not os.path.isdir(d) or not os.path.exists(os.path.join(d, "project.db")):
        raise HTTPException(404, "项目不存在：%s" % d)
    return d


def _project_info(d):
    con = _ro(os.path.join(d, "project.db"))
    p = con.execute("select * from project limit 1").fetchone()
    info = dict(p) if p else {"name": "(未命名)", "boq_standard": "2013", "tax_method": "一般"}
    keys = p.keys() if p else []
    info["kind"] = (info.get("project_kind") or "demo") if "project_kind" in keys else "demo"
    info["road"] = info.get("road") if "road" in keys else ""
    info["price_grade"] = info.get("price_grade") if "price_grade" in keys else ""
    info["items"] = con.execute("select count(*) from boq_item").fetchone()[0]
    info["subitems"] = con.execute("select count(*) from boq_subitem").fetchone()[0]
    info["conversions"] = con.execute(
        "select count(*) from conversion_instance where status='active'").fetchone()[0]
    con.close()
    return info


def _material_stats():
    con = _ro(GLD)
    total, nonnull, usable = con.execute(
        "select count(*),"
        " sum(case when price is not null then 1 else 0 end),"
        " sum(case when price>0 then 1 else 0 end) from material_swap_pool").fetchone()
    fams = con.execute("select count(distinct family) from material_swap_pool").fetchone()[0]
    fam_all_nonnull = con.execute(
        "select count(*) from (select family from material_swap_pool group by family"
        " having sum(case when price is null then 1 else 0 end)=0)").fetchone()[0]
    fam_all_pos = con.execute(
        "select count(*) from (select family from material_swap_pool group by family"
        " having sum(case when price is null or price<=0 then 1 else 0 end)=0)").fetchone()[0]
    jx17 = con.execute(
        "select count(*), sum(case when price is not null then 1 else 0 end),"
        " sum(case when price>0 then 1 else 0 end) from material_swap_pool"
        " where series like '江西2017%'").fetchone()
    zero_labeled = con.execute(
        "select count(*) from material_swap_pool where price=0 and price_status like '有价%'"
    ).fetchone()[0]
    zero_source = con.execute(
        "select count(*) from material_swap_pool where price_status like '%零价源%'"
    ).fetchone()[0]
    status_counts = {r[0]: r[1] for r in con.execute(
        "select price_status, count(*) from material_swap_pool group by 1")}
    con.close()
    return {"rows": total,
            "nonnull": nonnull or 0, "nonnull_pct": round(100.0 * (nonnull or 0) / max(1, total), 1),
            "usable": usable or 0, "usable_pct": round(100.0 * (usable or 0) / max(1, total), 1),
            "zero_labeled": zero_labeled,
            "zero_source": zero_source,
            "status_priced": sum(v for k, v in status_counts.items() if k.startswith("有价")),
            "status_ask": sum(v for k, v in status_counts.items() if k.startswith("待询价")),
            "families": fams, "families_all_nonnull": fam_all_nonnull,
            "families_all_usable": fam_all_pos,
            "series2017_rows": jx17[0], "series2017_nonnull_pct": round(100.0 * (jx17[1] or 0) / max(1, jx17[0]), 1),
            "series2017_usable_pct": round(100.0 * (jx17[2] or 0) / max(1, jx17[0]), 1),
            "note": "引擎口径：price>0 才算有价（=数据侧「有价-*」）；重导前 price=0 的行已由数据侧改标"
                    "「待询价(零价源)」，与引擎口径一致。2017 序列有价率低且属跨版本参考价，不得进审定。"}


# ---------------- API ----------------
def _count_reports():
    n = 0
    for sub in ("", "settle"):
        d = os.path.join(WS, "out", "reports", sub) if sub else os.path.join(WS, "out", "reports")
        if os.path.isdir(d):
            n += len([f for f in os.listdir(d) if f.lower().endswith((".ods", ".pdf", ".odt"))])
    return n


@app.get("/api/health")
def health():
    soffice = r"C:\Program Files\LibreOffice\program\soffice.exe"
    c = SEL.stats()
    return {
        "ok": True,
        "gld_readonly": True,
        "gld_exists": os.path.exists(GLD),
        "rules_source": "conv_norm_link_v2",
        "conv": {"linked": c["rules_linked"], "total": c["rules_total"],
                 "unlinked": c["rules_unlinked"], "rate_pct": c["rate_pct"]},
        "materials": {k: _material_stats()[k] for k in
                      ("rows", "nonnull", "usable", "usable_pct", "zero_labeled")},
        "soffice": {"path": soffice, "exists": os.path.exists(soffice)},
        "reports": _count_reports(),
        "unit2024": {"csv": UNIT_CSV, "exists": os.path.exists(UNIT_CSV)},
        "coverage2004": os.path.exists(COV2004),
        "registry": os.path.exists(REGISTRY),
        "projects": len(_list_projects()),
        "caliber": CALIBER,
        "web_version": app.version,
    }


SKIP_DIRS = {"_tmp", "_bak", "_lo_batch", "_lo_profile", "_lo_profile_conv",
             "_lo_profile_engine", "_lo_profile_report", "__pycache__", "samples",
             "standards", "tools", "out"}


def _walk_projects(base, depth=3):
    """递归找 project.db（深度 ≤3），跳过临时/配置目录与「_」开头的自测副本。"""
    found = []
    base = os.path.abspath(base)
    for root, dirs, files in os.walk(base):
        rel = os.path.relpath(root, base)
        level = 0 if rel == "." else rel.count(os.sep) + 1
        if level > depth:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith("_")]
        if "project.db" in files:
            found.append(root)
            dirs[:] = []
    return found


NOISE_PREFIXES = ("demo_run_", "_gatetest", "_matrix_", "_taxgate", "_bak")


def _classify_kind(d, kind):
    """工程分类：real=真实源表工程 / local=界面新建 / test=自测残留 / demo=演示工程。

    test 只是「默认不在下拉里露脸」，目录与数据一律保留，勾选「测试残留」即可看到。
    """
    if kind == "real":
        return "real"
    d = os.path.abspath(d)
    if d.startswith(os.path.abspath(LOCAL_ROOT) + os.sep):
        return "local"
    if os.path.basename(d).startswith(NOISE_PREFIXES):
        return "test"
    if kind in ("local", "test"):
        return kind
    return "demo"


def _list_projects():
    """扫 workspace 下带 project.db 的目录（递归 ≤3 层，跳过临时目录）。"""
    out = []
    cands = []
    cands += _walk_projects(os.path.join(WS, "out"), 3)
    for name in sorted(os.listdir(WS)):
        d = os.path.join(WS, name)
        if os.path.isdir(d) and os.path.exists(os.path.join(d, "project.db")):
            cands.append(d)
    seen = set()
    cands = [c for c in cands if not (c in seen or seen.add(c))]
    for d in cands:
        try:
            info = _project_info(d)
        except Exception:
            continue
        out.append({"dir": d, "name": info.get("name"), "boq": info.get("boq_standard"),
                    "tax": info.get("tax_method"), "items": info["items"],
                    "subitems": info["subitems"], "conversions": info["conversions"],
                    "kind": _classify_kind(d, info.get("kind", "demo")),
                    "road": info.get("road") or "",
                    "price_grade": info.get("price_grade") or "",
                    "mtime": int(os.path.getmtime(os.path.join(d, "project.db")))})
    out.sort(key=lambda x: -x["mtime"])
    return out


@app.get("/api/projects")
def projects():
    rows = _list_projects()
    return {"count": len(rows), "rows": rows, "default": DEFAULT_PROJECT}


ALLOWED_PREVIEW = (".pdf", ".ods", ".odt", ".fodt", ".xlsx", ".png")


@app.get("/api/file")
def file_preview(path: str):
    """报表预览：只允许 workspace\\out 下的白名单扩展名，inline 返回。"""
    real = os.path.abspath(path)
    root = os.path.abspath(os.path.join(WS, "out"))
    if not real.startswith(root + os.sep):
        raise HTTPException(403, "只允许 out 目录下的文件")
    if not os.path.isfile(real):
        raise HTTPException(404, "文件不存在")
    if os.path.splitext(real)[1].lower() not in ALLOWED_PREVIEW:
        raise HTTPException(403, "不支持预览的类型：%s" % os.path.splitext(real)[1])
    media = {".pdf": "application/pdf", ".ods": "application/vnd.oasis.opendocument.spreadsheet",
             ".odt": "application/vnd.oasis.opendocument.text",
             ".fodt": "application/vnd.oasis.opendocument.text",
             ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
             ".png": "image/png"}[os.path.splitext(real)[1].lower()]
    return FileResponse(real, media_type=media)


# ---------------- 信息价库状态（只读展示，2026-11-12） ----------------
# 逐期事实源：out\信息价\_gate\逐期隔离与推断.csv。
# 列名会随产出方演进（11-12 撤过 unit_wrong/seq_shift/city_unknown，又恢复了 unit_missing 等），
# 所以这里「按表头 + 别名」读：有任何别名就给数，全没有给 None，页面显示「—」，绝不按老列名猜。
# 分项：CSV 有列就直接求和（实测 硬错误+五列 = unusable，53/53 成立）；
# 万一哪轮被撤列，才回落到口径事实表 §2.2 的常量兜底，并标注来源。
INFO_BREAKDOWN = [
    ("硬错误（H1/H2/H3）", 5240, "hard_error_rows"),
    ("单位缺失 UNIT_MISSING", 1713, "unit_missing_rows"),
    ("单位错写 UNIT_WRONG", 319, "unit_wrong_rows"),
    ("序号连带 SEQ_SHIFT", 346, "seq_shift_rows"),
    ("城市未知 CITY_UNKNOWN", 3291, "city_unknown_rows"),
    ("无因排除", 0, "no_reason_rows"),
    # 2026-11-14 补齐：CSV 由 18 列扩到 20 列时新增两列（生成脚本头部写明恒等式 9 项），
    # 界面此前只算 6 项，导致 5 期"不闭合"其实是项集少算，不是数据错。
    ("价格解析错 PRICE_PARSE_ERR", 0, "price_parse_err_rows"),
    ("源表印错 SOURCE_PRINT_ERR", 0, "source_print_err_rows"),
]
# 分项键的唯一事实源：断言、恒等式与页面都读这里，谁也不许自己数项
INFO_IDENTITY_KEYS = tuple(k for _n, _f, k in INFO_BREAKDOWN)
INFO_BREAKDOWN_SRC = "00-协作协议与口径事实表.md §2.2（仅在 CSV 缺列时兜底）"
# 准入三档（事实表 §2.3）：分母用 hard_pct_ex_note（不含 H5 注记误取伪行）
INFO_LINE = 0.5          # 准入线
INFO_LIMITED_MAX = 1.0   # 0.5%–1.0% = LIMITED；>1.0% 或 CSV 标 PENDING = PENDING
TIER_OK = "VERIFIED_WITH_QUARANTINE"
TIER_LIM = "VERIFIED_WITH_QUARANTINE_LIMITED"
TIER_PEND = "PENDING"

_INFO_FLOAT = ("unusable_pct", "hard_pct", "hard_pct_ex_note", "pool_pct")
_INFO_ALIAS = {
    "rows": ("rows",),
    "unusable": ("unusable",),
    "unusable_pct": ("unusable_pct",),
    "hard_error_rows": ("hard_error_rows", "hard_error", "hard_rows"),
    "hard_pct": ("hard_pct",),
    "hard_pct_ex_note": ("hard_pct_ex_note", "hard_pct_exh5", "hard_pct_ex"),
    "note_misread_rows": ("note_misread_rows", "note_misread", "note_rows"),
    # 2026-11-14 ③：互斥口径的注记列（H5 且不含其他硬错误标记）
    "note_misread_excl_rows": ("note_misread_excl_rows", "note_excl", "note_misread_exclusive"),
    # 2026-11-14：非材料（price_scope=NON_MATERIAL）单列披露；与注记一样不计入 8 项互斥
    "non_material_rows": ("non_material_rows", "nonmat", "non_material"),
    "inferred_unit_rows": ("inferred_unit_rows", "inferred_rows", "inferred_unit", "inferred"),
    "pool_rows": ("pool_rows", "pool"),
    "pool_unusable": ("pool_unusable", "pool_unusable_rows"),
    "pool_pct": ("pool_pct",),
    "unit_missing_rows": ("unit_missing_rows", "unit_missing"),
    "unit_wrong_rows": ("unit_wrong_rows", "unit_wrong"),
    "seq_shift_rows": ("seq_shift_rows", "seq_shift"),
    "city_unknown_rows": ("city_unknown_rows", "city_unknown"),
    "no_reason_rows": ("no_reason_rows", "no_reason"),
    # 2026-11-14：CSV 20 列新增两列，恒等式 9 项口径要用
    "price_parse_err_rows": ("price_parse_err_rows", "price_parse_err", "pp_err"),
    "source_print_err_rows": ("source_print_err_rows", "source_print_err", "sp_err"),
}
_INFO_OUT = ("period", "rows", "unusable", "unusable_pct", "hard_error_rows", "hard_pct",
             "hard_pct_ex_note", "unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
             "city_unknown_rows", "inferred_unit_rows", "note_misread_rows", "pool_rows",
             "pool_unusable", "pool_pct", "status", "status_raw", "tier", "tier_note",
             "over_line", "price_parse_err_rows", "source_print_err_rows",
             "note_misread_excl_rows", "non_material_rows")


def _info_tier(status_raw, ex_note):
    """三档判定：优先采信 CSV 的 status（数据侧已写三档）；认不出时才按阈值反推。"""
    s = (status_raw or "").upper()
    if s in (TIER_OK, TIER_LIM, TIER_PEND):
        return s
    if ex_note is None:
        return s or "UNKNOWN"
    if ex_note > INFO_LIMITED_MAX:
        return TIER_PEND
    if ex_note > INFO_LINE:
        return TIER_LIM
    return TIER_OK


def _info_periods():
    """读逐期 CSV（表头 + 别名驱动，缺列 None）。"""
    import csv as _csv
    rows = []
    with io.open(INFO_CSV, encoding="utf-8-sig", newline="") as f:
        reader = _csv.DictReader(f)
        head = [h.strip() for h in (reader.fieldnames or [])]
        pick = {}
        for canon, names in _INFO_ALIAS.items():
            for n in names:
                if n in head:
                    pick[canon] = n
                    break
        for r in reader:
            p = (r.get("period") or "").strip()
            if not p:
                continue
            d = {c: None for c in _INFO_OUT}
            d["period"] = p
            for canon, col in pick.items():
                v = (r.get(col) or "").strip()
                if v == "":
                    continue
                try:
                    d[canon] = float(v) if canon in _INFO_FLOAT else int(float(v))
                    if canon in _INFO_FLOAT:
                        d[canon] = round(d[canon], 3)
                except ValueError:
                    continue
            d["rows"] = d["rows"] or 0
            d["unusable"] = d["unusable"] or 0
            if d["unusable_pct"] is None and d["rows"]:
                d["unusable_pct"] = round(d["unusable"] * 100.0 / d["rows"], 3)
            raw = (r.get("status") or "").strip()
            d["status_raw"] = raw
            d["tier"] = _info_tier(raw, d.get("hard_pct_ex_note"))
            if d["tier"] == TIER_LIM:
                d["tier_note"] = ("本期硬错误率 %.3f%% 超 0.5%% 线，产物仅作参考"
                                  % (d.get("hard_pct_ex_note") or 0))
                d["over_line"] = True
            elif d["tier"] == TIER_PEND:
                d["tier_note"] = "准入未过（PENDING），不出数" if not d.get("hard_pct_ex_note") else \
                    ("本期硬错误率 %.3f%% 超 1.0%%，准入未过（PENDING）" % d["hard_pct_ex_note"])
                d["over_line"] = True
            else:
                d["tier_note"] = ""
                d["over_line"] = False
            d["status"] = d["tier"]
            rows.append(d)
    # 逐期里的池级同款处理：CSV 那组是 11-12 字面量，展示值一律改成库复算，原值留档并列。
    for d in rows:
        if d.get("period") != "2021-06":
            continue
        _pd = _pool_from_db("2021-06")
        if _pd.get("available"):
            d["pool_csv_stale"] = {"rows": d.get("pool_rows"),
                                   "unusable": d.get("pool_unusable"),
                                   "pct": d.get("pool_pct")}
            d["pool_rows"] = _pd["rows"]
            d["pool_usable"] = _pd["usable"]
            d["pool_unusable"] = _pd["unusable"]
            d["pool_pct"] = _pd["pct"]
            d["pool_source"] = _pd.get("source")
    rows.sort(key=lambda x: x["period"])
    return rows


def _identity_note(overlap, note_rows=0, base_sum=None, unusable=None, n_items=6,
                   extra_rows=0, extra_label=""):
    """分项 ＋ 注记 − 重叠 ＝ 不可用：项数由 INFO_IDENTITY_KEYS 传，按数据现算，不写死。"""
    if base_sum is None or unusable is None:
        return ""
    _mid = ("%s %s ＋ " % (extra_label, extra_rows)) if extra_label else ""
    if note_rows == 0:
        return "%d 项 %s ＋ %s＝ 不可用 %s 行" % (n_items, base_sum, _mid, unusable)
    if overlap == 0:
        return "%d 项 %s ＋ %s注记 %s ＝ 不可用 %s" % (n_items, base_sum, _mid, note_rows, unusable)
    if overlap > 0:
        return ("%d 项 %s ＋ 注记 %s − 重叠 %d ＝ 不可用 %s"
                "（重叠＝同时含 H3 与 H5 的行，按 §2.3 只计一次）"
                % (n_items, base_sum, note_rows, overlap, unusable))
    return ("%d 项 %s ＋ 注记 %s − 重叠 %d ＝ 不可用 %s；重叠为负，即分项＋注记比不可用"
            "少 %d 行：口径未闭合，按数据实况披露，待数据侧确认"
            % (n_items, base_sum, note_rows, overlap, unusable, -overlap))


def _info_breakdown(periods):
    """分项：CSV 有该列就按逐期求和（src=csv），否则回落事实表常量（src=fact）。"""
    items = []
    for name, fact_val, key in INFO_BREAKDOWN:
        have = any(p.get(key) is not None for p in periods)
        items.append({"name": name, "key": key,
                      "rows": sum((p.get(key) or 0) for p in periods) if have else fact_val,
                      "in_csv": have, "src": "csv" if have else "fact"})
    return items


def _info_by_year(periods):
    out = {}
    for p in periods:
        y = p["period"][:4]
        a = out.setdefault(y, {"year": y, "periods": 0, "rows": 0, "unusable": 0,
                               "pct_min": None, "pct_max": None})
        a["periods"] += 1
        a["rows"] += p["rows"]
        a["unusable"] += p["unusable"]
        v = p["unusable_pct"]
        if v is not None:
            a["pct_min"] = v if a["pct_min"] is None else min(a["pct_min"], v)
            a["pct_max"] = v if a["pct_max"] is None else max(a["pct_max"], v)
    rows = []
    for y in sorted(out):
        a = out[y]
        a["pct"] = round(a["unusable"] * 100.0 / a["rows"], 3) if a["rows"] else 0.0
        rows.append(a)
    return rows


_DB_CHECK_CACHE = {"ts": 0.0, "value": None, "running": False}
_DB_CHECK_TTL = 60.0


def _db_check_worker(periods, rows, unusable):
    """后台线程：全表 count 与 CSV 合计比对，算完写缓存（冷缓存首次约 12 s，只跑一次）。"""
    try:
        con = sqlite3.connect(_ro_uri(INFO_DB), uri=True)
        try:
            p, n, u = con.execute(
                "select count(distinct period), count(*),"
                " sum(case when usable=0 then 1 else 0 end) from info_price").fetchone()
        finally:
            con.close()
        _DB_CHECK_CACHE["value"] = {"ok": True, "periods": p, "rows": n, "unusable": u,
                                   "match": (p == periods and n == rows and u == unusable)}
        _DB_CHECK_CACHE["ts"] = time.time()
    except Exception as e:
        # 失败 = 未完成，绝不返回 match=True/False（false 会被读成「不一致」，true 更糟＝假绿灯）
        _DB_CHECK_CACHE["value"] = {"ok": False, "match": None, "failed": True,
                                    "error": "库内复核未完成：后台复核失败（%s）" % e}
        _DB_CHECK_CACHE["ts"] = time.time()
    finally:
        _DB_CHECK_CACHE["running"] = False


def _run_db_check(periods, rows, unusable):
    """线程兜底：复核函数自己抛异常时也要落成「未完成」并复位 running（否则会卡在 pending 假象）。"""
    try:
        _db_check_worker(periods, rows, unusable)
    except Exception as e:
        _DB_CHECK_CACHE["value"] = {"ok": False, "match": None, "failed": True,
                                    "error": "库内复核未完成：后台复核异常（%s）" % e}
        _DB_CHECK_CACHE["ts"] = time.time()
    finally:
        _DB_CHECK_CACHE["running"] = False


def _info_db_check(periods, rows, unusable):
    """库里复核（mode=ro）：请求不等全表扫描。

    - 缓存新鲜（60 s 内）→ 直接用；
    - 缓存过期/没有 → 起一个后台刷新线程，本次先用旧值（标注 stale）或返回 pending；
    - 冷缓存首次全表 count 实测约 12 s，因此绝不阻塞接口（预算 3 s）。
    """
    if not os.path.exists(INFO_DB):
        return {"ok": False, "error": "缺 out\\信息价\\info_price.sqlite", "match": False,
                "cached": False}
    now = time.time()
    cached = _DB_CHECK_CACHE["value"]
    fresh = cached and (now - _DB_CHECK_CACHE["ts"] < _DB_CHECK_TTL)
    if fresh:
        v = dict(cached)
        v["cached"] = True
        return v
    if not _DB_CHECK_CACHE["running"]:
        _DB_CHECK_CACHE["running"] = True
        threading.Thread(target=_run_db_check, args=(periods, rows, unusable),
                         daemon=True).start()
    if cached:
        v = dict(cached)
        v["cached"] = True
        v["stale"] = True
        return v
    return {"ok": False, "match": None, "cached": False, "pending": True,
            "error": "库内复核未完成：后台刷新中（首次全表扫描约 12 s），稍后刷新即出结果"}


_CITY_ALIAS = {
    "rows": ("rows", "period_rows", "total_rows", "物理行数", "行数"),
    "hard_error_rows": ("hard_error_rows", "hard_error", "hard_rows", "硬错误行", "硬错误"),
    "hard_pct": ("hard_pct", "hard_error_pct", "hard_rate", "硬错误率", "硬错误率%"),
    "unusable": ("unusable", "unusable_rows", "隔离行", "不可用"),
    "unusable_pct": ("unusable_pct", "隔离率", "隔离率%", "不可用率"),
    "pool_rows": ("pool_rows", "pool", "池行数", "池"),
    "pool_unusable": ("pool_unusable", "池内不可用", "池不可用"),
    "pool_pct": ("pool_pct", "池隔离率", "池隔离率%"),
    "status": ("status", "准入", "状态", "期级准入"),
    "note": ("note", "说明"),
}


def _flatten_scalars(d, out=None, depth=0):
    """把嵌套 dict 的标量拍平（浅层优先，深度 ≤3 防环）。"""
    out = {} if out is None else out
    if depth > 3 or not isinstance(d, dict):
        return out
    for k, v in d.items():
        if isinstance(v, dict):
            _flatten_scalars(v, out, depth + 1)
        elif isinstance(v, (int, float, str)) and not isinstance(v, bool):
            out.setdefault(str(k), v)
    return out


def _city_json_202106():
    """读 `城市列位校验.json`（存在时覆盖期级/池级）；没有或认不出就返回 (None, 说明)。"""
    if not os.path.exists(INFO_CITY_JSON):
        return None, ""
    try:
        with io.open(INFO_CITY_JSON, encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        return None, "城市列位校验.json 解析失败：%s" % e
    node = None
    if isinstance(d, dict):
        for k in ("2021-06", "2021_06", "202106"):
            if isinstance(d.get(k), dict):
                node = d[k]
                break
        if node is None:
            for key in ("periods", "issues", "期次", "逐期"):
                v = d.get(key)
                if isinstance(v, dict):
                    for k in ("2021-06", "2021_06"):
                        if isinstance(v.get(k), dict):
                            node = v[k]
                            break
                if node is not None:
                    break
        if node is None and str(d.get("period") or d.get("期间") or "").replace("_", "-") == "2021-06":
            node = d
        if node is None and any(any(a in d for a in al) for al in _CITY_ALIAS.values()):
            node = d
    if not isinstance(node, dict):
        return None, "城市列位校验.json 里没找到 2021-06 段"
    flat = _flatten_scalars(node)
    got = {}
    for canon, names in _CITY_ALIAS.items():
        for n in names:
            if n in flat and flat[n] not in ("", None):
                v = flat[n]
                if canon.endswith("_pct"):
                    try:
                        v = round(float(str(v).rstrip("%")), 3)
                    except ValueError:
                        continue
                elif canon in ("rows", "hard_error_rows", "unusable", "pool_rows", "pool_unusable"):
                    try:
                        v = int(float(str(v)))
                    except ValueError:
                        continue
                got[canon] = v
                break
    return (got or None), ""


NON_BUCKET_KEYS = ("合计", "可算", "未覆盖五档版本", "依据产物", "状态词分布")
# v2 件（数据侧 2026-11-14 出件，带版本/依据/显式合计）优先；_gate 旧件兜底
INFO_FIVE_TIER_V2 = os.path.join(WS, "out", "信息价", "_变体", "五档v2",
                                 "表05_合盛路_未覆盖五档_v2.json")


def _five_tier():
    """读未覆盖五档落地件：v2（嵌套「状态词分布」+ 显式合计）优先，_gate 旧件（扁平同名键）兜底。

    合计取值顺序：① 件的显式 "合计"（v2）；② 各档相加，并把「按名字含合计跳过」的启发式
    记进 warnings。旧件没有合计行→跳过为空；将来若有人新增带「合计」的桶名，日志里留痕，
    不会像以前那样静默少算。
    """
    for path in (INFO_FIVE_TIER_V2, INFO_FIVE_TIER):
        if not os.path.exists(path):
            continue
        try:
            with io.open(path, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        dist = d.get("状态词分布") if isinstance(d.get("状态词分布"), dict) else d
        buckets, skipped = [], []
        for name, v in dist.items():
            if str(name) in NON_BUCKET_KEYS:
                continue
            n = v.get("条数") if isinstance(v, dict) else v
            nxt = (v.get("下一步动作") or "") if isinstance(v, dict) else ""
            try:
                n = int(float(n))
            except (TypeError, ValueError):
                continue
            buckets.append({"name": str(name), "rows": n, "next": nxt})
        if not buckets:
            continue
        warnings = []
        total_sum = sum(b["rows"] for b in buckets)
        try:
            explicit = int(float(d.get("合计")))
        except (TypeError, ValueError):
            explicit = None
        if explicit is None:
            for name in d:
                if str(name) not in NON_BUCKET_KEYS and "合计" in str(name):
                    skipped.append(str(name))
            total = total_sum
            if skipped:
                warnings.append("合计行按名字启发式跳过 %d 个：%s"
                                % (len(skipped), "、".join(skipped)))
        else:
            total = explicit
            if explicit != total_sum:
                warnings.append("显式合计 %d ≠ 各档相加 %d（差 %d），按显式合计"
                                % (explicit, total_sum, explicit - total_sum))
        buckets.sort(key=lambda x: -x["rows"])
        basis = d.get("依据产物") if isinstance(d.get("依据产物"), dict) else {}
        return {"total": total, "buckets": buckets,
                "sum": total_sum, "explicit_total": explicit,
                "version": str(d.get("未覆盖五档版本") or ""),
                "calc": d.get("可算"), "basis": basis, "warnings": warnings,
                "source": os.path.relpath(path, WS)}
    return None


def _strict_202106():
    """读本批锚件 `表05_合盛路_五个数.json`（与五档件同一 run_id，带 依据产物）。

    旧件 `表05_归属修正待批.json` 自带 superseded 标记（authoritative=False /
    SUPERSEDED_BY_STRICT），**不再作为数据源**——它给的 893,181.55 / 未覆盖 61 / PROVINCE 0
    是本批之前的数，与五档件的 63 / PROVINCE 125,747.05 并列会造出"同一页两个批次"。
    锚件读不到时返回 incomplete（页面显式说"未完成"），不退回旧件。
    """
    if not os.path.exists(INFO_FIXED):
        return {"incomplete": True,
                "note": "缺 out\\信息价\\_gate\\表05_合盛路_五个数.json —— 价差/可算/未匹配判不了，"
                        "不退回旧件（旧件已 superseded）",
                "source": os.path.relpath(INFO_FIXED, WS)}
    try:
        with io.open(INFO_FIXED, encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        return {"incomplete": True, "note": "锚件读不了：%s" % e,
                "source": os.path.relpath(INFO_FIXED, WS)}
    match = d.get("匹配统计") or {}
    gap = d.get("分口径价差合计") or {}
    calc = d.get("分口径可算行") or {}
    basis = d.get("依据产物") or {}
    city_hit = calc.get("CITY_市本级")
    prov_hit = calc.get("PROVINCE_全省")
    matched = match.get("已匹配行")
    if matched is None and city_hit is not None:
        matched = (city_hit or 0) + (prov_hit or 0)
    return {"hit": matched, "city_hit": city_hit, "province_hit": prov_hit,
            "rate": match.get("本表匹配率"), "need": match.get("需计价行"),
            "city_gap": gap.get("CITY_市本级"), "province_gap": gap.get("PROVINCE_全省"),
            "unmatched": match.get("未匹配行"), "basis": basis,
            "source": os.path.relpath(INFO_FIXED, WS), "effective": True,
            "incomplete": False}


def _pool_from_db(period):
    """池级自己算：与数据侧 gen_period_csv_20col.py 第 79-81 行完全同一条 SQL。

    为什么不读 CSV 的 pool_*：那组是 2026-11-12 的定稿字面量（176/10/5.682），数据侧脚本里
    明明算出了库值却又用字面量盖掉（"不在本脚本重算"），现库实测 216/194/22 = 10.185%。
    这正是"抄写而非引用"的复发：权威值一变，副本就成了假值。
    算不出来返回 available=False，页面标 INCOMPLETE，不退回旧件。
    """
    if not os.path.exists(INFO_DB):
        return {"available": False, "note": "缺 out\\信息价\\info_price.sqlite"}
    sql = ("select count(*),"
           " sum(case when usable=1 then 1 else 0 end),"
           " sum(case when usable=0 then 1 else 0 end)"
           " from info_price where period=? and city='景德镇' and price_scope like 'CITY%'")
    try:
        con = sqlite3.connect(_ro_uri(INFO_DB), uri=True)
        try:
            row = con.execute(sql, (period,)).fetchone()
        finally:
            con.close()
    except Exception as e:
        return {"available": False, "note": "池级查询失败：%s" % e}
    n = int(row[0] or 0)
    if not n:
        return {"available": False,
                "note": "库里 %s 期没有 city='景德镇' 且 price_scope like 'CITY%%' 的行" % period}
    usable = int(row[1] or 0)
    unusable = int(row[2] or 0)
    return {"available": True, "rows": n, "usable": usable, "unusable": unusable,
            "pct": round(unusable * 100.0 / n, 3),
            "predicate": "city='景德镇' and price_scope like 'CITY%'",
            "source": "库复算（info_price.sqlite 只读，与数据侧同一条 SQL）"}


def _info_fixed_202106(periods):
    """2021-06 定稿块：期级取 CSV 该行；池级按库复算；命中/价差取 表-05 五个数 JSON（现行 11/74 = 14.9%）。"""
    row = next((p for p in periods if p["period"] == "2021-06"), None)
    base = {"period": "2021-06", "city": "景德镇", "available": bool(row), "sources": [],
            "a10": "—", "a10_detail": "", "city_hit": None, "province_hit": None,
            "total_rows": None, "match_rate": None, "strict": False,
            "five_tier_total": None, "strict_note": ""}
    if not row:
        base["note"] = "逐期 CSV 里没有 2021-06 行"
        return base
    # 池级：不读 CSV 自报值（2026-11-12 定稿字面量 176/10/5.682 已被库推翻），按同一条 SQL 从库复算。
    pool_db = _pool_from_db("2021-06")
    # CSV 原值：逐期行已被库复算覆盖，原值留在 pool_csv_stale 里（覆盖前的那一份）
    _stale = row.get("pool_csv_stale") or {}
    csv_pool = {"rows": _stale.get("rows", row.get("pool_rows")),
                "unusable": _stale.get("unusable", row.get("pool_unusable")),
                "pct": _stale.get("pct", row.get("pool_pct"))}
    pool = pool_db.get("rows") if pool_db.get("available") else None
    pool_una = pool_db.get("unusable") if pool_db.get("available") else None
    pool_pct = pool_db.get("pct") if pool_db.get("available") else None
    pool_warn = ""
    pool_incomplete = not pool_db.get("available")
    if pool_incomplete:
        if os.path.exists(os.path.join(WS, "tools", "info_price")):
            _fix_hint = "先跑数据侧 gen_period_csv_20col.py 或核对 info_price.sqlite"
        else:
            # 发布包不带信息价库：说清是"这个包没有"，不是"数算错了"
            _fix_hint = "发布包不含 out\\信息价\\info_price.sqlite，池级只在源机展示"
        pool_warn = ("池级未完成：%s；页面不展示 176/166/10 这组旧值，%s。"
                     % (pool_db.get("note"), _fix_hint))
    elif csv_pool["rows"] and str(csv_pool["rows"]) != str(pool):
        pool_warn = ("逐期 CSV 自报池级 %s/不可用 %s/%s%% 已废（CSV 里是 2026-11-12 定稿字面量，"
                     "数据侧算完库值又用字面量盖掉了）；页面按库复算展示 %s 行 / 可用 %s / 不可用 %s = %s%%。"
                     % (csv_pool["rows"], csv_pool["unusable"], csv_pool["pct"],
                        pool, pool - pool_una, pool_una, pool_pct))
    base.update({
        "period_rows": row["rows"],
        "period_unusable": row["unusable"],
        "period_unusable_pct": row["unusable_pct"],
        "hard_error_rows": row.get("hard_error_rows"),
        "hard_pct": row.get("hard_pct"),
        "status": row.get("tier") or row.get("status"),
        "pool": pool,
        "pool_unusable": pool_una,
        "in_pool": (pool - pool_una) if (pool is not None and pool_una is not None) else None,
        "pool_pct": pool_pct,
        "pool_warn": pool_warn,
        "pool_incomplete": pool_incomplete,
        "pool_source": pool_db.get("source") if pool_db.get("available") else "",
        "pool_predicate": pool_db.get("predicate") if pool_db.get("available") else "",
        "pool_csv_stale": csv_pool,     # CSV 自报值：只并列披露，不参与展示
        "sources": ["csv(期级)", "info_price.sqlite(池级复算)"],
    })
    city, city_err = _city_json_202106()
    if city:
        # 池级只认库复算：城市列位校验.json 里若带池级字段，忽略并写明——第二处副本必然过期，
        # 11-16 那次 176 就是这么被"合法文件"重新带回来的。
        _pool_keys = ("pool_rows", "pool_unusable", "pool_pct", "pool")
        _dropped = sorted(k for k in city if k in _pool_keys)
        for k, v in city.items():
            if k in _pool_keys:
                continue
            if k in ("status",):
                base["status"] = v
            else:
                base[k] = v
        base["sources"].append(os.path.relpath(INFO_CITY_JSON, WS))
        base["city_json_note"] = ("期级字段取自 城市列位校验.json（终值）：%s"
                                  % "、".join(sorted(k for k in city if k not in _pool_keys)))
        if _dropped:
            base["city_json_pool_ignored"] = _dropped
            base["city_json_note"] += "；池级字段 %s 已忽略（池级只认库复算）" % "、".join(_dropped)
    elif city_err:
        base["city_json_note"] = city_err
    strict = _strict_202106()
    if strict and strict.get("incomplete"):
        # 锚件缺失/读不了：明说"未完成"，不退回已 superseded 的旧件
        base.update({"strict": False, "incomplete": True, "note": strict.get("note") or "",
                     "strict_source": strict.get("source") or ""})
        return base
    ft = _five_tier() if strict else None
    if strict:
        ft_total = (ft or {}).get("total")
        base.update({
            "strict": True,
            "city_hit": strict["city_hit"],
            "province_hit": strict["province_hit"],
            "total_rows": strict["hit"],
            "match_rate": strict["rate"],
            "unmatched_rows": strict["unmatched"],
            "strict_basis": strict.get("basis") or {},
            "five_tier_total": ft_total,
            "five_tier_buckets": (ft or {}).get("buckets", []),
            "five_tier_source": (ft or {}).get("source", ""),
            "five_tier_version": (ft or {}).get("version", ""),
            "five_tier_calc": (ft or {}).get("calc"),
            "five_tier_basis": (ft or {}).get("basis", {}),
            "five_tier_warnings": (ft or {}).get("warnings", []),
            # 两件不同批时如实并列，别让人以为是同一套数
            "five_tier_vs_unmatched": {
                "unmatched_rows": strict["unmatched"],
                "five_tier_total": ft_total,
                "calc": (ft or {}).get("calc"),
                "consistent": ft_total == strict["unmatched"],
                "note": "未覆盖取严格档件、五档取落地件；两者不同批时不可互算，已在页面并列标注",
            },
            "need_rows": strict["need"],
            "price_gap": {"CITY_市本级": strict["city_gap"],
                          "PROVINCE_全省": strict["province_gap"]},
            # 同批校验：本页所有数必须能追溯到同一个 run_id；两个批次并列比一个错数更危险
            "batch_consistency": {
                "run_ids": {
                    "价差/可算（锚件 五个数.json）": (strict.get("basis") or {}).get("run_id"),
                    "五档（未覆盖五档_v2.json）": ((ft or {}).get("basis") or {}).get("run_id"),
                },
                "sha8": {
                    "锚件": (strict.get("basis") or {}).get("sha8"),
                    "五档": ((ft or {}).get("basis") or {}).get("sha8"),
                },
                # 池级没有 run_id，它来自库而不是某一批产物；单独列出自证式：
                # 页面显示值必须等于库复算值，且不得等于 CSV 那组已废字面量。
                "pool": {
                    "shown": pool, "shown_unusable": pool_una, "shown_pct": pool_pct,
                    "db_recomputed": ("%s 行 / 可用 %s / 不可用 %s = %s%%"
                                      % (pool, pool - pool_una, pool_una, pool_pct))
                                     if not pool_incomplete else None,
                    "csv_stale": csv_pool,
                    "predicate": pool_db.get("predicate") if pool_db.get("available") else "",
                    "source": pool_db.get("source") if pool_db.get("available") else "",
                },
            },
        })
        _rids = {k: v for k, v in base["batch_consistency"]["run_ids"].items()}
        _distinct = sorted({v for v in _rids.values() if v})
        _sha = {str(v).lower() for v in base["batch_consistency"]["sha8"].values() if v}  # 大小写归一：BEDD4251 == bedd4251
        # 池级：显示值必须就是库复算值（不能是 CSV 字面量）；算不出即不一致（宁可红）
        _pc = base["batch_consistency"]["pool"]
        _pool_ok = (not pool_incomplete) and _pc["shown"] is not None \
            and str(_pc["shown"]) == str(pool_db.get("rows")) \
            and str(_pc["shown_unusable"]) == str(pool_db.get("unusable"))
        _pc.update({
            "consistent": _pool_ok,
            "presented": "库复算" if _pool_ok else ("INCOMPLETE" if pool_incomplete else "与库不一致"),
        })
        base["batch_consistency"].update({
            "distinct_run_ids": _distinct,
            "distinct_sha8": sorted(_sha),
            "consistent": (len(_distinct) <= 1 and len(_sha) <= 1
                           and all(_rids.values()) and bool(_sha) and _pool_ok),
            "note": "页面所有数必须同 run_id/sha8，池级必须等于库复算值；不一致说明某处还在读旧件",
        })
        base["sources"].append(strict["source"])
        base["strict_note"] = ("表-05 严格档已生效（用户拍板）：全省参考 4 条经溯源为南昌 2、九江 1、萍乡 1，"
                              "全部撤出；现行命中 %s/%s（市本级 %s + 全省 %s，匹配率 %s%%）。"
                              % (strict["hit"], strict["need"], strict["city_hit"],
                                 strict["province_hit"], strict["rate"]))
        base["a10"] = "市本级价覆盖不足（n=%s<30），不出数（exit 2）" % strict["city_hit"]
        base["a10_detail"] = ("A10 只认市本级价且要求 n≥30：本期市本级可算 %s 行（%s%%）、"
                              "全省补 %s 行（%s%%），合计 %s 行（%s%%）。"
                              % (strict["city_hit"],
                                 round((strict["city_hit"] or 0) * 100.0 / (strict["need"] or 1), 1),
                                 strict["province_hit"],
                                 round((strict["province_hit"] or 0) * 100.0 / (strict["need"] or 1), 1),
                                 strict["hit"], strict["rate"]))
        base["note"] = ""
    if os.path.exists(INFO_FIXED) and not strict:
        try:
            with io.open(INFO_FIXED, encoding="utf-8") as f:
                d = json.load(f)
            split = d.get("分口径可算行") or {}
            stat = d.get("匹配统计") or {}
            city = int(split.get("CITY_市本级") or 0)
            prov = int(split.get("PROVINCE_全省") or 0)
            need = stat.get("需计价行") or 1
            base.update({
                "city_hit": city,
                "province_hit": prov,
                "total_rows": city + prov,
                "match_rate": stat.get("本表匹配率"),
                "need_rows": stat.get("需计价行"),
                "matched_rows": stat.get("已匹配行"),
                "unmatched_rows": stat.get("未匹配行"),
                "price_gap": d.get("分口径价差合计") or {},
            })
            base["sources"].append(os.path.relpath(INFO_FIXED, WS))
            base["a10"] = "市本级价覆盖不足（n=%d<30），不出数（exit 2）" % city
            base["a10_detail"] = ("A10 只认市本级价且要求 n≥30：本期市本级可算 %d 行（%s%%）、"
                                  "全省补 %d 行（%s%%），合计 %d 行（%s%%）。"
                                  % (city, round(city * 100.0 / need, 1),
                                     prov, round(prov * 100.0 / need, 1),
                                     city + prov, stat.get("本表匹配率")))
        except Exception as e:
            base["note"] = "表05 五个数 JSON 解析失败：%s" % e
    elif not strict:
        base["note"] = "缺 表05_合盛路_五个数.json，命中数与匹配率未展示"
    return base


@app.get("/api/info_price/status")
def info_price_status():
    """信息价库状态（只读）：总览 / 逐期 / 超线期次 / 2021-06 定稿块 / 口径提示。3 秒内返回。"""
    t0 = time.time()
    if not os.path.exists(INFO_CSV):
        raise HTTPException(404, "缺逐期隔离与推断.csv（out\\信息价\\_gate），先跑信息价闸门脚本")
    periods = _info_periods()
    total_rows = sum(p["rows"] for p in periods)
    total_unusable = sum(p["unusable"] for p in periods)
    breakdown = _info_breakdown(periods)
    note_indep = sum((p.get("note_misread_rows") or 0) for p in periods)   # 独立统计（历史口径）
    # 2026-11-14 ③：CSV 新增互斥列 note_misread_excl_rows（H5 且不含其他硬错误）。
    # 闭合式 Σ8 项 + note_excl = 不可用，公式里没有「重叠」这一项；列缺席时回退独立统计并标明。
    _excl_vals = [p.get("note_misread_excl_rows") for p in periods]
    _has_excl = any(v is not None for v in _excl_vals)
    note_misread = sum((v or 0) for v in _excl_vals) if _has_excl else note_indep
    non_material = sum((p.get("non_material_rows") or 0) for p in periods)
    by_year = _info_by_year(periods)
    dbc = _info_db_check(len(periods), total_rows, total_unusable)
    fixed = _info_fixed_202106(periods)
    tier_count = {}
    for p in periods:
        tier_count[p["tier"]] = tier_count.get(p["tier"], 0) + 1
    over = [{"period": p["period"], "tier": p["tier"],
             "hard_pct_tight": p.get("hard_pct"),
             "hard_pct_ex_note": p.get("hard_pct_ex_note"),
             "hard_pct": p.get("hard_pct"),
             "hard_error_rows": p.get("hard_error_rows"),
             "rows": p["rows"], "unusable": p["unusable"],
             "unusable_pct": p["unusable_pct"],
             "note_misread_rows": p.get("note_misread_rows")}
            for p in periods if p["tier"] == TIER_LIM]
    elapsed = int((time.time() - t0) * 1000)
    return {
        "ok": True,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "overview": {
            "periods": len(periods),
            "rows": total_rows,
            "unusable": total_unusable,
            "usable": total_rows - total_unusable,
            # 与事实表 §2.1 对齐：三位小数用截断（10,903/271,505=4.0158% → 4.015），精确值另给
            "unusable_pct": (int(total_unusable * 100000.0 / total_rows) / 1000.0)
                            if total_rows else 0.0,
            "unusable_pct_exact": round(total_unusable * 100.0 / total_rows, 4) if total_rows else 0.0,
            "breakdown": breakdown,
            "breakdown_src": "逐期 CSV 直接求和（硬错误 + 五类 = 不可用）"
                             if all(x["src"] == "csv" for x in breakdown) else INFO_BREAKDOWN_SRC,
            "breakdown_sum": sum(x["rows"] for x in breakdown),
            "note_misread_rows": note_indep,
            "note_misread_excl_rows": note_misread if _has_excl else None,
            "non_material_rows": non_material,
            "identity_note_field": "note_misread_excl_rows" if _has_excl else "note_misread_rows",
            # 三段结构（Chief 2026-11-14）：Σ8互斥 + 非材料 + 注记(互斥) = 不可用。
            # 公式里没有「重叠」这个变量——不是它恒为 0。
            "identity_parts": {"exclusive8": sum(x["rows"] for x in breakdown),
                               "non_material": non_material,
                               "note_exclusive": note_misread,
                               "sum": sum(x["rows"] for x in breakdown) + non_material + note_misread,
                               "unusable": total_unusable},
            "breakdown_extra": [
                {"name": "非材料（施工机械台班租赁）", "rows": non_material},
                {"name": "注记误取（互斥：H5 且不并存）", "rows": note_misread},
            ],
            "breakdown_plus_note": sum(x["rows"] for x in breakdown) + non_material + note_misread,
            "overlap": sum(x["rows"] for x in breakdown) + non_material + note_misread - total_unusable,
            "breakdown_diff": sum(x["rows"] for x in breakdown) + non_material + note_misread - total_unusable,
            "identity_note": _identity_note(
                sum(x["rows"] for x in breakdown) + non_material + note_misread - total_unusable,
                note_rows=note_misread,
                base_sum=sum(x["rows"] for x in breakdown),
                unusable=total_unusable,
                n_items=len(INFO_IDENTITY_KEYS),
                extra_rows=non_material, extra_label="非材料"),
            "inferred_rows": sum((p.get("inferred_unit_rows") or 0) for p in periods),
            "tier_count": tier_count,
            "by_year": by_year,
        },
        "tiers": {"line_pct": INFO_LINE, "limited_max_pct": INFO_LIMITED_MAX,
                  "order": [TIER_OK, TIER_LIM, TIER_PEND],
                  "note": "准入＝期级硬错误率（不含 H5 注记误取）≤0.5%；0.5–1.0% 为 LIMITED（可用但产物仅作参考）；CSV 标 PENDING 的仍为 PENDING"},
        "over_line": over,
        "periods": periods,
        "fixed_2021_06": fixed,
        "caliber_note": INFO_CALIBER,
        "db_check": dbc,
        "sources": {"csv": os.path.relpath(INFO_CSV, WS),
                    "db": os.path.relpath(INFO_DB, WS),
                    "breakdown": INFO_BREAKDOWN_SRC},
        "elapsed_ms": elapsed,
        "budget_ms": INFO_BUDGET_MS,
    }


@app.get("/api/real_defects")
def real_defects():
    """13 本审核书 v3 总造价登记（下浮后金额；下浮依据待核实），供界面统一挂标记。"""
    path = os.path.join(WS, "out", "real", "v3_total_registry.json")
    if not os.path.exists(path):
        raise HTTPException(404, "缺 v3_total_registry.json；先跑 python tools\\real\\detect_mixed_caliber.py")
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    d["note"] = ("2026-11-10 更正：表-04 总造价/税基=1.03005 = 1.09（税金）×0.945（下浮 5.5%），"
                 "**不是混口径/计算错误**；6,607,803.49 是下浮额。13 本 v3 总造价为下浮后金额，"
                 "下浮系数合同/招标依据未取得 → 依据待核实，界面不作合法/不当认定。")
    d["corrected"] = "2026-11-10 撤销「模板混口径/少计」定性，改为下浮系数 0.945"
    return d


@app.get("/api/meta")
def meta(dir: str = Query(None)):
    d = _project_dir(dir)
    return {
        "workspace": WS,
        "project_dir": d,
        "project": _project_info(d),
        "caliber": CALIBER,
        "conv": SEL.stats(),
        "conv_note": "语义抽验 20 对通过、17 条未关联（比例须连此句引用）",
        "materials": _material_stats(),
        "unlinked_count": len(SEL.unlinked),
    }


@app.get("/api/project")
def project(regime: str = Query("2013"), dir: str = Query(None)):
    d = _project_dir(dir)
    if regime.startswith("2024"):
        regime = "2024j" if regime == "2024s" else "2024"
    con = sqlite3.connect(_ro_uri(os.path.join(d, "project.db")), uri=True)
    con.row_factory = sqlite3.Row
    info0 = _project_info(d)
    try:
        if info0.get("kind") == "real":
            # 真实项目：清单价来自源表（入口 B），组价结构只作草稿展示、不参与计算
            keys = None
            items = []
            for row in con.execute("select * from boq_item order by id"):
                keys = row.keys()
                items.append({
                    "code": row["code"], "name": row["name"], "unit": row["unit"],
                    "qty": str(row["qty"]) if row["qty"] is not None else "0",
                    "subs": [],
                    "feature": row["feature"] if "feature" in keys else "",
                    "ref_price": str(row["ref_price"]) if "ref_price" in keys and row["ref_price"] is not None else None,
                    "ref_amount": str(row["ref_amount"]) if "ref_amount" in keys and row["ref_amount"] is not None else None,
                    "import_status": row["import_status"] if "import_status" in keys else None,
                })
            r = {"items": items, "missing": [], "has_priced": False,
                 "A": "0", "A1": "0", "A1_adj": "0", "A2": "0",
                 "rows": [], "total": None, "status": "未组价"}
        else:
            r = CLI.compute_fee(con, regime)
    finally:
        con.close()
    r["regime"] = regime
    r["project"] = _project_info(d)
    r["caliber_status"] = "待核实" if regime.startswith("2024") else "可用"
    if r["project"].get("kind") == "real":
        con2 = sqlite3.connect(_ro_uri(os.path.join(d, "project.db")), uri=True)
        con2.row_factory = sqlite3.Row
        try:
            r["direct"] = CLI.compute_direct(con2)
            r["total_status"] = r["direct"].get("总造价状态")
        except (SystemExit, Exception) as e:
            r["direct"] = {"error": str(e)}
        finally:
            con2.close()
    # 费用行不得用 0.00 冒充「算出来是 0」（Chief 2026-11-18，与 CLI 表-04「缺源·不出数」同一口径）：
    #   ① 全部清单未组价 → 每一行都是「没算」；
    #   ② 行名命中「缺源」（工程库无对应 project_summary 汇总行，按契约记 0 但不出总造价）→ 该行金额无源。
    # 两种都发 None：前端已有统一规则（None → 「缺源」），不新增第二套写法。
    # 反面：**算出来的 0 照旧发 0.00**（示例工程 B/C/E/J 有源那几行），不许把这些也抹成缺源。
    _miss_names = [str(x) for x in (r.get("缺源") or [])]

    def _uncomputed(name) -> bool:
        if not r.get("has_priced"):
            return True
        n = str(name)
        return any((m in n or n in m) for m in _miss_names)

    if r.get("rows"):
        r["rows"] = [[row[0], row[1], (None if _uncomputed(row[1]) else row[2])]
                     for row in r["rows"]]
    if not r.get("has_priced"):
        r["total"] = None
        r["caliber_status"] = "未组价"
        r["warning"] = "全部清单未组价：不可取费（措施/其他不代填，不猜）"
    elif regime.startswith("2024"):
        r["warning"] = "2024 口径待核实：仅候选，不得出审定件（清单项目单位/规则不得用于计算）"
    return r


@app.get("/api/quota/search")
def quota_search(q: str = Query("", min_length=1), limit: int = 30):
    like = "%" + q + "%"
    con = _ro(GLD)
    rows = con.execute(
        "select series,book,code,name,chapter_hex from norm_item"
        " where code like ? or name like ? order by series,book,code limit ?",
        (like, like, limit)).fetchall()
    con.close()
    return {"q": q, "count": len(rows), "rows": [dict(r) for r in rows]}


@app.get("/api/quota")
def quota(code: str, series: str = "江西2017序列定额", book: str = ""):
    res = SEL.list_available(series, book, code)
    con = _ro(GLD)
    extra = con.execute(
        "select series,book,code,name,chapter_hex from norm_item where code=? limit 5",
        (code,)).fetchall()
    con.close()
    res["norm_items"] = [dict(r) for r in extra]
    # 换算能不能真正改变单价，取决于两件事同时成立：
    #   ① 该定额有标准换算规则（rules 非空）② sjms_quota 里能取到它的费用项拆分（尤其人工）
    # 2026-11-16 实测：抽样 3,000 个可换算编号里只有 721 个（24%）满足②——
    # 让用户点完才知道「不适用」是体验缺陷，所以在这里先算好，页面在列表上直接标出来。
    _split = None
    try:
        _ql = _toolmod("quota_lib")
        _hit = _ql.lookup(code) or {}
        _split = {k: _hit.get(k) for k in ("base", "labor", "material", "machine")} or None
    except Exception:
        _split = None
    _rules = res.get("rules") or []
    def _effect(target):
        if not _rules:
            return "no_rule"
        if not _split or not _split.get("base"):
            return "no_base"
        t = str(target or "")
        if "人工" in t and not _split.get("labor"):
            return "no_target_item"
        if "材料" in t and not _split.get("material"):
            return "no_target_item"
        if "机械" in t and not _split.get("machine"):
            return "no_target_item"
        return "ok"
    res["price_split"] = _split
    res["conv_effect"] = _effect(_rules[0].get("target") if _rules else None)
    for _r in _rules:
        _r["effect"] = _effect(_r.get("target"))
    return res


@app.get("/api/conv_preview")
def conv_preview(base: float = 100.0, coef: float = 1.0, target: str = "人工"):
    """换算预览（不落库）：目标对象金额 = 基数 × 系数。"""
    return {"target": target, "base": base, "coef": coef,
            "result": round(base * coef, 2),
            "formula": "%s费 = %.2f × %.4g = %.2f" % (target, base, coef, base * coef),
            "note": "预览不落库；正式换算须生成 conversion_instance 并留 basis_file"}


@app.get("/api/versions")
def versions(dir: str = Query(None)):
    """真实项目：版本 v1/v2/v3 + 审减汇总 + 原因分布 + 校验结果。"""
    d = _project_dir(dir)
    con = _ro(os.path.join(d, "project.db"))
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    out = {"dir": d, "versions": [], "audit": None, "checks": []}
    if "version_info" in tabs:
        out["versions"] = [dict(r) for r in con.execute(
            "select ver,label,total,a,m,gf,tax,note from version_info order by ver")]
    if "audit_diff" in tabs:
        n, s = con.execute("select count(*), sum(diff_amount) from audit_diff").fetchone()
        reasons = [dict(r) for r in con.execute(
            "select reason_code, count(*) n, sum(diff_amount) s from audit_diff"
            " group by reason_code order by abs(sum(diff_amount)) desc")]
        na = con.execute("select count(*) from audit_diff where in_analysis=0").fetchone()[0]
        out["audit"] = {"rows": n, "sum": s, "not_in_analysis": na, "reasons": reasons}
    if "check_result" in tabs:
        out["checks"] = [dict(r) for r in con.execute(
            "select name,expect,actual,diff,verdict from check_result")]
    con.close()
    return out


UNIT_CSV = os.path.join(WS, "out", "std2024", "单位继承_2013.csv")


@app.get("/api/unit2024")
def unit2024(q: str = Query(""), limit: int = 30):
    """2024 计量单位：2013 同码继承 + OCR strict 覆盖 + 待核实（不参与计算）。"""
    if not os.path.exists(UNIT_CSV):
        return {"available": False,
                "note": "单位继承表未交付 → 2024 单位全部「待核实」，规则一律「待核实」"}
    rows, stats = [], {}
    like = q.strip()
    with open(UNIT_CSV, encoding="utf-8-sig") as f:
        for i, line in enumerate(f):
            if i == 0:
                continue
            parts = line.rstrip("\n").split(",")
            if len(parts) < 6:
                continue
            code, name, unit13, unit_ocr, src, status = parts[:6]
            stats[status] = stats.get(status, 0) + 1
            if like and like not in code and like not in name:
                continue
            if len(rows) < limit:
                rows.append({"code": code, "name": name,
                             "unit_2013": unit13, "unit_ocr": unit_ocr,
                             "unit_src": src, "status": status,
                             "display": (unit13 or "—") + "（待核实）"})
    # 数据侧口径：可继承 = 继承待核实 + 一致(继承值=OCR strict) + 冲突(不采用OCR) = 2,866
    inherit = sum(v for k, v in stats.items()
                  if k.startswith("继承") or k.startswith("一致") or k.startswith("冲突"))
    ocr_only = sum(v for k, v in stats.items() if k.startswith("仅OCR"))
    usable = inherit + ocr_only
    return {"available": True, "q": q, "total": 4204, "stats": stats, "rows": rows,
            "summary": {"inherit": inherit, "ocr_only": ocr_only, "usable": usable,
                        "usable_pct": round(usable / 42.04, 1),
                        "pending": sum(v for k, v in stats.items() if k.startswith("待核实")),
                        "status_counts": stats},
            "note": "单位=2013 同码继承或 OCR strict 候选，一律标待核实，不得用于计算；规则不继承、全部待核实"}


REGISTRY = os.path.join(WS, "out", "projects", "real", "_样本导入登记.json")
COV2004 = os.path.join(WS, "out", "2004真单价闭环", "2004覆盖率_五专业.json")


@app.get("/api/registry")
def registry():
    """样本导入登记：可导入 / 待解析（只有 .gcs 无 xls）。"""
    if not os.path.exists(REGISTRY):
        return {"available": False, "note": "样本登记未生成（跑 import_xls_2004.py --scan）"}
    data = json.load(io.open(REGISTRY, encoding="utf-8"))
    data["available"] = True
    return data


@app.get("/api/coverage2004")
def coverage2004():
    if not os.path.exists(COV2004):
        return {"available": False}
    data = json.load(io.open(COV2004, encoding="utf-8"))
    data["available"] = True
    return data


_ALLOWED_EDIT = ("real",)


def _call(argv):
    """以 CLI 同一套逻辑执行编辑（捕获 stdout）。"""
    buf = io.StringIO()
    old_stdout, old_argv = sys.stdout, sys.argv
    sys.stdout, sys.argv = buf, ["jxjia"] + list(argv)
    try:
        rc = CLI.main()
    except SystemExit as e:
        rc = e.code or 0
        if isinstance(rc, str):
            # CLI 用 `raise SystemExit("中文原因")` 报输入错误：e.code 是那句话而不是数字。
            # 统一成 rc=1 并把原因写进 output，否则接口返回的 rc 是个字符串，
            # 页面既判不了“非零”也拿不到原因（实测：组价格式错误全落在这里）。
            buf.write(rc + "\n")
            rc = 1
    finally:
        sys.stdout, sys.argv = old_stdout, old_argv
    return rc, buf.getvalue()


def _op_json(out):
    """从 CLI 输出里取 `OP_JSON=` 单行（引擎 2026-11-16 为界面加的机器可读输出）。

    页面不该解析人读文本：成功与否、before/after 单价、impact 都从这里取。
    取不到就返回 None，页面按「没有结构化结果」处理，不猜。
    """
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("OP_JSON="):
            try:
                return json.loads(line[len("OP_JSON="):])
            except Exception:
                return None
    return None


@app.post("/api/edit/composition")
def edit_composition(body: dict):
    d = _project_dir(body.get("dir"))
    os.environ["JXJIA_OPERATOR"] = body.get("operator") or "web"
    rc, out = _call(["set-composition", "--dir", d, "--code", body["code"],
                     "--comps", body["comps"]])
    return {"rc": rc, "output": out, "op": _op_json(out),
            "operator": body.get("operator") or "web"}


@app.post("/api/edit/conv")
def edit_conv(body: dict):
    d = _project_dir(body.get("dir"))
    os.environ["JXJIA_OPERATOR"] = body.get("operator") or "web"
    argv = ["apply-conv", "--dir", d, "--code", body["code"], "--quota", body["quota"]]
    if body.get("rule_uid"):
        argv += ["--rule-uid", body["rule_uid"]]
    if body.get("basis"):
        argv += ["--basis", body["basis"]]
    if body.get("series"):
        argv += ["--series", body["series"]]
    if body.get("book"):
        argv += ["--book", body["book"]]
    rc, out = _call(argv)
    return {"rc": rc, "output": out, "op": _op_json(out),
            "operator": body.get("operator") or "web"}


@app.post("/api/edit/revoke")
def edit_revoke(body: dict):
    d = _project_dir(body.get("dir"))
    os.environ["JXJIA_OPERATOR"] = body.get("operator") or "web"
    argv = ["revoke-edit", "--dir", d, "--kind", body["kind"]]
    if body.get("id"):
        argv += ["--id", str(int(body["id"]))]
    if body.get("code"):
        argv += ["--code", body["code"]]
    rc, out = _call(argv)
    return {"rc": rc, "output": out, "op": _op_json(out)}


@app.post("/api/edit/replay")
def edit_replay(body: dict):
    d = _project_dir(body.get("dir"))
    os.environ["JXJIA_OPERATOR"] = body.get("operator") or "web"
    rc, out = _call(["replay-edit", "--dir", d, "--id", str(int(body["id"]))])
    return {"rc": rc, "output": out}


def _db_w(dir_):
    """可写连接（仅 P6.3 编辑接口用；页面其余仍只读）。"""
    con = sqlite3.connect(os.path.join(dir_, "project.db"))
    con.row_factory = sqlite3.Row
    return con


def _item_by_code(con, code):
    return con.execute("select id,code from boq_item where code=? or code like ?",
                       (code, (code or "") + "%")).fetchone()


def _cols(con, table):
    return [r[1] for r in con.execute("pragma table_info(%s)" % table)]


def _convs(con, item_id=None, code=None):
    """按库内实有列取换算（旧工程/演示工程没有 rule_uid 等列，缺列补 None 不报错）。"""
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    if "conversion_instance" not in tabs:
        return []
    cc = set(_cols(con, "conversion_instance"))
    ic = set(_cols(con, "boq_item")) if "boq_item" in tabs else set()
    fields = ("id", "item_id", "quota_code", "rule_uid", "rule_desc", "coef", "status",
              "link_source", "created_at")
    sql = "select " + ",".join(
        ("c.%s as %s" % (f, f)) if f in cc else ("NULL as %s" % f) for f in fields)
    sql += (", " + ("i.code as item_code" if "code" in ic else "NULL as item_code"))
    sql += " from conversion_instance c left join boq_item i on i.id=c.item_id where 1=1"
    args = []
    if item_id:
        sql += " and c.item_id=?"
        args.append(item_id)
    elif code:
        sql += " and (i.code=? or i.code like ?)"
        args += [code, code + "%"]
    sql += " order by c.id desc"
    return [dict(r) for r in con.execute(sql, args)]


CMP_FIELDS = ("quota_code", "content", "price_grade", "unit_price", "price_src")


def _comps(con, item_id):
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    if "boq_subitem" not in tabs:
        return []
    have = set(_cols(con, "boq_subitem"))
    want = [f for f in CMP_FIELDS if f in have]
    if not want:
        return []
    rows = []
    for r in con.execute("select %s from boq_subitem where item_id=? order by rowid"
                         % ",".join(want), (item_id,)):
        d = {f: None for f in CMP_FIELDS}
        d.update(dict(r))
        rows.append(d)
    return rows


@app.get("/api/edit/state")
def edit_state(dir: str = Query(None), code: str = Query("")):
    """撤销历史用：指定清单（或全项目）的当前组价与未撤销换算。"""
    d = _project_dir(dir)
    con = _ro(os.path.join(d, "project.db"))
    item = _item_by_code(con, code) if code else None
    item_id = item["id"] if item else None
    out = {"dir": d, "code": code,
           "item": {"id": item_id, "code": item["code"]} if item else None,
           "comps": _comps(con, item_id) if item_id else [],
           "convs": _convs(con, item_id=item_id, code=None if item_id else (code or None))}
    con.close()
    return out


@app.get("/api/edit/history")
def edit_history(dir: str = Query(None), limit: int = 30):
    """重放选择用：可重放的历史动作（set-composition / apply-conv）。"""
    d = _project_dir(dir)
    con = _ro(os.path.join(d, "project.db"))
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    rows = []
    if "operation_log" in tabs:
        rows = [dict(r) for r in con.execute(
            "select id,ts,action,target,payload,result,operator from operation_log"
            " where action in ('set-composition','apply-conv') order by id desc limit ?",
            (limit,))]
        for r in rows:
            try:
                r["payload_obj"] = json.loads(r["payload"] or "{}")
            except Exception:
                r["payload_obj"] = {}
    con.close()
    return {"dir": d, "count": len(rows), "rows": rows}


@app.get("/api/edit/preview")
def edit_preview(dir: str = Query(None), id: int = Query(...)):
    """重放前预览：动作 + 目标当前状态（before）+ 将要写入的状态（after）。"""
    d = _project_dir(dir)
    con = _ro(os.path.join(d, "project.db"))
    r = con.execute("select * from operation_log where id=?", (id,)).fetchone()
    if not r:
        con.close()
        raise HTTPException(404, "操作不存在：#%s" % id)
    rec = dict(r)
    try:
        payload = json.loads(rec.get("payload") or "{}")
    except Exception:
        payload = {}
    item = _item_by_code(con, rec["target"])
    item_id = item["id"] if item else None
    before = {"comps": _comps(con, item_id) if item_id else [],
              "convs": [c for c in _convs(con, item_id=item_id) if c["status"] != "revoked"]}
    after, note = {}, ""
    if rec["action"] == "set-composition":
        comps = payload.get("comps") or []
        after = {"comps": [{"quota_code": q, "content": c} for q, c in comps]}
        note = "将把 %s 的组价改为 %d 条（当前 %d 条）" % (
            rec["target"], len(comps), len(before["comps"]))
    elif rec["action"] == "apply-conv":
        after = {"conv": {"quota_code": payload.get("quota"),
                          "rule_uid": payload.get("rule_uid"),
                          "coef": payload.get("coef"), "target": payload.get("target")}}
        note = "将为 %s 追加换算 %s（系数 %s），当前未撤销换算 %d 条" % (
            rec["target"], payload.get("rule_uid", "")[-40:], payload.get("coef"),
            len(before["convs"]))
    else:
        note = "该动作不支持重放预览"
    con.close()
    return {"id": id, "action": rec["action"], "target": rec["target"],
            "ts": rec["ts"], "operator": rec["operator"], "payload": payload,
            "before": before, "after": after, "note": note,
            "replayable": rec["action"] in ("set-composition", "apply-conv")}


@app.get("/api/editlog")
def editlog(dir: str = Query(None), limit: int = 20):
    d = _project_dir(dir)
    con = _ro(os.path.join(d, "project.db"))
    tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
    rows, total = [], 0
    if "operation_log" in tabs:
        total = con.execute("select count(*) from operation_log").fetchone()[0]
        rows = [dict(r) for r in con.execute(
            "select id,ts,action,target,payload,result,operator from operation_log"
            " order by id desc limit ?", (limit,))]
    con.close()
    return {"dir": d, "count": len(rows), "total": total, "rows": rows}


@app.get("/api/unlinked")
def unlinked():
    return {"count": len(SEL.unlinked), "rows": SEL.unlinked}


@app.get("/api/materials")
def materials(q: str = Query("", min_length=1), limit: int = 50):
    like = "%" + q + "%"
    con = _ro(GLD)
    rows = con.execute(
        "select family,member_code,member_name,grade,spec,series,book,price,price_unit,"
        "price_source,price_status,rank_in_family from material_swap_pool"
        " where member_name like ? or family like ? limit ?", (like, like, limit)).fetchall()
    con.close()
    out = []
    for r in rows:
        d = dict(r)
        d["priced"] = bool(d.get("price") is not None and d.get("price", 0) and d["price"] > 0)
        out.append(d)
    return {"q": q, "count": len(out), "rows": out,
            "stats": _material_stats()}


# ---------------- 页面内出件（后台任务 + 进度 + 产物刷新，2026-11-11） ----------------
REPORT_JOBS = {}
JOB_LOCK = threading.Lock()
JOB_KEEP = 8          # 内存里只留最近 8 个任务
JOB_TIMEOUT = 900     # 单次出件最长 15 分钟（含 LibreOffice 转换）


def _report_cmd(d, kind):
    """真实工程走审核报告（审减对比表 + 报告）；其余走 CLI report（门禁在 CLI 里）。"""
    py = sys.executable
    env_note = ""
    if kind == "audit":
        return [py, os.path.join(WS, "tools", "reports", "gen_real_audit.py"), "--dir", d], env_note
    return [py, os.path.join(WS, "tools", "cli.py"), "report", "--dir", d], env_note


def _report_gate(d, kind):
    """出件前的只读门禁：把 CLI 会拒的情形提前说清楚，避免跑一半再报错。"""
    con = _ro(os.path.join(d, "project.db"))
    try:
        tabs = set(r[0] for r in con.execute("select name from sqlite_master where type='table'"))
        cols = set(r[1] for r in con.execute("pragma table_info(project)"))
        row = con.execute("select * from project limit 1").fetchone()
        info = dict(row) if row else {}
        items = con.execute("select count(*) from boq_item").fetchone()[0] if "boq_item" in tabs else 0
    finally:
        con.close()
    k = _classify_kind(d, info.get("project_kind") or "demo")
    if kind == "audit" and k != "real":
        return {"ok": False, "code": "E_NOT_REAL",
                "message": "「真实工程审核报告」只对真实源表工程出（当前是%s）。" % k,
                "hint": "真实工程在 out\\projects\\real\\ 下；演示/新建工程请用「按口径出件」（CLI report）。"}
    if kind != "audit":
        if items == 0:
            return {"ok": False, "code": "E_NO_ITEMS",
                    "message": "这个工程还没有清单（0 条），report 不会凭空造数。",
                    "hint": "先用 CLI import-csv / import-boq-xlsx 导入清单并组价。"}
        if "tax_confirmed_by" in cols and not info.get("tax_confirmed_by"):
            return {"ok": False, "code": "TAX_UNCONFIRMED",
                    "message": "计税方式未确认（TAX_UNCONFIRMED）：一般计税/简易计税是合同与纳税人属性，文件里推不出来。",
                    "hint": "先确认：jxjia confirm-tax --dir <项目> --tax 一般|简易 --basis \"合同条款\" --by 确认人；"
                            "未确认前不出审定报表（硬门禁）。"}
    return {"ok": True, "kind": k, "items": items}


def _job_public(j, with_cmd=False):
    d = {k: v for k, v in j.items() if k != "cmd"}
    if with_cmd:
        d["cmd"] = j.get("cmd")
    return d


def _collect_artifacts(t0):
    """取 out\\reports 下本次新出/更新的产物（pdf/ods/odt/fodt/xlsx）。"""
    root = os.path.join(WS, "out", "reports")
    out = []
    if not os.path.isdir(root):
        return out
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            if not fn.lower().endswith((".pdf", ".ods", ".odt", ".fodt", ".xlsx")):
                continue
            p = os.path.join(dirpath, fn)
            try:
                if os.path.getmtime(p) >= t0 - 2:
                    out.append({"name": fn, "path": p, "bytes": os.path.getsize(p),
                                "dir": os.path.basename(dirpath)})
            except OSError:
                continue
    out.sort(key=lambda x: x["name"])
    return out


def _run_report_job(jid):
    job = REPORT_JOBS[jid]
    d, kind, cmd = job["dir"], job["kind"], job["cmd"]
    t0 = time.time()

    def say(step, pct):
        job["step"] = step
        job["progress"] = max(job["progress"], pct)
        job["elapsed"] = round(time.time() - t0, 1)

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["JXJIA_WS"] = WS
    tmp = os.path.join(WS, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    env["TEMP"] = env["TMP"] = tmp
    say("启动出件进程", 8)
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=WS, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", bufsize=1)
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                job["log"].append(line)
                job["log"] = job["log"][-160:]
            low = line.lower()
            if "convert" in low or "libreoffice" in low or ".odt" in low:
                say("LibreOffice 转换（%s）" % line[:40], 70)
            elif line.startswith("表-") or "生成" in line:
                say(line[:40], 45)
            elif "缺源" in line or "TAX_UNCONFIRMED" in line:
                say("门禁拦截：" + line[:40], 40)
            job["elapsed"] = round(time.time() - t0, 1)
            if time.time() - t0 > JOB_TIMEOUT:
                proc.kill()
                job["log"].append("超过 %d 秒未完成，已终止" % JOB_TIMEOUT)
                break
        job["rc"] = proc.wait()
    except Exception as e:  # 起进程本身失败
        job["rc"] = -1
        job["log"].append("启动失败：%s" % e)
    out = "\n".join(job["log"])
    say("收尾", 92)
    job["artifacts"] = _collect_artifacts(t0)
    job["elapsed"] = round(time.time() - t0, 1)
    job["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if job["rc"] == 0:
        job["state"] = "ok"
        job["step"] = "完成：出新产物 %d 个" % len(job["artifacts"])
        job["progress"] = 100
        job["error"] = None
    else:
        job["state"] = "fail"
        if "TAX_UNCONFIRMED" in out:
            job["error"] = {"code": "TAX_UNCONFIRMED", "message": "计税方式未确认，CLI 拒绝出件。",
                            "hint": "jxjia confirm-tax --dir <项目> --tax 一般|简易 --basis \"合同条款\" --by 确认人"}
        elif "TOTAL_UNVERIFIED" in out:
            job["error"] = {"code": "FEE_UNVERIFIED", "message": "取费缺源，不出总造价（TOTAL_UNVERIFIED）。",
                            "hint": "看日志里的「缺源即拒出」那一行，补齐源表金额后再出件。"}
        elif "convert" in out.lower() and "failed" in out.lower():
            job["error"] = {"code": "LO_CONVERT", "message": "LibreOffice 转换失败（出件中断）。",
                            "hint": "确认没有别的 LibreOffice 实例占用；重试一次，仍失败就导出诊断包。"}
        else:
            job["error"] = {"code": "E_REPORT_EXIT", "message": "出件进程退出码 %s。" % job["rc"],
                            "hint": "看下面日志最后几行；完整输出见 out\\web_log 与诊断包。"}
    _audit("generate-report", d, "OK" if job["rc"] == 0 else "FAIL",
           "job=%s kind=%s rc=%s artifacts=%d %.1fs"
           % (jid, kind, job["rc"], len(job["artifacts"]), job["elapsed"]))


@app.post("/api/report/generate")
def report_generate(body: dict):
    """页面内出件：起后台任务，返回 job id；进度用 /api/report/job 轮询。"""
    d = _project_dir(body.get("dir"))
    kind = (body.get("kind") or "audit").lower()
    if kind not in ("audit", "report"):
        raise HTTPException(400, "出件类型只能是 audit（真实工程审核报告）或 report（按口径出件）")
    gate = _report_gate(d, kind)
    if not gate.get("ok"):
        raise HTTPException(400, gate["message"])
    with JOB_LOCK:
        for j in REPORT_JOBS.values():
            if j["dir"] == d and j["state"] == "running":
                raise HTTPException(409, "这个工程正在出件（任务 %s），等它跑完再点。" % j["id"])
        jid = time.strftime("%m%d-%H%M%S") + "-%d" % (len(REPORT_JOBS) + 1)
        cmd, _ = _report_cmd(d, kind)
        REPORT_JOBS[jid] = {
            "id": jid, "dir": d, "kind": kind, "state": "running", "step": "排队",
            "progress": 2, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "ended": "",
            "elapsed": 0, "rc": None, "log": [], "artifacts": [], "error": None,
            "cmd": " ".join('"%s"' % c if " " in c else c for c in cmd),
        }
        while len(REPORT_JOBS) > JOB_KEEP:
            oldest = sorted(REPORT_JOBS, key=lambda k: REPORT_JOBS[k]["started"])[0]
            if REPORT_JOBS[oldest]["state"] == "running":
                break
            REPORT_JOBS.pop(oldest, None)
        job = dict(REPORT_JOBS[jid])
    _audit("generate-report", d, "START", "job=%s kind=%s cmd=%s" % (jid, kind, job["cmd"]))
    threading.Thread(target=_run_report_job, args=(jid,), daemon=True).start()
    return {"ok": True, "job": _job_public(job, with_cmd=True),
            "note": "后台出件中：页面会自动刷新进度与产物；2024 口径不出审定件。"}


@app.get("/api/report/job")
def report_job(id: str = Query(..., min_length=1)):
    j = REPORT_JOBS.get(id)
    if not j:
        raise HTTPException(404, "任务不存在或已被回收：%s" % id)
    return {"ok": True, "job": _job_public(j, with_cmd=True)}


@app.get("/api/report/jobs")
def report_jobs(dir: str = Query(None)):
    rows = [_job_public(j) for j in REPORT_JOBS.values()]
    if dir:
        rows = [r for r in rows if r["dir"] == os.path.abspath(dir)]
    rows.sort(key=lambda r: r["started"], reverse=True)
    return {"count": len(rows), "rows": rows}


@app.get("/api/reports")
def reports():
    items = []
    for sub in ("", "settle"):
        d = os.path.join(WS, "out", "reports", sub) if sub else os.path.join(WS, "out", "reports")
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if os.path.isfile(p) and fn.lower().endswith((".ods", ".pdf", ".odt", ".fodt")):
                items.append({"name": fn, "dir": os.path.basename(d) or "reports",
                              "bytes": os.path.getsize(p),
                              "mtime": int(os.path.getmtime(p)),
                              "path": p})
    return {"count": len(items), "rows": items}


# ---------------- 页内导入清单（CSV / 广联达导出 xlsx，2026-11-11） ----------------
IMPORT_MAX_BYTES = 20 * 1024 * 1024
IMPORT_EXT = (".csv", ".xlsx")
IMPORT_TMP = os.path.join(WS, "_tmp")


def _import_target(body):
    """决定导入落点：新建本地工程 / 当前空工程；真实工程与已有清单的工程一律不覆盖。"""
    target = (body.get("target") or "new").lower()
    d = body.get("dir")
    if target == "current":
        d = _project_dir(d)
        info = _project_info(d)
        kind = _classify_kind(d, info.get("kind") or "demo")
        if kind == "real":
            return None, {"code": "E_REAL_READONLY",
                          "message": "真实源表工程不允许被导入覆盖（清单 %d 条来自源表）。" % info["items"],
                          "hint": "选「新建工程」导入成新工程，真实工程保持只读。"}
        if info["items"] > 0:
            return None, {"code": "E_NOT_EMPTY",
                          "message": "当前工程已有 %d 条清单，导入会覆盖。" % info["items"],
                          "hint": "改选「新建工程」，或先另建一个空工程再导入。"}
        return d, None
    return "", None


@app.post("/api/import/file")
def import_file(body: dict):
    """上传清单文件并导入（base64 走 JSON，免 multipart 依赖）。

    body: {name, data_b64, target: "new"|"current", dir?, project_name?, boq?, tax?}
    """
    import base64
    name = os.path.basename((body.get("name") or "").strip())
    if not name:
        raise HTTPException(400, "文件名不能为空")
    ext = os.path.splitext(name)[1].lower()
    if ext not in IMPORT_EXT:
        raise HTTPException(400, "只支持 .csv（清单三列以上）或 .xlsx（广联达导出）")
    raw_b64 = body.get("data_b64") or ""
    if not raw_b64:
        raise HTTPException(400, "文件内容为空")
    try:
        data = base64.b64decode(raw_b64, validate=True)
    except Exception:
        raise HTTPException(400, "文件内容不是合法的 base64")
    if len(data) > IMPORT_MAX_BYTES:
        raise HTTPException(400, "文件超过 %d MB，先在 Excel 里拆小再导" % (IMPORT_MAX_BYTES // (1024 * 1024)))
    if len(data) < 8:
        raise HTTPException(400, "文件太小（%d 字节），看起来不是清单文件" % len(data))

    d, err = _import_target(body)
    if err:
        raise HTTPException(400, err["message"])

    ts = time.strftime("%Y%m%d_%H%M%S")
    stage = os.path.join(IMPORT_TMP, "import_%s_%d" % (ts, len(REPORT_JOBS) + 1))
    os.makedirs(stage, exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name)[:60] or ("import" + ext)
    src = os.path.join(stage, safe)
    with open(src, "wb") as f:
        f.write(data)

    created = ""
    if not d:
        pname = (body.get("project_name") or os.path.splitext(name)[0]).strip() or "导入工程"
        boq = body.get("boq") or "2013"
        if boq not in ("2013", "2024"):
            raise HTTPException(400, "清单规范只能是 2013 或 2024")
        tax = body.get("tax") or "一般"
        if tax not in ("一般", "简易"):
            raise HTTPException(400, "计税方式只能是一般或简易")
        safe_p = re.sub(r'[\\/:*?"<>|\s]+', "_", pname)[:40] or "导入工程"
        d = os.path.join(LOCAL_ROOT, "%s-%s" % (safe_p, ts))
        rc0, out0 = _run_cli(["init", "--dir", d, "--name", pname, "--boq", boq, "--tax", tax])
        if rc0 != 0:
            raise HTTPException(500, "新建工程失败：%s" % (out0.strip()[-300:] or "rc=%s" % rc0))
        created = d
        _audit("import-create-project", d, "OK", "name=%s boq=%s tax=%s" % (pname, boq, tax))

    sub = "import-csv" if ext == ".csv" else "import-boq-xlsx"
    rc, out = _run_cli([sub, "--dir", d, ("--csv" if ext == ".csv" else "--xlsx"), src])
    _audit("import-file", d, "OK" if rc == 0 else "FAIL",
           "file=%s target=%s rc=%s %s" % (safe, body.get("target") or "new", rc, ext))

    checks, summary = _import_checks(d, ext, out, safe)
    info = _project_info(d)
    staged = ""
    if rc == 0:
        # 导入成功：上传的临时文件没用了，直接清掉，避免 _tmp 里越堆越多
        import shutil as _sh
        _sh.rmtree(stage, ignore_errors=True)
    else:
        staged = stage
    return {"ok": rc == 0, "rc": rc, "dir": d, "created": created, "file": safe,
            "bytes": len(data), "staged": staged, "command": "%s --dir %s --%s %s"
            % (sub, d, ("csv" if ext == ".csv" else "xlsx"), safe),
            "project": {"name": info.get("name"), "items": info["items"],
                        "subitems": info["subitems"], "kind": _classify_kind(d, info.get("kind"))},
            "checks": checks, "summary": summary,
            "output": out.strip()[-4000:],
            "note": ("导入成功，清单树已可看" if rc == 0 else "导入未通过：看 checks 与 output")}


def _run_cli(argv):
    """以子进程跑 CLI（导入会写库，进程隔离更稳，也不抢 Web 进程的 stdout）。"""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["JXJIA_WS"] = WS
    tmp = IMPORT_TMP
    os.makedirs(tmp, exist_ok=True)
    env["TEMP"] = env["TMP"] = tmp
    cmd = [sys.executable, os.path.join(WS, "tools", "cli.py")] + list(argv)
    p = subprocess.run(cmd, cwd=WS, env=env, capture_output=True, timeout=600)
    out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
    return p.returncode, out


REPORT_LIKE = ("审减对比", "送审审定", "费用汇总", "单位工程费", "汇总表", "审核报告", "结算审核")


def _import_checks(d, ext, out, name=""):
    """三条硬校验回显：①编码/单位/量 合法性 ②量×单价 vs 金额 ③合计行；xlsx 另读 import_boq_xlsx.json。"""
    checks, summary = [], {}
    hit = [k for k in REPORT_LIKE if k in (name or "")]
    if hit:
        # 实测：审核报告的「审减对比」表也能被当清单表解析（编码/名称/单位/工程量齐全），
        # 一旦导入成功就是拿报告金额当清单价，必须显式提醒，不能只显示 PASS。
        checks.append({"name": "⓪ 文件类型（像报告不是清单）", "verdict": "WARN",
                       "detail": "文件名含「%s」：这类是审核/汇总报告产物，导入后会当成清单用。"
                                 "请确认是不是要从计价软件导出「分部分项工程量清单表」再导。" % "/".join(hit)})
    if ext == ".xlsx":
        rep_path = os.path.join(d, "out", "import_boq_xlsx.json")
        if os.path.exists(rep_path):
            try:
                with io.open(rep_path, encoding="utf-8") as f:
                    rep = json.load(f)
            except Exception:
                rep = None
            if rep:
                c = rep.get("checks") or {}
                rows = rep.get("rows") or []
                sheet_hit = [s for s in (rep.get("sheets") or {}) if any(k in s for k in REPORT_LIKE)]
                if sheet_hit and not hit:
                    checks.append({"name": "⓪ 表类型（sheet 名像报告）", "verdict": "WARN",
                                   "detail": "工作表「%s」看起来是审核/汇总表，不是清单表；导入后会当成清单用。"
                                             % "/".join(sheet_hit)})
                bad_code = [r for r in rows if "code" in str(r.get("verdict", "")).lower()
                            and r.get("verdict") != "OK"]
                bad_amt = [r for r in rows if r.get("verdict") not in ("OK", "CODE_BAD")
                           and r.get("amount_diff")]
                checks.append({"name": "① 编码/单位/量 合法性",
                               "verdict": "PASS" if c.get("codes_ok", True) and not bad_code else "WARN",
                               "detail": "非法编码 %d 条；导入 %d / 拒收 %d"
                                         % (len(bad_code), rep.get("imported", 0), rep.get("rejected", 0))})
                checks.append({"name": "② 量×单价 = 金额",
                               "verdict": "PASS" if not bad_amt else "WARN",
                               "detail": "金额不符 %d 条" % len(bad_amt)})
                checks.append({"name": "③ 合计行",
                               "verdict": "PASS" if c.get("sum_ok", True) else "WARN",
                               "detail": "合计=%s" % c.get("sum_amount", "无")})
                summary = {"boq_rows": len(rows), "imported": rep.get("imported"),
                           "warn": rep.get("warn"), "rejected": rep.get("rejected"),
                           "sum_amount": c.get("sum_amount")}
                return checks, summary
    # CSV 或没有 JSON 报告时：从命令行输出里抓
    m = re.search(r"imported=(\d+)", out)
    imported = int(m.group(1)) if m else None
    m2 = re.search(r"rejected=(\d+)", out)
    rejected = int(m2.group(1)) if m2 else None
    m3 = re.search(r"合计=([0-9.,\-]+)", out)
    checks.append({"name": "① 编码/单位/量 合法性",
                   "verdict": "PASS" if imported else "WARN",
                   "detail": "导入 %s 条，拒收 %s 条" % (imported, rejected)})
    checks.append({"name": "② 量×单价 = 金额",
                   "verdict": "PASS" if "差" not in out else "WARN",
                   "detail": "见输出中的差行" if "差" in out else "无明显差额行"})
    checks.append({"name": "③ 合计行",
                   "verdict": "PASS" if m3 else "WARN",
                   "detail": "合计=%s" % (m3.group(1) if m3 else "输出未给出")})
    summary = {"imported": imported, "rejected": rejected,
               "sum_amount": m3.group(1) if m3 else None}
    return checks, summary


# ---------------- 打开广联达工程文件（GBQ4 .xls / 导出 .xlsx） ----------------
OPEN_EXT = (".xls", ".xlsx")


def _toolmod(name):
    """按需导入 tools 下的模块。

    app 以 `--app-dir tools\\web` 启动，sys.path 里没有工作区根，这里补上再导入，
    避免把 engine / import_ 的逻辑复制一份到 Web 层。
    """
    for p in (WS, os.path.join(WS, "tools")):
        if p and p not in sys.path:
            sys.path.insert(0, p)
    return __import__(name, fromlist=["_"])


class _RowsSheet(object):
    """把 gbq_xls 出来的行列表适配成 openpyxl worksheet 的最小接口。

    只实现 engine/boq_xlsx.parse() 真正用到的入口：title / max_row / max_column / cell / iter_rows。
    **这是适配层，不是解析器**：表头识别、表页分类、小计跳过、编码校验仍全部由 boq_xlsx 负责，
    否则 GBQ4 与 xlsx 两路会各有一套口径。
    """

    def __init__(self, rows, title):
        self._rows = rows
        self.title = title
        self.max_row = len(rows)
        self.max_column = max((len(r) for r in rows), default=0)

    def cell(self, row=1, column=1):
        v = None
        if 1 <= row <= self.max_row and 1 <= column <= len(self._rows[row - 1]):
            v = self._rows[row - 1][column - 1]
        return type("_Cell", (), {"value": v})()

    def iter_rows(self, min_row=1, max_row=None, values_only=True):
        top = self.max_row if max_row is None else min(max_row, self.max_row)
        for i in range(min_row - 1, top):
            yield tuple(self._rows[i])


class _RowsBook(object):
    def __init__(self, sheets):
        self.worksheets = sheets

    def close(self):
        pass


def _loadmod_file(rel):
    """按文件路径加载单个模块（不走包 __init__）。

    `tools\\import_\\__init__.py` 会顺带导入 gccp_xlsx（依赖 openpyxl 等），
    而 GBQ4 直读只需要 gbq_xls.py（纯标准库 struct）。按文件加载可把依赖面压到最小，
    发布包里也就不必带整个 import_ 包。
    """
    path = os.path.join(WS, "tools", rel)
    if not os.path.exists(path):
        raise RuntimeError("缺模块 %s" % rel)
    key = "jx_" + os.path.basename(rel).replace(".", "_")
    spec = importlib.util.spec_from_file_location(key, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_opened(path, ext):
    """复用解析：.xls 先 gbq_xls 读 BIFF8，再交给 boq_xlsx.parse()；.xlsx 直接 parse()。"""
    boq = _toolmod("engine.boq_xlsx")
    if ext == ".xls":
        gbq = _loadmod_file(os.path.join("import_", "gbq_xls.py"))
        cells = gbq.read_xls(path)
        rows, nr, nc = gbq.to_rows(cells)
        book = _RowsBook([_RowsSheet(rows, os.path.splitext(os.path.basename(path))[0])])
        return boq.parse(path, workbook=book), {"cells": len(cells), "rows": nr, "cols": nc}
    return boq.parse(path), {}


def _gbq_tree(res):
    """把 parse() 的结果整理成页面要的三段：表页 / 分段树 / 平铺清单 + 合计。"""
    raw = res.get("boq") or []
    tree, index = [], {}
    items = []
    for it in raw:
        item = {"code": it.get("code"), "name": it.get("name"),
                "feature": it.get("feature") or "", "unit": it.get("unit") or "",
                "qty": it.get("qty"), "price": it.get("price"), "amount": it.get("amount"),
                "row": it.get("row"), "section": it.get("section") or "",
                "division": it.get("division") or "", "kind": it.get("kind"),
                "code_ok": it.get("code_ok")}
        items.append(item)
        key = (item["section"], item["division"])
        node = index.get(key)
        if node is None:
            node = {"section": item["section"] or "（未分段）",
                    "division": item["division"] or "", "kind": item["kind"], "items": []}
            index[key] = node
            tree.append(node)
        node["items"].append(item)

    amt = [x["amount"] for x in items if x["amount"] is not None]
    by_unit = {}
    for x in items:
        u = x["unit"] or "（无单位）"
        by_unit[u] = by_unit.get(u, 0) + 1
    sheets = []
    for nm, rec in (res.get("sheets") or {}).items():
        sheets.append({"name": nm, "type": rec.get("type"), "type_ex": rec.get("type_ex"),
                       "header_row": rec.get("header_row"), "header_rows": rec.get("header_rows"),
                       "cols": sorted(rec.get("cols") or {}), "n_rows": rec.get("n_rows")})
    totals = {"items": len(items), "amount_present": len(amt),
              "amount_missing": len(items) - len(amt),
              # 一个合价都没有时 Σ 不给 0.00：那是"源件没填"，不是"金额为零"
              "sum_amount": round(sum(amt), 2) if amt else None,
              "qty_missing": sum(1 for x in items if x["qty"] is None),
              "by_unit": by_unit}
    warnings = []
    if items and not amt:
        warnings.append("源件的「综合单价/合价」两列为空（招标清单常这样导出）："
                        "页面只显示工程量，合价一律写「未填」，不当 0 参与任何合计。")
    bad = [x for x in items if x.get("code_ok") is False]
    if bad:
        warnings.append("有 %d 条编码不符合 12 位国标/补充码格式（例：%s）。"
                        % (len(bad), bad[0]["code"]))
    if not items:
        warnings.append("没解析到清单行：确认这份表是「分部分项工程量清单表」，"
                        "而不是汇总表/审核报告；表页类型见上方 sheets。")
    return {"sheets": sheets, "tree": tree, "items": items, "totals": totals,
            "warnings": warnings, "checks": res.get("checks") or {}}


@app.post("/api/open/gbq")
def open_gbq(body: dict):
    """打开广联达工程文件（只读预览，不写工程库）。

    body: {name, data_b64} → 返回 {ok, file, grid, sheets, tree, items, totals, warnings, checks}
    GBQ4 .xls 按 BIFF8 直读（tools\\import_\\gbq_xls.py），再复用 engine/boq_xlsx.parse()。
    """
    import base64
    name = os.path.basename((body.get("name") or "").strip())
    if not name:
        raise HTTPException(400, "文件名不能为空")
    ext = os.path.splitext(name)[1].lower()
    if ext not in OPEN_EXT:
        return JSONResponse(status_code=400, content=_err_body(
            "E_BAD_EXT", "只支持 .xls（广联达 GBQ4 导出件）或 .xlsx（广联达导出报表）。",
            "在广联达里「导出 → Excel 报表」，选 Excel 格式后再传；CSV 请走「导入清单」。"))
    raw_b64 = body.get("data_b64") or ""
    if not raw_b64:
        raise HTTPException(400, "文件内容为空")
    try:
        data = base64.b64decode(raw_b64, validate=True)
    except Exception:
        raise HTTPException(400, "文件内容不是合法的 base64")
    if len(data) > IMPORT_MAX_BYTES:
        raise HTTPException(400, "文件超过 %d MB，先在广联达里拆小再传"
                            % (IMPORT_MAX_BYTES // (1024 * 1024)))
    if len(data) < 16:
        raise HTTPException(400, "文件太小（%d 字节），看起来不是广联达导出件" % len(data))

    ts = time.strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name)[:60] or ("open" + ext)
    stage = os.path.join(IMPORT_TMP, "open_%s_%s" % (ts, safe))
    os.makedirs(stage, exist_ok=True)
    src = os.path.join(stage, safe)
    with open(src, "wb") as f:
        f.write(data)
    try:
        res, grid = _parse_opened(src, ext)
    except Exception as e:
        _audit("open-gbq", name, "FAIL", "%s: %s" % (type(e).__name__, e))
        return JSONResponse(status_code=400, content=_err_body(
            "E_GBQ_UNREADABLE", "打不开这个文件：%s" % _clean(e, 160),
            "确认它是广联达「导出 Excel 报表」出来的件（.xls 应为 GBQ4 的 BIFF8，.xlsx 为导出报表）；"
            "损坏或被别的软件改过的件读不出。"))
    tree = _gbq_tree(res)
    out = {"ok": True, "file": {"name": name, "bytes": len(data), "fmt": ext},
           "grid": grid, "note": "只读预览：不写工程库；要落成工程请走「导入清单」。"}
    out.update(tree)
    _audit("open-gbq", name, "OK", "fmt=%s items=%d sheets=%d"
           % (ext, tree["totals"]["items"], len(tree["sheets"])))
    import shutil as _sh
    _sh.rmtree(stage, ignore_errors=True)
    return out


# ---------------- 首屏引导 / 新建项目 / 诊断包 ----------------
EXAMPLE_DIR = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
LOCAL_ROOT = os.path.join(WS, "out", "projects", "local")
USAGE_DOC = os.path.join(WS, "release", "使用说明.md")


@app.get("/api/onboarding")
def onboarding():
    """首屏引导：示例工程 / 新建项目 / 已有工程，附带口径徽标与自检状态。"""
    rows = _list_projects()
    by_kind = {}
    for x in rows:
        k = x.get("kind") or "demo"
        by_kind[k] = by_kind.get(k, 0) + 1
    real = by_kind.get("real", 0)
    demo = by_kind.get("demo", 0)
    ex = _project_info(EXAMPLE_DIR) if os.path.exists(os.path.join(EXAMPLE_DIR, "project.db")) else None
    return {
        "ok": True,
        "web_version": app.version,
        "workspace": WS,
        "example": ({"dir": EXAMPLE_DIR, "name": ex.get("name"), "road": ex.get("road") or "合盛路",
                     "items": ex["items"], "subitems": ex["subitems"],
                     "kind": ex.get("kind"), "available": True} if ex else
                    {"dir": EXAMPLE_DIR, "available": False,
                     "note": "示例工程未随包：可新建项目或用 CLI 导入"}),
        "projects": {"total": len(rows), "real": real, "demo": demo,
                     "local": by_kind.get("local", 0), "test": by_kind.get("test", 0),
                     "default": DEFAULT_PROJECT},
        "new_project": {"root": LOCAL_ROOT, "boq": ["2013", "2024"], "tax": ["一般", "简易"]},
        "caliber": CALIBER,
        "caliber_notes": ["2013 清单 / 2017 费用定额：待核实",
                          "2024 清单（GB/T 50500-2024）：待核实，不出审定件",
                          "2017 单价：源自源表·未复算（SRC_COPIED）",
                          "无价材料：待询价，不进合计"],
        "docs": {"使用说明": USAGE_DOC, "exists": os.path.exists(USAGE_DOC),
                 "quickstart": os.path.join(WS, "release", "quickstart.md")},
        "tips": [
            "左侧点选清单 → 中间看子目/换算/人材机 → 右侧看费用汇总",
            "页面只读：除「P6.3 编辑」外不写工程库；编辑一律留 operation_log",
            "出错时右上「诊断包」一键导出，不用手抄报错",
        ],
    }


@app.post("/api/new_project")
def new_project(body: dict):
    """新建空白工程（只写新目录 + 新 project.db，不碰既有工程与 gld.sqlite）。"""
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "工程名称不能为空")
    boq = body.get("boq") or "2013"
    if boq not in ("2013", "2024"):
        raise HTTPException(400, "清单规范只能是 2013 或 2024")
    tax = body.get("tax") or "一般"
    if tax not in ("一般", "简易"):
        raise HTTPException(400, "计税方式只能是一般或简易")
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name)[:40] or "新工程"
    d = os.path.join(LOCAL_ROOT, "%s-%s" % (safe, time.strftime("%m%d_%H%M%S")))
    if os.path.exists(os.path.join(d, "project.db")):
        raise HTTPException(400, "同名工程刚创建过，请换一个名称")
    rc, out = _call(["init", "--dir", d, "--name", name, "--boq", boq, "--tax", tax])
    if rc != 0:
        raise HTTPException(500, "创建工程失败：%s" % (out or "rc=%s" % rc))
    _audit("create-project", d, "OK", "name=%s boq=%s tax=%s" % (name, boq, tax))
    return {"ok": rc == 0, "dir": d, "name": name, "boq": boq, "tax": tax,
            "output": out.strip(),
            "note": "空工程：用 CLI import-csv / import-boq-xlsx 导入清单；页面不代填组价"}


def _diag_collect(ui_state=None):
    items = {}
    try:
        items["health.json"] = json.dumps(health(), ensure_ascii=False, indent=2)
    except Exception as e:  # 健康探测本身失败也要能出诊断包
        items["health.json"] = json.dumps({"error": str(e)}, ensure_ascii=False)
    try:
        items["projects.json"] = json.dumps(projects(), ensure_ascii=False, indent=2)
    except Exception as e:
        items["projects.json"] = json.dumps({"error": str(e)}, ensure_ascii=False)
    try:
        items["onboarding.json"] = json.dumps(onboarding(), ensure_ascii=False, indent=2)
    except Exception as e:
        items["onboarding.json"] = json.dumps({"error": str(e)}, ensure_ascii=False)
    if ui_state is not None:
        items["ui_state.json"] = json.dumps(ui_state, ensure_ascii=False, indent=2)
    env = [
        "生成的诊断包只含环境与状态，不含定额库/工程库原件（gld.sqlite、project.db 均不外带）",
        "time=%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
        "web_version=%s" % app.version,
        "workspace=%s" % WS,
        "python=%s" % sys.version.replace("\n", " "),
        "executable=%s" % sys.executable,
        "platform=%s" % platform.platform(),
        "cwd=%s" % os.getcwd(),
        "JXJIA_WS=%s" % os.environ.get("JXJIA_WS", ""),
        "TEMP=%s" % os.environ.get("TEMP", ""),
        "gld.sqlite=%s (exists=%s)" % (GLD, os.path.exists(GLD)),
        "unit2024_csv=%s (exists=%s)" % (UNIT_CSV, os.path.exists(UNIT_CSV)),
        "default_project=%s (exists=%s)" % (
            DEFAULT_PROJECT, os.path.exists(os.path.join(DEFAULT_PROJECT, "project.db"))),
        "soffice=%s" % r"C:\Program Files\LibreOffice\program\soffice.exe",
    ]
    items["env.txt"] = "\n".join(env) + "\n"
    # 最近错误日志（最多 10 份）
    logs = []
    if os.path.isdir(LOG_DIR):
        logs = sorted((f for f in os.listdir(LOG_DIR) if f.startswith("err_")), reverse=True)[:10]
    for fn in logs:
        try:
            with io.open(os.path.join(LOG_DIR, fn), encoding="utf-8", errors="replace") as f:
                items["errors/%s" % fn] = f.read()[-8000:]
        except Exception:
            pass
    if os.path.exists(AUDIT_LOG):
        try:
            with io.open(AUDIT_LOG, encoding="utf-8", errors="replace") as f:
                items["web_edit_audit.txt"] = f.read()[-8000:]
        except Exception:
            pass
    manifest = ["江西计价引擎 · 诊断包", "=" * 40,
                "生成时间 %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
                "Web 版本 %s" % app.version,
                "工作区 %s" % WS,
                "含 %d 个文件：" % len(items)]
    manifest += ["  - %s" % k for k in sorted(items)]
    manifest += ["", "不含：gld.sqlite、project.db、报表产物原件（体积大/涉原始数据）"]
    items["MANIFEST.txt"] = "\n".join(manifest) + "\n"
    return items


@app.get("/api/diag/export")
def diag_export(ui_state: str = Query("")):
    return _diag_write(json.loads(ui_state) if ui_state else {"source": "url"})


@app.post("/api/diag/export")
def diag_export_post(body: dict = None):
    return _diag_write(body or {})


def _diag_write(ui_state):
    os.makedirs(DIAG_DIR, exist_ok=True)
    items = _diag_collect(ui_state)
    path = os.path.join(DIAG_DIR, "诊断包_%s.zip" % time.strftime("%Y%m%d_%H%M%S"))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in items.items():
            z.writestr(k, v.encode("utf-8") if isinstance(v, str) else v)
    _audit("export-diag", path, "OK", "entries=%d" % len(items))
    return {"ok": True, "path": path, "bytes": os.path.getsize(path),
            "entries": sorted(items), "note": "诊断包不含定额库/工程库原件"}


@app.get("/api/diag/list")
def diag_list():
    rows = []
    if os.path.isdir(DIAG_DIR):
        for fn in sorted(os.listdir(DIAG_DIR), reverse=True):
            p = os.path.join(DIAG_DIR, fn)
            if os.path.isfile(p) and fn.endswith(".zip"):
                rows.append({"name": fn, "path": p, "bytes": os.path.getsize(p),
                             "mtime": int(os.path.getmtime(p))})
    return {"count": len(rows), "rows": rows[:20]}


# ---------------- 双口径出件索引（计价文书产出） ----------------
CALIBER_DIR = os.path.join(WS, "out", "reports", "caliber")
CALIBER_INDEX = os.path.join(CALIBER_DIR, "caliber_data.json")


@app.get("/api/caliber")
def caliber():
    """双口径出件：out\\reports\\caliber\\<口径>\\ + caliber_data.json（同源 hash）。"""
    out = {"ok": True, "available": False, "root": CALIBER_DIR,
           "index": CALIBER_INDEX, "hash": None, "generated_at": None,
           "calibers": [], "count": 0,
           "note": "产物目录固定 out\\reports\\caliber\\<口径>\\，索引 caliber_data.json；"
                   "2024 一律不出金额、不出审定件",
           "producer": "tools\\reports\\gen_caliber_reports.py"}
    if not os.path.exists(CALIBER_INDEX):
        out["note"] = ("还没有双口径出件：先跑 "
                       "& $py tools\\reports\\gen_caliber_reports.py（再 verify_caliber.py 自检）")
        return out
    try:
        with io.open(CALIBER_INDEX, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        out["note"] = "caliber_data.json 读不了：%s" % e
        return out
    out["available"] = True
    out["hash"] = data.get("source_hash")
    out["generated_at"] = data.get("generated_at")
    meta = data.get("calibers") or {}
    for cal in ("2013", "2024"):
        d = os.path.join(CALIBER_DIR, cal)
        files = []
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                p = os.path.join(d, fn)
                if os.path.isfile(p) and fn.lower().endswith((".pdf", ".ods", ".odt", ".fodt")):
                    files.append({"name": fn, "path": p, "bytes": os.path.getsize(p),
                                  "ext": os.path.splitext(fn)[1].lower()[1:]})
        saved = ((data.get("files") or {}).get(cal) or {})
        m = meta.get(cal) or {}
        amt = m.get("amount_mode") or ""
        amt_cn = {"computed": "已复算", "pending": "待核实（不出金额）"}.get(amt, amt)
        out["calibers"].append({
            "caliber": cal,
            "label": m.get("label") or ("%s 口径" % cal),
            "issue_level": m.get("issue_level") or ("可出审定件" if cal == "2013" else "不出审定件"),
            "amount_mode": amt_cn,
            "amount_mode_raw": amt,
            "measures": m.get("measures") or [],
            "guifei": m.get("guifei"),
            "tables": sorted(saved.keys()),
            "files": files,
            "pdf_count": len([x for x in files if x["ext"] == "pdf"]),
        })
        out["count"] += len(files)
    return out


# ---------------- 材料价覆盖率拆档（口径不许混说） ----------------
COV_SPLIT = os.path.join(WS, "out", "real", "材料价覆盖率_拆档.json")


@app.get("/api/material_coverage")
def material_coverage():
    """把 35.99% 拆成「可直接用 / 待核实参考 / 需另取价」——any_coverage 不是可用率。"""
    out = {"available": False, "path": COV_SPLIT,
           "note": "缺 out\\real\\材料价覆盖率_拆档.json；先跑 python tools\\real\\check_price_coverage_caliber.py"}
    if not os.path.exists(COV_SPLIT):
        return out
    try:
        with io.open(COV_SPLIT, encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        out["note"] = "拆档文件读不了：%s" % e
        return out
    out.update(d)
    out["available"] = True
    out["note"] = ("any_coverage 是「本市值＋省值命中」比例，**不是**可用率；"
                   "可用覆盖率 = 本市值 + 省值×±20% 内；省值须标「待核实参考」，不进合计")
    out["pct"] = {k: round(float(d.get(k) or 0) * 100, 2) for k in
                  ("any_coverage", "city_coverage", "province_coverage",
                   "usable_coverage", "city_direct", "province_reference", "need_quote")}
    return out


# ---------------- 静态页 ----------------
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")


# v1 编制台：导入与清单展示（不写 gld.sqlite）
if WS not in sys.path:
    sys.path.insert(0, WS)
from tools.web.v1_workbench import router as v1_router
try:                                    # 模块 API（定额推荐/人材机/造价指标/数据质量）
    from app.modules_api import router as mod_router
    app.include_router(mod_router)
except Exception:                       # 模块不可用不影响编制台
    pass
app.include_router(v1_router)


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))
