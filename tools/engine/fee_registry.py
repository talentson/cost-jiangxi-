# -*- coding: utf-8 -*-
"""费率选型注册表：按定额序列分派取费程序，禁止跨序列回退。

现状（2026-11-08）：
- 江西2017序列定额：out\\取费程序_江西2017.csv，已入库（55 个程序，912 行）
- 江西2004序列定额：out\\取费程序_江西2004.csv，**待数据侧交付**（文件不存在）
- 江西人防2013 / 2001序列 / sjms：**缺失**

对外接口：
  load_set(series) -> FeeSet
  candidates(series, specialty, tax_method, pricing_mode='清单计价') -> (单/多/缺, [候选], 原因)
  resolve_for_profile(profile_code) -> 该口径包覆盖的定额序列（口径包 quota_scope 跨序列时必须报歧义）

纪律：**缺哪套就报缺，绝不回退到 2017 费率**。
"""
import csv
import json
import os
import sqlite3

ROOT = r"D:\dsh\计价软件"
OUT = os.path.join(ROOT, "out")
DB = os.path.join(ROOT, "out", "engine", "jx_v2.sqlite")

PRICING_CLEAR = "清单计价"
PRICING_QUOTA = "定额计价工料法"

REGISTRY = [
    {"series": "江西2017序列定额", "csv": os.path.join(OUT, "取费程序_江西2017.csv"),
     "status": "待核实", "note": "55 程序 / 912 行"},
    {"series": "江西2004序列定额", "csv": os.path.join(OUT, "取费程序_江西2004.csv"),
     "status": "待核实", "note": "181 程序 / 3,342 行（清单计价 69 + 工料法 65 + 单价构成 49）；2026-11-09 到货"},
    {"series": "江西人防2013序列定额", "csv": None, "status": "缺失", "note": "未采集"},
    {"series": "江西2001序列定额", "csv": None, "status": "缺失", "note": "2001 序列序列级费率文件 0 个（数据侧已核）"},
    {"series": "sjms-04/06定额(待核实)", "csv": None, "status": "缺失", "note": "sjms 非同一套体系，仅跨套对照"},
]

# 专业 → 费用文件名（.ZYFY/.FY 的 basename，去扩展名）。按序列命名差异用别名兜住：
#   2017 序列：建筑 / 装饰 / 市政 / 安装 / 金属构件制安工程
#   2004 序列：建筑装饰工程 / 市政工程 分组，且金属为「金属结构制作安装工程」
BASE_ALIAS = {
    "建筑工程": ["建筑工程"],
    "装饰工程": ["装饰工程"],
    "市政建筑工程": ["市政建筑工程"],
    "市政安装工程": ["市政安装工程"],
    "金属结构制作安装工程": ["金属结构制作安装工程", "金属构件制安工程"],
    "金属构件制作安装工程": ["金属构件制作安装工程", "金属构件制安工程"],
    "桩基工程": ["桩基工程"],
    # 2004 费率表里同一专业两种写法（id 都是 1063）：带顿号 181 行、不带 169 行。
    # 程序文件名用带顿号那种；调用方两种都可能传 → 两个键都给出同一条别名链。
    "混凝土木构件制作安装工程": ["混凝土、木构件制作安装工程", "混凝土木构件制作安装工程"],
    "混凝土、木构件制作安装工程": ["混凝土、木构件制作安装工程", "混凝土木构件制作安装工程"],
    "人工大型土石方工程": ["人工大型土石方工程"],
    "机械大型土石方工程": ["机械大型土石方工程"],
    "建筑工程机械大型土石方工程": ["建筑工程机械大型土石方工程", "机械大型土石方工程"],
    "市政工程机械大型土石方工程": ["市政工程机械大型土石方工程", "市政机械大型土石方工程"],
    "园林绿化工程": ["园林工程", "园林绿化工程"],
    "园林工程": ["园林工程"],
    "园林绿化养护工程": ["园林绿化养护工程"],
    "城市照明设施养护维修工程": ["城市照明设施养护维修工程"],
    "多专业汇总": ["多专业汇总"],
    "通用安装工程": ["安装工程"],
    "安装工程": ["安装工程"],
}

# 2004 CSV 路径里的「标准层」分组，匹配专业时要跳过
SKIP_DIRS = {"13清单04定额", "18清单"}

# 计税方式写法归一（GBQ4：TaxMethod 空时看归档注释「注释计税方式」；GBQ6：[BidTemplate] 数字）
# 注意：GBQ4 注释写「增值税」的 73 个**判不了一般/简易**（增值税两法都可能），只能反算或等合同 → 待核实
TAX_ALIAS = {
    "1": "一般计税", "一般计税法": "一般计税", "一般计税": "一般计税",
    "2": "简易计税", "3": "简易计税", "简易计税": "简易计税", "简易计税法": "简易计税",
    "增值税": "待核实",
    "": "待核实", "0": "待核实",
}

_CACHE = {}


def entry_for(series):
    for e in REGISTRY:
        if e["series"] == series:
            return e
    return {"series": series, "csv": None, "status": "未注册", "note": ""}


