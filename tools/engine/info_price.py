# -*- coding: utf-8 -*-
"""信息价消费层（引擎侧只读）——「工程同期省信息价」唯一入口（2026-11-11 定稿）。

数据源（Chief 2026-11-11 建成，直接用，不重复解析）
---------------------------------------------------
`out\\信息价\\info_price.sqlite`（42 MB）：45 期（期间 2023-01 ~ 2026-09，发布日 2023-02 ~ 2026-10）、
132,590 行；表 `info_price(issue,year,month,page,seq,name,spec,unit,city,price,tax,src_pdf)`
+ `info_issue(issue,year,month,rows,file)`；387 材料名 / 1,179 个「名称|规格|单位」组合 / 11 个设区市。

期次口径（硬）
--------------
- **期间从期号取**：`issue` 里「…年第N期」→ `YYYY-NN`；`year/month` 列是**发布月**（例：2023年第1期
  发布月是 2023-02），**不能直接当期间**，否则整体错一个月。
- **同期 = 期号完全相等**；查不到 → 「无同期信息价·待核实」，不跨期、不取中位、不编造。
- **城市必填**：信息价按 11 个设区市分列，工程所在城市必须显式给（`--city`）；不给 → 待核实，不拿南昌顶。

匹配与价税口径
--------------
- 匹配序：名称+规格精确 > 名称+规格包含 > 名称精确（该期该城市只有一条且无规格）。
- 单位不一致 **不换算**、直接拒；同名同规格多价 **不取中位**、直接拒。
- `price` 为**含税价**（`tax` 列如「13%」）；2017 定额基价是不含税口径，故表-05 默认取**除税价**
  `price / (1 + tax)`，并在表头写明；需要含税口径时显式 `--price-basis incl_tax`。

分层取价（2021 期起，2026-11-11 Chief 定）
------------------------------------------
- **只用 `unit_status = 'VERIFIED'` 的行**作 level1 取价依据；`UNVERIFIED`（单位空）即便有价
  也不得进价差合计，只能标「单位待核实」；
- **城市三态**：设区市（如 `景德镇`）/ **`全省`（合法值，单列全省价）** / 县区（`city`=县区、
  `city_parent`=所在设区市）；`分市·待核实` 为未定值，不参与取价；
- 取价优先级 **本设区市（含其县区）> 全省**；其他设区市**不参与**；
- 命中行带 `price_scope`：`CITY_<市>` 或 `PROVINCE_全省`，**不同 scope 的价差不得合成一个数**。

级次（写进数据字典，`out\\信息价\\pool_level_map_v2.csv`）
--------------------------------------------------------
1 = 省信息价（期号+城市，可回原文 PDF）；3 = `.jgs`/市场价；0 = 无来源。本模块只用省信息价（level 1）。

复现：
  python tools\\engine\\info_price.py --status
  python tools\\engine\\info_price.py --period 2023-06 --name 冷轧扭钢筋 --spec 综合 --unit t --city 南昌
"""
import argparse
import json
import os
import re
import sqlite3
from functools import lru_cache
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import price_period as PP  # noqa: E402

TABLE = "info_price"
DB_CANDIDATES = [
    os.path.join(WS, "out", "信息价", "info_price.sqlite"),
    os.path.join(WS, "out", "info_price", "info_price.db"),
    os.path.join(WS, "out", "info_price.db"),
    os.path.join(WS, "out", "gld_derived.sqlite"),
]
REQUIRED_COLS = ("name", "price")
# 计量单位白名单：**单位为空或不在白名单 → 一律当无价**。
# 依据 2026-11-11 数据侧复核：`n²`（OCR 把 m² 读成 n²）、`m²` 应为 m³、
# 以及单位空但价 6200/17000 的钢材，都是「看起来合理却不可用」的典型。
UNIT_WHITELIST = frozenset((
    "m", "m2", "m3", "km", "cm", "mm", "百米",
    "kg", "t", "g", "l", "ml", "斤",
    "个", "套", "片", "张", "块", "千块", "百块", "条", "根", "千根", "把", "只",
    "台", "座", "组", "副", "对", "樘", "扇", "榀", "节", "株", "杆", "箱",
    "kwh", "kw·h", "工日", "台班", "套.天",
    "元", "千元", "万元", "元/m2", "m2/m", "m2·h", "m3·h",
))


def unit_ok(u):
    """单位可用的判据：非空且在**白名单**内（白名单外一律当无价，不做容错猜写）。"""
    x = unit_norm(u)
    return bool(x) and x in UNIT_WHITELIST


def unit_inferred(row):
    """单位是否「推断待验」（`unit_src='推断·同名唯一'` / `review_flag='INFERRED_PENDING'`）。

    这类行**可用**（按 `unit_norm` 取价）但**不算已核**：产物必须标「单位系推断」，
    也不能计入隔离行数（隔离指硬错误/注记误取，不含推断待验）。
    """
    src = str(row.get("unit_src") or "")
    flag = str(row.get("review_flag") or "")
    return ("推断" in src) or flag.upper() == "INFERRED_PENDING"


RE_ISSUE_NO = re.compile(r"第\s*(\d+)\s*期")
# 价格格必须是**纯数字**才认价。数据侧这个坑：单元格写「详见2026年4月九江市补充部分地材」，
# 解析器用 re.search(数字) 从整格捞，把 2026（年）和 4（月）当成了价格（4 元/m³ 的混凝土）。
# 这里做防御：含中文/斜杠/连字符/百分号/空/多段数字 → 一律当无价，不做「搜第一个数字」。
RE_PURE_PRICE = re.compile(r"^-?\d+(?:\.\d+)?$")


def pure_price(v):
    """纯数字才返回 float；`4 元`、`/`、`-`、``、`1200-1500`、`详见…` 一律返回 None。"""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v if v is not None else "").strip().replace(",", "").replace("，", "")
    s = s.replace("元", "").strip()
    return float(s) if RE_PURE_PRICE.match(s) else None
# 期次映射唯一事实源（Chief 2026-11-11 生成）：issue -> period(YYYY-NN)
# 代码里不再解析 issue 字符串；写法再变只改生成器 tools\info_price\build_issue_period_map.py
ISSUE_MAP_CSV = os.path.join(WS, "out", "信息价", "_gate", "issue_period_map.csv")
PERIOD_UNKNOWN = "UNKNOWN"
# 相似度匹配的取价阈值：只用来「发现候选」，不作为取价依据。
# 低于此值 → 不认，必须人工登记别名（带依据+证据行）。0.60/0.67 这类宽容阈值
# 曾把「水泥 P.O42.5」配到「PO42.5(袋装)」——袋装/散装未分，属静默错配。
FUZZY_MIN_PRICE = 0.85
# 别名/归档表（每条带依据与证据行；无依据的写「不可配」，不许按名称相似度硬配）
ALIAS_JSON = os.path.join(WS, "out", "信息价", "别名表.json")
# 城市列位校验状态（取价前提开关）：PENDING 时任何产物必须打标，不得当定稿
CITY_RELIABILITY_JSON = os.path.join(WS, "out", "信息价", "城市列位校验.json")
CITY_REL_VERIFIED = "VERIFIED"
CITY_REL_PENDING = "PENDING"
# 可用，但库内已隔离一批价格异常行（数据侧离群分流后）：解禁、不挂「待校验」标，
# 但产物表尾必须写明隔离行数与比例，相关材料按无价处理。
CITY_REL_VERIFIED_QUAR = "VERIFIED_WITH_QUARANTINE"


def city_reliability(period):
    """返回 (status, note)。VERIFIED / VERIFIED_WITH_QUARANTINE / PENDING / UNKNOWN(→PENDING)。"""
    try:
        with open(CITY_RELIABILITY_JSON, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return CITY_REL_PENDING, "城市列位校验状态未登记（按 PENDING 处理）"
    e = (data.get("periods") or {}).get(str(period)) or {}
    st = str(e.get("status") or CITY_REL_PENDING).upper()
    return st, str(e.get("note") or "")


# 隔离分项（互斥求和项，2026-11-16）：city_unknown 与非材料此前被漏在断言外
# （旧表 245+271+37+4+98=655 本来闭合，就因为漏了 city_unknown）。note_misread 是
# 独立标注列、可与任一类重叠，**不入和**，只作披露。
QUARANTINE_PARTS = ("hard_error", "unit_missing", "unit_wrong", "seq_shift",
                    "city_unknown", "no_reason", "non_material")


def city_quarantine(period, strict=False):
    """隔离参数（逐期取 JSON），返回 dict：
    rows / pct / hard_error / unit_wrong / seq_shift / no_reason / city_unknown /
    non_material / inferred，另附 identity（隔离分项恒等式结论）。
    `rows` 是**全期全城市**的隔离总量（不是本表价源池的不可用行数）；缺字段给 None，不猜。

    identity.status：
      PASS        全部互斥项齐全且 sum == rows
      UNVERIFIED  有互斥项缺字段（缺字段当未闭合，不当 0）；strict=True 时升级为 raise
      （sum != rows 一律 raise，不返回 FAIL 状态——对不上就是错，不给它一个“状态”蒙混）
    """
    try:
        with open(CITY_RELIABILITY_JSON, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    e = (data.get("periods") or {}).get(str(period)) or {}
    q = {
        "rows": e.get("quarantined_rows"),      # 隔离行数（全期全城市）
        "period_rows": e.get("rows"),           # 该期总行数（算硬错误率用）
        "pct": e.get("quarantined_pct"),
        "hard_error": e.get("hard_error_rows"),
        "unit_missing": e.get("unit_missing_rows"),
        "unit_wrong": e.get("unit_wrong_rows"),
        "seq_shift": e.get("seq_shift_rows"),
        "no_reason": e.get("no_reason_rows"),
        "city_unknown": e.get("city_unknown_rows"),
        "note_misread": e.get("note_misread_rows"),
        "inferred": e.get("inferred_unit_rows"),
        "non_material": e.get("non_material_rows"),
        "header_note": e.get("header_note"),
        "pool_release": bool(e.get("pool_release")),
        "pool_release_scope": e.get("pool_release_scope"),
        "pool_rows": e.get("pool_rows"),
        "pool_unusable": e.get("pool_unusable"),
        "limited_note": e.get("limited_note"),
    }
    # 分项必须互斥且加总等于隔离总数。**缺字段不得静默跳过**（2026-11-16 修）：
    # 旧写法 `if rows and all(p is not None)` 在 no_reason=None 时整段失效，
    # 于是「分项和 ≠ 总数」既没报错也没记录，属于关着的断言，不是通过的断言。
    present = {k: q.get(k) for k in QUARANTINE_PARTS}
    missing = [k for k, v in present.items() if v is None]
    total = sum(v for v in present.values() if v is not None)
    diff = None if q["rows"] is None else total - q["rows"]
    if missing:
        msg = ("%s 隔离分项缺字段 [%s]，已现分项和 %s（quarantined_rows=%s，差 %s）；"
               "缺字段按未闭合处理，不得当 0"
               % (period, ", ".join(missing), total, q["rows"], diff))
        if strict or diff not in (None, 0):
            raise ValueError(msg)
        print("WARN 隔离恒等式 UNVERIFIED：" + msg, file=sys.stderr)
        status = "UNVERIFIED"
    else:
        if diff != 0:
            raise ValueError("%s 隔离分项之和 %d ≠ quarantined_rows %d（分项须互斥：%s）"
                             % (period, total, q["rows"], "+".join(QUARANTINE_PARTS)))
        status = "PASS"
    q["identity"] = {"status": status, "sum": total, "rows": q["rows"], "diff": diff,
                     "missing": missing, "parts": present}
    return q
SCOPE_PROVINCE = "PROVINCE_全省"
SCOPE_CITY = "CITY_%s"
SCOPE_NON_MATERIAL = "NON_MATERIAL"


def scope_bucket(ps):
    """`price_scope` → 桶名的**唯一出口**（Chief 2026-11-14 定）。

    今天四次“改一处、同源没跟”的根因是：判据被复制在 20 个文件里，新增一个取值
    （`NON_MATERIAL`）必然漏掉若干副本。凡消费方都调这里，**新增取值只改这一处**。

    返回：`非材料` / `市价` / `省价` / `未知`。
    """
    p = str(ps or "").strip()
    if p == SCOPE_NON_MATERIAL:
        return "非材料"
    if p.startswith("CITY"):
        return "市价"
    if p.startswith("PROVINCE"):
        return "省价"
    return "未知"
PROVINCE_CITY = "全省"
UNDECIDED_CITY = "分市·待核实"
NO_UNIT = "单位待核实（UNVERIFIED）"
# 同量纲固定系数：只允许这两对；跨量纲（m³↔t、m²↔m³、块↔m²）返回 None，需密度/厚度/规格，禁止硬换
# 价格换算系数（**乘在单价上**）：1 t = 1000 kg ⇒ 元/t → 元/kg 要 ×0.001
UNIT_FACTORS = {
    ("t", "kg"): 0.001, ("kg", "t"): 1000.0,
    ("m3", "l"): 0.001, ("l", "m3"): 1000.0, ("m³", "l"): 0.001, ("l", "m³"): 1000.0,
    ("m3", "m³"): 1.0, ("m³", "m3"): 1.0,
}


# 单位归一：先 norm（全角/空白/大写），再查别名表。
# 注意 `延米`：只有**线性材料**（管、线、型材、缘石、护栏）才等于 m；若出现在板材/面积类
# 材料上，必须按材料族判（交付长度 vs 面积不同量纲），不能全局一律 → m，遇到再按族细化。
UNIT_ALIAS = {"㎡": "m2", "m²": "m2", "M2": "m2", "M²": "m2", "平米": "m2", "平方米": "m2",
              "米": "m", "延米": "m", "厘米": "cm", "毫米": "mm", "公里": "km",
              "千瓦时": "kwh", "度": "kwh", "KWH": "kwh", "KW·H": "kwh",
              "m³": "m3", "M³": "m3", "立方米": "m3", "立方": "m3",
              "㎏": "kg", "KG": "kg", "千克": "kg", "公斤": "kg",
              "t": "t", "T": "t", "吨": "t",
              "L": "l", "升": "l", "ML": "ml"}


def unit_norm(u):
    """单位归一：先 norm（全角/空白/大写），再映射常见写法。"""
    x = norm(u)
    return UNIT_ALIAS.get(x, UNIT_ALIAS.get(str(u or "").strip(), x)).lower() if x else ""


def unit_factor(u_from, u_to):
    """同量纲**价格**换算系数（乘在单价上）；不允许的组合返回 None（不猜、不硬换）。"""
    a, b = unit_norm(u_from), unit_norm(u_to)
    if not a or not b:
        return None
    if a == b:
        return 1.0
    return UNIT_FACTORS.get((a.lower(), b.lower()))


def norm(s):
    """比对用归一：全角→半角、去空白与常见分隔符、大写。"""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s))
    s = re.sub(r"[\s\u3000·、,，;；（）()【】\[\]/\\]+", "", s)
    return s.upper()