def parse_program(path):
    seg = path.split("__")
    d = {"path": path, "pricing": seg[0] if seg else "", "kind": seg[1] if len(seg) > 1 else ""}
    rest = seg[2:] if len(seg) > 2 else []
    tax = None
    tax_label = None
    if rest and rest[0] in ("一般计税", "简易计税", "增值税", "增值税(简易计税)"):
        tax_label = rest[0]
        tax = "一般计税" if tax_label in ("一般计税", "增值税") else "简易计税"
        rest = rest[1:]
    d["tax"] = tax
    d["tax_label"] = tax_label
    filename = rest[-1] if rest else ""
    dirs = [x for x in rest[:-1] if x not in SKIP_DIRS]
    d["group"] = dirs[-1] if dirs else ""
    d["basename"] = filename.rsplit(".", 1)[0] if filename else ""
    d["specialty_path"] = " / ".join(dirs + ([filename] if filename else []))
    return d


def load_set(series):
    if series in _CACHE:
        return _CACHE[series]
    e = entry_for(series)
    fs = {"series": series, "status": e["status"], "note": e["note"], "csv": e["csv"],
          "programs": [], "rows": 0, "file_exists": bool(e["csv"] and os.path.exists(e["csv"]))}
    if fs["file_exists"]:
        fs["status"] = "已入库"
        rows = list(csv.DictReader(open(e["csv"], encoding="utf-8-sig")))
        fs["rows"] = len(rows)
        by_file = {}
        for r in rows:
            by_file.setdefault(r["__file"], []).append(r)
        for path in sorted(by_file):
            p = parse_program(path)
            p["row_count"] = len(by_file[path])
            p["rows"] = by_file[path]
            fs["programs"].append(p)
    _CACHE[series] = fs
    return fs


def candidates(series, specialty="", tax_method="", pricing_mode=PRICING_CLEAR):
    """返回 (判定, 候选列表, 原因)。判定 ∈ 唯一/多选/未匹配。

    专业匹配按「费用文件名 basename」对 BASE_ALIAS（跨序列命名差异已收进别名表），
    不再依赖目录名（2004 是「建筑装饰工程/建筑工程.ZYFY」，2017 是「建筑/建筑工程.ZYFY」）。
    """
    fs = load_set(series)
    if not fs["file_exists"]:
        return "未匹配", [], "费用程序集%s：%s" % (fs["status"], fs.get("note", ""))
    names = BASE_ALIAS.get((specialty or "").strip())
    tax = TAX_ALIAS.get((tax_method or "").strip(), (tax_method or "").strip())
    pool = [p for p in fs["programs"]
            if p["pricing"] == pricing_mode and p["kind"] == "费用文件"]
    if names:
        # 先按专业原名精确挑（避免别名把同专业两个文件都算进候选）
        exact_name = [p for p in pool if p["basename"] == (specialty or "").strip()]
        pool = exact_name if exact_name else [p for p in pool if p["basename"] in names]
    else:
        return "未匹配", [], "专业待核实（无专业无法选费用程序）"
    if tax == "待核实":
        # 同（归一计税, 专业）只留一条：优先「一般计税/简易计税」正规标签，其次旧标「增值税」
        chosen = {}
        for p in pool:
            key = (p["tax"], p["basename"])
            cur = chosen.get(key)
            if cur is None or (p.get("tax_label") == p["tax"] and cur.get("tax_label") != cur["tax"]):
                chosen[key] = p
        cands = list(chosen.values())
        if not cands:
            return "未匹配", [], "该专业无匹配费用文件（%s）" % specialty
        return "多选", cands, "计税方式待核实（候选 %d 条：%s）" % (
            len(cands), "/".join(sorted({str(p["tax"]) for p in cands})))
    exact = [p for p in pool if p["tax"] == tax and p.get("tax_label") == tax]
    alias = [p for p in pool if p["tax"] == tax and p.get("tax_label") != tax]
    cands = exact if exact else alias
    if len(cands) == 1:
        return "唯一", cands, ""
    if not cands:
        return "未匹配", [], "该专业+计税无费用文件（%s / %s）" % (specialty, tax)
    return "多选", cands, "同条件命中 %d 条" % len(cands)


def resolve_for_profile(profile_code):
    """口径包 → 定额序列。quota_scope 跨序列时必须报歧义（当前 3 个包都跨）。"""
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute("select * from caliber_profile where code=?", (profile_code,)).fetchone()
    if row is None:
        return {"profile": profile_code, "status": "未注册", "series": []}
    try:
        scope = json.loads(row["quota_scope"] or "[]")
    except Exception:
        scope = []
    series = []
    if scope:
        q = ",".join("?" * len(scope))
        series = [r["series"] for r in con.execute(
            "select distinct series from quota_book where id in (%s)" % q, scope)]
    status = "唯一" if len(series) == 1 else ("歧义" if len(series) > 1 else "空")
    return {"profile": profile_code, "status": status, "series": series,
            "boq_standard_id": row["boq_standard_id"], "note": row["note"]}