# 范围综合价限定：`(综合)` / `(综合价)` / `（综合）` 是"该品目的综合价"这一范围说明，
# **不是另一个产品**。归一后是「铁件综合」「铁件综合价」，必须剥掉才能与库里的「铁件」同名。
# 与之相对：品种/等级/型号限定（盲道吸水砖、高效脱模剂、PR118）属异品目，**不得剥离**。
# 安装组合件（10m基础铁件，法兰安装，unit=套）既不在本规则内，也过不了同单位闸。
_COMPREHENSIVE_SUFFIX = ("综合价", "综合")


def strip_comprehensive(nm):
    """剥掉范围综合价后缀；剥完不足 2 字则原样返回（防止「综合」本身被剥空）。"""
    t = nm or ""
    for suf in _COMPREHENSIVE_SUFFIX:
        if t.endswith(suf) and len(t) - len(suf) >= 2:
            return t[: len(t) - len(suf)]
    return t


def _load_alias_table():
    if not os.path.isfile(ALIAS_JSON):
        return []
    with open(ALIAS_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=None)
def family_of(name):
    """材料族（粗分）：相似度匹配**同族才放行**，跨族一律不配，无论 LCS 多高。

    作用：挡「水泥→碎石」「标准砖→砼侧石」「石屑→碎石」这类靠字形相似跨族错配。
    跨族但确实同物的，只能走 `别名表.json` 人工登记（带依据与证据行）。
    返回 None 表示无法归类（此时不拦，因为无从判断）。
    """
    n = norm(name)
    if not n:
        return None
    for fam, keys in FAMILIES:
        if any(k in n for k in keys):
            return fam
    return None


# 顺序有意义：先判更专的族（沥青混凝土必须先于沥青、砌块先于砖）
FAMILIES = (
    ("沥青混凝土", ("沥青砼", "沥青混凝土", "AC1", "AC2", "AC-", "SMA", "改性沥青砼")),
    ("沥青", ("沥青", "乳化沥青")),
    ("水泥", ("水泥", "PO4", "PS3", "P.O", "复合硅酸盐")),
    ("混凝土", ("砼", "混凝土", "预拌", "商品砼")),
    ("砂浆", ("砂浆", "干混", "干粉", "抹灰")),
    ("砂", ("砂", "中砂", "粗砂", "细砂", "精品砂")),
    ("碎石", ("碎石", "石屑", "卵石", "毛石", "块石", "片石", "石渣")),
    ("砖", ("砖", "砌块", "加气")),
    ("石材", ("花岗岩", "大理石", "路沿石", "缘石", "侧石", "人行道板")),
    ("钢材", ("钢筋", "螺纹钢", "圆钢", "型钢", "角钢", "槽钢", "扁钢", "钢板", "铁丝", "焊条")),
    ("管材", ("管", "波纹管", "钢管", "塑料管")),
    ("电料", ("电线", "电缆", "绞线", "配电", "开关", "插座")),
    ("涂料", ("涂料", "漆", "底漆", "面漆", "标线")),
    ("防水", ("防水卷材", "防水", "止水")),
    ("木材", ("木材", "板枋", "模板", "木方")),
    ("玻璃", ("玻璃",)),
    ("燃料", ("柴油", "汽油", "煤", "燃气")),
    ("水电", ("电", "水", "蒸汽")),
)


@lru_cache(maxsize=1)
def load_aliases(cache_bust=0):
    """整表读取（缓存一次）。改了 JSON 需要重启进程或传 cache_bust=1。"""
    return _load_alias_table()


def resolve_alias(name, spec=None, unit=None):
    """项目材料名 → 信息价材料行的归档映射（读 `别名表.json`）。

    只在名称精确匹配失败后才用；每条必须有 `basis`（依据）与 `evidence`（命中行），
    没有依据的不进这张表（写「不可配」，按品目不同处理）。
    返回 dict 或 None。
    """
    return _resolve_from(load_aliases(), name, spec, unit)


def _resolve_from(table, name, spec, unit):
    n, s, u = norm(name), norm(spec), unit_norm(unit)
    for e in table:
        if norm(e.get("src_name")) != n:
            continue
        es = norm(e.get("src_spec"))
        if es and s and es != s:
            continue
        eu = unit_norm(e.get("src_unit"))
        if eu and u and eu != u:
            continue
        return e
    return None


def load_aliases_raw(path=None):
    p = path or ALIAS_JSON
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=None)
def lcs_ratio(a, b):
    """归一化最长公共子序列占较长串的比例（0~1）；用于名称近似档。"""
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    n, m = len(a), len(b)
    prev = [0] * (m + 1)
    for i in range(1, n + 1):
        cur = [0] * (m + 1)
        for j in range(1, m + 1):
            cur[j] = prev[j - 1] + 1 if a[i - 1] == b[j - 1] else max(prev[j], cur[j - 1])
        prev = cur
    return prev[m] / float(max(n, m))


def tax_rate(tax):
    """'13%' → 0.13；'9%' → 0.09；空/无法解析 → None。"""
    if tax is None:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", str(tax))
    if m:
        return float(m.group(1)) / 100.0
    try:
        v = float(str(tax).strip())
        return v / 100.0 if v > 1 else v
    except (TypeError, ValueError):
        return None


def find_db():
    for p in DB_CANDIDATES:
        if not os.path.isfile(p):
            continue
        try:
            con = sqlite3.connect("file:%s?mode=ro" % p.replace("\\", "/"), uri=True)
            ok = con.execute(
                "select count(*) from sqlite_master where type='table' and name=?",
                (TABLE,)).fetchone()[0]
            con.close()
            if ok:
                return p
        except sqlite3.Error:
            continue
    return None


class InfoPrice(object):
    """只读信息价。`available=False` 时所有查询返回 None（原因写清）。"""

    LCS_CALLS = 0           # 类级计数器：本进程内 LCS 调用次数（性能口径，跑完回报）

    def __init__(self, path=None):
        self.path = path or find_db()
        self.available = False
        self.cols = []
        self.n_rows = 0
        self.flavor = None          # 'issue'（真实库）或 'period'（早期 fixture）
        self._pmap = {}             # period -> {"issues":[...], "label":..., "publish":...}
        self._issue2period = {}     # issue -> period（来自 issue_period_map.csv）
        self._pool_cache = {}       # (period,city,unscoped,verified,allow_suspect) -> (rows, n)
        self.warnings = []          # 归一化过程中的 WARN（不静默）
        if not self.path or not os.path.isfile(self.path):
            return
        try:
            con = sqlite3.connect("file:%s?mode=ro" % self.path.replace("\\", "/"), uri=True)
            self.cols = [r[1] for r in con.execute("pragma table_info(%s)" % TABLE)]
            if not all(c in self.cols for c in REQUIRED_COLS):
                con.close()
                return
            self.n_rows = con.execute("select count(*) from %s" % TABLE).fetchone()[0]
            self.flavor = "issue" if ("issue" in self.cols and "year" in self.cols) else "period"
            if self.flavor == "issue":
                # 库侧已加 period 列（数据侧统一成 YYYY-NN）→ 优先直接取，唯一取值口；
                # 没有该列时才读 issue_period_map.csv（fixture 走这条）。
                has_period_col = "period" in self.cols
                self._issue2period = ({} if has_period_col else self._load_issue_map())
                cols = "issue, year, month%s" % (", period" if has_period_col else "")
                for row in con.execute(
                        "select distinct %s from %s" % (cols, TABLE)):
                    issue, y, mo = str(row[0]), row[1], row[2]
                    if has_period_col:
                        period = str(row[3] or "").strip() or PERIOD_UNKNOWN
                    else:
                        period = self._issue2period.get(issue) or PERIOD_UNKNOWN
                        if period == PERIOD_UNKNOWN:
                            self.warnings.append(
                                "issue 未在期次映射表中：%r（按 %s 处理，请补生成器）"
                                % (issue, PERIOD_UNKNOWN))
                    e = self._pmap.setdefault(period, {"issues": [], "label": period,
                                                       "publish": "%s-%s" % (y, mo)})
                    if issue not in e["issues"]:
                        e["issues"].append(issue)
            con.close()
            self.available = True
        except sqlite3.Error:
            self.available = False

    # ---- 基础查询 ----
    def _load_issue_map(self):
        """加载 `issue_period_map.csv` 建 issue -> period 反查字典（唯一期次口径）。

        规则（生成器侧，本模块不再解析字符串）：
          - 纯 `YYYY-MM` 直取（8 期）；
          - 长串取「第N期」的 N —— 期号月，不是目录日期里的发布月（45 期）；
          - 都解析不出 → `UNKNOWN`，不猜。
        同一 issue 映射到两个 period → **直接 raise**（不许静默取第一个）。
        """
        # 库同目录的映射表优先（fixture 自带），否则用项目唯一事实源
        near = os.path.join(os.path.dirname(self.path or ""), "issue_period_map.csv")
        src = near if os.path.isfile(near) else ISSUE_MAP_CSV
        if not os.path.isfile(src):
            self.warnings.append("期次映射表缺失：%s（全部 issue 按 UNKNOWN 处理）" % src)
            return {}
        import csv
        m = {}
        with open(src, "r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                issue = (row.get("issue") or "").strip()
                period = (row.get("period") or "").strip()
                if not issue:
                    continue
                if not period:
                    period = PERIOD_UNKNOWN
                prev = m.get(issue)
                if prev and prev != period:
                    raise ValueError(
                        "期次映射冲突：issue=%r 同时映射到 %r 与 %r（%s）"
                        % (issue, prev, period, ISSUE_MAP_CSV))
                m[issue] = period
        known = set(p for p in m.values() if p != PERIOD_UNKNOWN)
        if len(known) != len(set(m.values())):
            self.warnings.append("期次映射表中存在 period=UNKNOWN 的 issue %d 条"
                                 % sum(1 for p in m.values() if p == PERIOD_UNKNOWN))
        return m

    def _con(self):
        con = sqlite3.connect("file:%s?mode=ro" % self.path.replace("\\", "/"), uri=True)
        con.row_factory = sqlite3.Row
        return con

    def periods(self):
        if not self.available:
            return []
        if self.flavor == "issue":
            return sorted(self._pmap)
        con = self._con()
        try:
            return [r[0] for r in con.execute(
                "select distinct period from %s order by period" % TABLE) if r[0]]
        finally:
            con.close()

    def cities(self, period=None):
        if not self.available or "city" not in self.cols:
            return []
        con = self._con()
        try:
            if period and self.flavor == "issue" and period in self._pmap:
                iss = self._pmap[period]["issues"]
                q = "select distinct city from %s where issue in (%s)" % (
                    TABLE, ",".join("?" * len(iss)))
                return sorted(r[0] for r in con.execute(q, iss) if r[0])
            return sorted(r[0] for r in con.execute(
                "select distinct city from %s" % TABLE) if r[0])
        finally:
            con.close()

    def period_label(self, period):
        lab = None
        if self.flavor == "issue" and period in self._pmap:
            lab = self._pmap[period]["label"]
        if not lab or "年第" not in str(lab):
            # 裸期间（库内 issue=2021-06）：先按期间生成短期号「2021年第6期」，再用登记兜底
            m = re.match(r"^(\d{4})-(\d{1,2})$", str(period or ""))
            if m:
                lab = "%s年第%d期" % (m.group(1), int(m.group(2)))
            else:
                reg = PP.find(period)
                lab = (reg or {}).get("period_label") or lab
        return lab or period

    def publish_month(self, period):
        if self.flavor == "issue" and period in self._pmap:
            return self._pmap[period]["publish"]
        r = PP.find(period)
        return (r or {}).get("publish_date")

    def has_period(self, period):
        return self.available and period in set(self.periods())

    # ---- 匹配 ----
    def _unit_verified(self, row):
        """只有**显式标 UNVERIFIED** 的行才排除；空值/缺列视为可用（数据侧只标不确定性）。"""
        if "unit_status" not in self.cols:
            return True
        return str(row.get("unit_status") or "").strip().upper() != "UNVERIFIED"

    def _scope_of(self, row, city):
        """一行属于哪个价源口径：本设区市（含其县区）/ 全省 / 不参与。

        库内若有 `price_scope` 列（数据侧预算：CITY_<市> / PROVINCE_全省 / CITY_其他），以它为准；
        否则按 city（+可选的 city_parent）现算。
        """
        c = str(row.get("city") or "").strip()
        ps = str(row.get("price_scope") or "").strip() if "price_scope" in self.cols else ""
        if ps == "PROVINCE_全省" or (not ps and c == PROVINCE_CITY):
            return SCOPE_PROVINCE, "全省价"
        if ps:
            # 判据是 (city, price_scope) 二元组，不是 scope 一个字段：
            # `CITY_市本级` 是「相对所属城市的档位」，2021-06 这一档横跨 11 个市
            # （吉安 240 / 萍乡 228 / … / 景德镇 176 / 南昌 142）。只看 scope 会把
            # 别的市的市本级价当成本项目城市用，同名多条价不一致 → 全部落「不取中位」。
            if ps.startswith("CITY") and city and c == city:
                return "CITY_市本级", "市本级价"
            return None, ""          # 其他城市 / COUNTY_县区 / UNKNOWN：不参与
        cp = str(row.get("city_parent") or "").strip() if "city_parent" in self.cols else ""
        if city and c == city:
            return SCOPE_CITY % city, "分市价"
        if city and cp == city:
            return SCOPE_CITY % city, "分市价（县区行 %s）" % c
        return None, ""

    def lookup(self, period, name, spec=None, unit=None, city=None,
               price_basis="ex_tax", require_verified=True, scopes=None,
               spec_tier="strict", name_fuzzy=0.0, allow_suspect=False):
        """同期匹配（唯一入口）。别名与单位换算在 `_lookup_core` 的**口径层内**处理。"""
        return self._lookup_core(period, name, spec, unit, city,
                                 price_basis=price_basis,
                                 require_verified=require_verified, scopes=scopes,
                                 spec_tier=spec_tier, name_fuzzy=name_fuzzy,
                                 allow_suspect=allow_suspect)

    def _lookup_core(self, period, name, spec=None, unit=None, city=None,
                     price_basis="ex_tax", require_verified=True, scopes=None,
                     spec_tier="strict", name_fuzzy=0.0, allow_suspect=False):
        """同期匹配一条价格；匹配不确定 → None + 原因（不猜）。

        scopes：允许的价源口径顺序；传 ("CITY",) 表示只要本城市市本级价。
        """
        if not self.available:
            return _miss("信息价库未接入（out\\信息价\\info_price.sqlite 不存在或表缺失）")
        if not period:
            return _miss("未给期号")
        if period not in set(self.periods()):
            return _miss("库内无 %s 期（现有 %s ~ %s；不得用别的期次顶）"
                         % (period, (self.periods() or ["-"])[0], (self.periods() or ["-"])[-1]),
                         period=period)
        if "city" in self.cols and not city:
            return _miss("未指定工程所在城市（信息价按设区市/全省分列，不拿别的城市顶）",
                         period=period)
        unscoped = "city" not in self.cols    # 老库/自测库：没有城市维度，全部行视为单一池
        scopes = tuple(scopes or ("CITY", "PROVINCE"))
        city_rows, unverified_n = self._period_pool(
            period, city, unscoped, require_verified, allow_suspect)
        if city_rows is None:
            return _miss("%s 期无可算价格行" % period, period=period)
        if not city_rows:
            if require_verified and "unit_status" in self.cols and unverified_n:
                return _miss("%s 期仅有 UNVERIFIED 行（%d 条，单位缺失），不参与价差"
                             % (period, unverified_n), period=period)
            return _miss("%s 期无 %s 或全省价（其他设区市不参与）" % (period, city),
                         period=period)
        tried = []
        first_miss = None
        cand, how, scope, fuzzy_note = [], None, None, ""
        alias_used = None
        alias = resolve_alias(name, spec, unit)   # 口径层内生效，避免全省价顶市本级
        for key in (("UNSCOPED",) if unscoped else scopes):
            if key == "UNSCOPED":
                pool, label = [r for sc, r in city_rows], "UNSCOPED"
            elif key == "CITY":
                pool = [r for sc, r in city_rows if str(sc).startswith("CITY_")]
                label = "CITY_市本级"
            elif key == "PROVINCE":
                pool = [r for sc, r in city_rows if sc == SCOPE_PROVINCE]
                label = SCOPE_PROVINCE
            else:
                continue
            if not pool:
                continue
            tried.append(label)
            cand, how, fuzzy_note, miss = self._match_in_pool(
                pool, name, spec, unit, name_fuzzy)
            alias_used = None
            if not cand and alias:
                # 同一口径池内再试别名：市本级有这条材料（只是名称归档不同）时，
                # 必须先在本级命中，不许掉到全省价去顶。
                c2, h2, f2, m2 = self._match_in_pool(
                    pool, alias["dst_name"], alias.get("dst_spec"),
                    alias.get("dst_unit"), 0.0)
                if c2:
                    f = unit_factor(alias.get("dst_unit"), unit)
                    if f is None:
                        miss = ("别名归档 %s 单位不可换算：%s→%s（须登记推导式）"
                                % (alias["dst_name"], alias.get("dst_unit"), unit))
                        if not first_miss:
                            first_miss = {"%s：%s" % (label, miss)}
                        cand = []
                    else:
                        cand, how, fuzzy_note = c2, h2, f2
                        note = "；别名[%s→%s]" % (name, alias["dst_name"])
                        if f != 1.0:
                            note += "；单位换算 %s→%s ×%g" % (
                                alias.get("dst_unit"), unit, f)
                        how = (how or "") + note
                        alias_used = alias
                elif m2 and not first_miss:
                    first_miss = {"%s：%s（别名 %s 亦未命中）"
                                  % (label, m2, alias["dst_name"])}
            if miss and not first_miss:
                first_miss = {"%s：%s" % (label, miss)}
            if cand:
                scope = label
                break
        if not cand:
            detail = "；".join(sorted(first_miss)) if first_miss else ""
            return _miss("同期（%s）无匹配材料：%s%s"
                         % ("/".join(tried) or "-", name,
                            ("（%s）" % detail) if detail else ""),
                         period=period, price_scope=(SCOPE_CITY % city))
        r = cand[0]
        sc, scope_note = self._scope_of(r, city)
        incl = float(r["price"])
        rate = tax_rate(r.get("tax"))
        price = incl
        basis_note = "含税价（原值）"
        if price_basis == "ex_tax":
            if "tax" not in self.cols:
                basis_note = "库无税率列，按原值使用（价税口径未标注）"
            elif rate is None:
                return _miss("该行无税率、无法除税（不猜税率）：%s" % name,
                             period=period, candidates=_brief(cand), price_scope=sc)
            else:
                price = incl / (1.0 + rate)
                basis_note = "除税价 = 含税 %s ÷ (1+%d%%)" % (incl, round(rate * 100))
        # ③ 别名命中：单位换算（价格系数，同量纲）并留痕
        conv = None
        if alias_used:
            f = unit_factor(alias_used.get("dst_unit"), unit)
            p_before, i_before = price, incl
            price = price * f
            incl = incl * f
            conv = {"from": alias_used.get("dst_unit"), "to": unit, "factor": f,
                    "price_before": round(p_before, 4), "price_after": round(price, 4),
                    "price_incl_before": i_before, "price_incl_after": incl}
            basis_note += "；别名[%s→%s]" % (name, alias_used["dst_name"])
            if f != 1.0:
                basis_note += "；单位换算 %s→%s ×%g" % (
                    alias_used.get("dst_unit"), unit, f)
        return {"price": round(price, 4), "price_incl_tax": round(incl, 4),
                "tax": r.get("tax"),
                "tax_rate": rate, "price_basis": price_basis, "basis_note": basis_note,
                "unit": unit,
                "info_unit": r.get("unit"),
                "alias": ({"from": name, "to": alias_used["dst_name"],
                           "dst_spec": alias_used.get("dst_spec"),
                           "basis": alias_used.get("basis"),
                           "evidence": alias_used.get("evidence"),
                           "kind": alias_used.get("kind")} if alias_used else None),
                "convert": conv,
                "city": r.get("city"),
                "city_parent": r.get("city_parent") if "city_parent" in self.cols else None,
                "unit_status": r.get("unit_status") if "unit_status" in self.cols else None,
                "price_scope": sc, "scope_note": scope_note,
                "unit_inferred": unit_inferred(r),
                "unit_src": r.get("unit_src") if "unit_src" in self.cols else None,
                "review_flag": r.get("review_flag") if "review_flag" in self.cols else None,
                "city_reliability": self.city_reliability(period)[0],
                "city_reliability_note": self.city_reliability(period)[1],
                "unverified_skipped": unverified_n,
                "period": period, "period_label": self.period_label(period),
                "publish_month": self.publish_month(period),
                "source_file": r.get("src_pdf") or r.get("issue"),
                # 来源行（可追溯）：任何一条命中必须能凭这一组值回到库内唯一一行
                "source_id": r.get("id"),
                "source_line": "id=%s｜期次=%s｜p%s｜seq=%s｜%s｜%s" % (
                    r.get("id"), r.get("issue"), r.get("page"), r.get("seq"),
                    r.get("city"), r.get("price_scope")),
                "issue": r.get("issue"), "page": r.get("page"),
                "matched_by": (fuzzy_note + how) if fuzzy_note else how, "row": r}

    def _meta_value_unused(self):
        pass

    def city_reliability(self, period):
        return city_reliability(period)

    def _period_pool(self, period, city, unscoped=False, require_verified=True,
                     allow_suspect=False):
        """按期次建候选池（每 (期次,城市,口径) 只建一次，含归一化键预计算）。

        返回 (city_rows, unverified_n)；city_rows 为 [(scope, row)]，row 带
        `_nk/_ns/_nu`（归一化名称/规格/单位）供 `_match_in_pool` 直接比较。
        **不再每次取价都全期重扫**：74 行材料 × 6,588 行池子等于 48 万次归一化。
        """
        key = (period, city, bool(unscoped), bool(require_verified), bool(allow_suspect))
        if key in self._pool_cache:
            return self._pool_cache[key]
        con = self._con()
        try:
            where = ["price is not null", "price>0"]
            args = []
            if self.flavor == "issue":
                iss = self._pmap[period]["issues"]
                where.append("issue in (%s)" % ",".join("?" * len(iss)))
                args += iss
            else:
                where.append("period=?")
                args.append(period)
            # 不按 level 过滤：level=0 的行（多为 UNVERIFIED）要能被识别成「单位待核实」
            if "usable" in self.cols:
                # 取价只认 usable=1。被剔除的行不是「脏数据」：REF_OTHER_TABLE 是同期引用占位
                # （将来可回填成有价，属「可追缺价」）、UNKNOWN 是城市未知、其余是解析规则剔除。
                # 这些行不进池，也不进覆盖率分母（分母是项目需计价材料行，不是池行数）。
                where.append("usable=1")
            if "match_suspect" in self.cols and not allow_suspect:
                where.append("(match_suspect is null or match_suspect<>1)")
            rows = [dict(r) for r in con.execute(
                "select * from %s where %s" % (TABLE, " and ".join(where)), args)]
        finally:
            con.close()
        if not rows:
            self._pool_cache[key] = (None, 0)
            return self._pool_cache[key]
        unverified_n = 0
        if require_verified and "unit_status" in self.cols:
            kept = []
            for r in rows:
                if self._unit_verified(r):
                    kept.append(r)
                else:
                    unverified_n += 1
            rows = kept
        city_rows = []
        n_bad_price = 0
        n_bad_unit = []
        for r in rows:
            if pure_price(r.get("price")) is None:
                n_bad_price += 1          # 价格格不是纯数字 → 无价，不进池
                continue
            if not unit_ok(r.get("unit")):
                # 单位空 / 单位不在白名单（如 `n²`）→ 当无价，不靠「价格看起来合理」去用
                n_bad_unit.append(str(r.get("unit") or ""))
                continue
            if unscoped:
                sc = "UNSCOPED"
            else:
                sc, _note = self._scope_of(r, city)
            if not sc:
                continue
            r["_nk"] = norm(r.get("name"))
            r["_ns"] = norm(r.get("spec"))
            r["_nu"] = norm(r.get("unit"))
            r["_nset"] = frozenset(r["_nk"])
            r["_fam"] = family_of(r.get("name"))
            r["_scope"] = sc
            city_rows.append((sc, r))
        self._pool_cache[key] = (city_rows, unverified_n)
        if n_bad_price:
            self.warnings.append(
                "%s 期有 %d 行价格格非纯数字（含中文/斜杠/区间），按无价剔除"
                % (period, n_bad_price))
        if n_bad_unit:
            from collections import Counter
            _c = Counter(n_bad_unit)
            self.warnings.append(
                "%s 期有 %d 行单位不可用（空 %d 行；非白名单写法 %s），按无价剔除"
                % (period, len(n_bad_unit), _c.get("", 0),
                   "、".join("%r×%d" % (k, v) for k, v in _c.items() if k)[:80]))
        return self._pool_cache[key]

    def _match_in_pool(self, pool, name, spec, unit, name_fuzzy=0.0):
        """在给定口径池里做名称/规格/单位匹配；返回 (cand, how, fuzzy_note, miss_reason)。

        候选池的行在 `_period_pool()` 建池时已预算好 `_nk/_ns/_nu`（归一化名称/规格/单位），
        这里只做字典比较；LCS 只在前三道过滤（城市/单位/名称桶）之后才调用。
        """
        cn, cs, cu = norm(name), norm(spec), norm(unit)
        cand = [r for r in pool if r.get("_nk") == cn]
        fuzzy_note = ""
        if not cand:
            # (综合) / (综合价) 是范围限定，不是异品目：剥掉再试一次同名精确
            cn2 = strip_comprehensive(cn)
            if cn2 != cn:
                cand = [r for r in pool if r.get("_nk") == cn2]
                if cand:
                    fuzzy_note = "综合价后缀剥离(%s→%s)；" % (cn, cn2)
        if not cand and name_fuzzy > 0:
            scored = []
            fam_q = family_of(name)
            for r in pool:
                if cu and r.get("_nu") and r.get("_nu") != cu:
                    continue
                # 族护栏：相似度路径同族才放行（跨族同物只能走别名表，带依据）
                fam_r = r.get("_fam")
                if fam_q and fam_r and fam_q != fam_r:
                    continue
                type(self).LCS_CALLS += 1
                sc = lcs_ratio(name, r.get("name"))
                if sc >= name_fuzzy:
                    scored.append((sc, r))
            if not scored:
                return [], None, "", "名称近似未达阈值"
            scored.sort(key=lambda x: -x[0])
            top = scored[0][0]
            # 相似度只作**发现**用，不作取价依据：低于严格阈值一律不认，
            # 要求人工在 `别名表.json` 登记（带依据+证据行）。0.60 这种宽容阈值
            # 放进来过「水泥 P.O42.5 → PO42.5(袋装)」（袋装/散装未分）。
            if top < FUZZY_MIN_PRICE:
                return [], None, "", ("名称近似 LCS=%.2f < %.2f，未达取价阈值"
                                      "（须人工登记别名）" % (top, FUZZY_MIN_PRICE))
            cand = [r for sc, r in scored if sc >= max(FUZZY_MIN_PRICE, top - 0.05)]
            fuzzy_note = "名称近似 LCS=%.2f；" % top
        if not cand:
            return [], None, "", "无同名材料"
        if cs:
            exact = [r for r in cand if r.get("_ns") == cs]
            if exact:
                cand, how = exact, "名称+规格精确"
            else:
                part = [r for r in cand if r.get("_ns") and
                        (cs in r["_ns"] or r["_ns"] in cs)]
                if part:
                    cand, how = part, "名称+规格包含"
                else:
                    tier = [r for r in cand
                            if r.get("_ns") in ("综合", "", "综合价", "不分规格")]
                    if tier and name_fuzzy > 0:
                        cand, how = tier, "名称+规格同档（信息价综合价）"
                    elif len(cand) == 1 and not cand[0].get("_ns"):
                        how = "名称精确（该期无规格）"
                    else:
                        return [], None, "", "规格不匹配"
        else:
            how = "名称精确"
        if cu:
            same = [r for r in cand if not r.get("_nu") or r.get("_nu") == cu]
            if same:
                cand = same
            else:
                return [], None, "", "计量单位不一致（不换算）"
        if len(cand) > 1:
            if len({str(r.get("price")) for r in cand}) > 1:
                return [], None, "", "同名同规格多条且价格不一致（不取中位）"
            cand = cand[:1]
        return cand, how, fuzzy_note, ""

    def candidates(self, period, name, city=None, limit=8, min_lcs=0.30):
        """候选检索：同期、VERIFIED、非 suspect、本设区市 + 全省；带 lcs 与规格。

        池子来自 `_period_pool()`（缓存），不再每次重查全期。
        """
        if not self.available or not period:
            return []
        unscoped = "city" not in self.cols
        city_rows, _n = self._period_pool(period, city, unscoped, True, False)
        if not city_rows:
            return []

        def cheap(a, bset):
            """字符集 Jaccard 粗筛分（O(n)，替代 DP 做预排序）。"""
            A = set(norm(a))
            return len(A & bset) / float(len(A | bset) or 1)

        rows = [r for _sc, r in city_rows]
        rows.sort(key=lambda r: -cheap(name, r.get("_nset") or frozenset()))
        rows = rows[:300]          # 只对最像的 300 条算 LCS，别对全期池子跑 DP

        out = []
        for r in rows:
            type(self).LCS_CALLS += 1
            out.append({
                "name": r.get("name"), "spec": r.get("spec"), "unit": r.get("unit"),
                "city": r.get("city"), "price": r.get("price"), "tax": r.get("tax"),
                "price_scope": r.get("_scope"),
                "scope_note": self._scope_of(r, city)[1] if "city" in self.cols else "",
                "unit_status": r.get("unit_status"),
                "issue": r.get("issue"), "page": r.get("page"),
                "lcs": lcs_ratio(name, r.get("name")),
            })
        out.sort(key=lambda x: (-x["lcs"], 0 if x["price_scope"].startswith("CITY_") else 1))
        return out[:limit]

    def status(self):
        st = {"库": self.path, "可用": self.available, "表": TABLE, "行数": self.n_rows,
              "列": self.cols, "库型": self.flavor}
        if self.available:
            ps = self.periods()
            st["期数"] = len(ps)
            st["区间"] = [ps[0], ps[-1]] if ps else None
            if "city" in self.cols:
                st["城市"] = self.cities()
        else:
            st["说明"] = "未找到含表 %s 的库（%s）" % (
                TABLE, "；".join(os.path.relpath(p, WS) for p in DB_CANDIDATES))
        return st


def _brief(rows, n=5):
    return [{"name": r.get("name"), "spec": r.get("spec"), "unit": r.get("unit"),
             "city": r.get("city"), "price": r.get("price"), "tax": r.get("tax")}
            for r in rows[:n]]


def _miss(reason, period=None, candidates=None, price_scope=None):
    return {"price": None, "reason": reason, "period": period, "price_scope": price_scope,
            "period_label": None, "candidates": candidates or []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--period")
    ap.add_argument("--name")
    ap.add_argument("--spec")
    ap.add_argument("--unit")
    ap.add_argument("--city")
    ap.add_argument("--price-basis", default="ex_tax", choices=["ex_tax", "incl_tax"])
    a = ap.parse_args()
    ip = InfoPrice(a.db)
    if a.status or not (a.period and a.name):
        print(json.dumps(ip.status(), ensure_ascii=False, indent=1))
        return 0
    r = ip.lookup(a.period, a.name, a.spec, a.unit, a.city, a.price_basis)
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    return 0 if r.get("price") else 1


if __name__ == "__main__":
    sys.exit(main())
