# -*- coding: utf-8 -*-
"""表-05 抬头 / 表尾**填数器**（唯一实现；禁止手抄、禁止自己拆项）。

背景（2026-11-16）：`caliber_profile.HEADER_LINES / FOOT_LINES` 里的 `{{占位}}`
一直没填，`write_table` 只能整行跳过不印，于是「出件尚未带抬头/表尾 9 条」长期挂成 WARN
（6 行抬头 + 表尾 3 句）。本模块把占位换成现值，取自下列**四个真实源**，一个都不新增：

  ① 期级      tools\\engine\\info_price.city_quarantine(period)
                  hard_error / period_rows / rows / pct
  ② 期级状态  out\\信息价\\城市列位校验.json  periods[period].status
  ③ 入库期数  out\\信息价\\info_price.sqlite  info_meta['<年>_intake']
  ④ 池级      city_quarantine(period).pool_rows / .pool_unusable
              ＋ 城市列位校验.json periods[period].pool_usable
  ⑤ 表尾 A–F  city_quarantine(period)['identity']['parts']（六项之和必须 == rows）
  ⑥ 工程相关  表-05 出件 json：城市 / 需计价行 / 已匹配行 / 行[].info_scope（分口径命中）
              / 未覆盖五档（含「单位跨量纲」「合计」）/ 单位推断.K

**取不到的槽一律记 missing（键 + 缺哪个源），不写 0、不猜、不印任何 `{{`。**

**范围规矩（2026-11-16 定，硬要求）：本模块输出的每一个数，都必须能回答“范围是什么”。**
一个数没有范围，它就不是证据。反例来自当天的九行回源核对：表尾打印「单位系推断 0 行」
（本表材料行范围）与数据侧「库算 309」（整期范围）并排出现却不标范围，两个数都对、并排放就是错。
因此第三句固定写成「本表材料行中单位系推断 K 行；期级推断 J 行（整期口径：全期全城市，
与本表材料行数不可比）」——两个范围写在同一个句子里，删掉任何一个都是在制造下一次混用。
新增槽时同样适用：槽名或所在句子里必须能看出它是哪一层的数。
口径线（沿用既有定案，不在本文件另立）：
  · 匹配率以市本级 A10 为唯一口径；全省参考单列、不加总（a/b/c 三行并列，c 不替代 a）。
  · 五档合计 S = Σ(未覆盖五档 除「合计」桶)；未覆盖 W = S − 跨量纲 X。
  · 隔离占比 M = 隔离行 ÷ 期行数（派生），不沿用任何早于 11-16 的占比。

用法：
  python tools\\reports\\fill_t05_header.py --selftest         # 判据自测（0/1/2）
  python tools\\reports\\fill_t05_header.py --period 2021-06 --out-json <出件 json>
  from fill_t05_header import fill, fill_for_caliber
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))

DEFAULT_PERIOD = "2021-06"
CITY_JSON = os.path.join(WS, "out", "信息价", "城市列位校验.json")

# 槽 → 所属源（缺源说明里必须写出来，读者才知道去哪补）
SRC = {
    "状态": "城市列位校验.json periods[期次].status",
    "硬错误A1": "IP.city_quarantine.hard_error",
    "期行数N1": "IP.city_quarantine.period_rows",
    "硬错误率R": "派生 hard_error ÷ period_rows",
    "隔离行N": "IP.city_quarantine.rows",
    "隔离占比M": "派生 rows ÷ period_rows",
    "入库期数I": "info_meta['<年>_intake']",
    "入库月份": "info_meta['<年>_intake']",
    "入库年": "期次前 4 位",
    "城市": "表-05 出件 json 城市",
    "池行数P": "IP.city_quarantine.pool_rows",
    "可用Q": "城市列位校验.json periods[期次].pool_usable",
    "不可用U": "IP.city_quarantine.pool_unusable",
    "命中市本级H1": "出件 json 行[].info_scope 分口径命中数",
    "命中全省H2": "出件 json 行[].info_scope 分口径命中数",
    "命中合计H": "出件 json 已匹配行",
    "市本级X": "出件 json 行[].info_scope 分口径命中数",
    "全省Y": "出件 json 行[].info_scope 分口径命中数",
    "合计Z": "出件 json 已匹配行",
    "a": "派生 H1 ÷ D",
    "b": "派生 H2 ÷ D",
    "c": "派生 H ÷ D",
    "条目总数D": "出件 json 需计价行",
    "未覆盖W": "出件 json 未覆盖五档（S − X）",
    "跨量纲X": "出件 json 未覆盖五档（单位跨量纲）",
    "五档合计S": "出件 json 未覆盖五档（Σ 除合计桶）",
    "A": "IP.city_quarantine.identity.parts.hard_error",
    "B": "IP.city_quarantine.identity.parts.unit_missing",
    "C": "IP.city_quarantine.identity.parts.unit_wrong",
    "D": "IP.city_quarantine.identity.parts.seq_shift",
    "E": "IP.city_quarantine.identity.parts.city_unknown",
    "F": "IP.city_quarantine.identity.parts.non_material",
    "推断期级J": "IP.city_quarantine.inferred（整期口径，非本表材料行）",
    "K": "出件 json 单位推断.K",
}
_PARTS_MAP = {"A": "hard_error", "B": "unit_missing", "C": "unit_wrong",
              "D": "seq_shift", "E": "city_unknown", "F": "non_material"}
# 计数字段一律带千分位（与事实表写法一致：245/6,588，不写 6588）
NUMS = {"硬错误A1", "期行数N1", "隔离行N", "池行数P", "可用Q", "不可用U",
        "命中市本级H1", "命中全省H2", "命中合计H", "市本级X", "全省Y", "合计Z",
        "条目总数D", "未覆盖W", "跨量纲X", "五档合计S", "A", "B", "C", "D", "E", "F",
        "K", "推断期级J"}


class Missing(Exception):
    """槽取不到。消息里必须写清缺什么，不许只写「无数据」。"""


def _pct(num, den, nd=3):
    if num is None or den in (None, 0):
        raise Missing("分母为 %r（num=%r），比例不可派" % (den, num))
    q = (Decimal(str(num)) / Decimal(str(den)) * 100).quantize(
        Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    return "%s" % q


def _quarantine(period):
    try:
        import info_price as IP
    except Exception as e:                                        # noqa: BLE001
        raise Missing("info_price 导入失败：%s" % e)
    try:
        q = IP.city_quarantine(period)
    except Exception as e:                                        # noqa: BLE001
        raise Missing("city_quarantine(%s) 抛错：%s" % (period, e))
    if not q:
        # 空字典不抛错，是最容易被当成「没数据」的一种沉默缺源
        raise Missing("city_quarantine(%s) 返回空（该期次未登记）" % period)
    return q


def _city_json(period):
    if not os.path.exists(CITY_JSON):
        raise Missing("城市列位校验.json 不存在：%s" % CITY_JSON)
    d = json.load(open(CITY_JSON, encoding="utf-8"))
    p = (d.get("periods") or {}).get(period)
    if not isinstance(p, dict):
        raise Missing("城市列位校验.json 无 periods[%s]（该期未登记）" % period)
    return p


def _intake(year):
    """info_meta 原文：2021 年信息价入库 8/12 期（04, 05, …）；… 交解析，不自建常量。"""
    try:
        import info_price as IP
        db = IP.find_db()
        con = sqlite3.connect("file:%s?mode=ro" % str(db).replace("\\", "/"), uri=True)
        row = con.execute("select value from info_meta where key=?",
                          ("%s_intake" % year,)).fetchone()
        con.close()
    except Exception as e:                                        # noqa: BLE001
        raise Missing("info_meta['%s_intake'] 读取失败：%s" % (year, e))
    if not row:
        raise Missing("info_meta 无 '%s_intake' 键" % year)
    m = re.search(r"入库\s*(\d+)/(\d+)\s*期[（(]([^）)]+)[）)]", row[0] or "")
    if not m:
        raise Missing("info_meta['%s_intake'] 原文不可解析：%r" % (year, (row[0] or "")[:60]))
    months = re.sub(r"[^0-9,]", "", m.group(3)).strip(",")
    return m.group(1), m.group(2), months


def _from_json(js):
    """出件 json → 工程相关槽。缺字段即缺源，不用 0 顶。"""
    out = {}
    for k, src in (("城市", "城市"), ("条目总数D", "需计价行"), ("命中合计H", "已匹配行")):
        v = js.get(src)
        if v not in (None, ""):
            out[k] = str(v)
    rows = js.get("行") or []
    hit = [r for r in rows if str(r.get("status") or "").startswith("可算")]
    if rows and hit:
        h1 = len([r for r in hit if str(r.get("info_scope") or "").startswith("CITY_")])
        out["命中市本级H1"] = out["市本级X"] = str(h1)
        out["命中全省H2"] = out["全省Y"] = str(len(hit) - h1)
        out["合计Z"] = str(len(hit))
    bk = [b for b in (js.get("未覆盖五档") or []) if str(b.get("原档") or "") != "合计"]
    if bk:
        s = sum(int(b.get("条数") or 0) for b in bk)
        x = sum(int(b.get("条数") or 0) for b in bk if str(b.get("原档")) == "单位跨量纲")
        out["五档合计S"] = str(s)
        out["跨量纲X"] = str(x)
        out["未覆盖W"] = str(s - x)
    k = (js.get("单位推断") or {}).get("K")
    if k is not None:
        out["K"] = str(k)
    return out


def _derive(raw, js_slots):
    """派生槽（比例三行 + 两条闭合关系）。派生失败 = 缺源，不是 0。"""
    d = dict(raw)
    for k, (n, den) in (("a", ("命中市本级H1", "条目总数D")),
                        ("b", ("命中全省H2", "条目总数D")),
                        ("c", ("命中合计H", "条目总数D"))):
        if n in d and den in d:
            d[k] = _pct(d[n], d[den], 3)
    return d


def _check_identity(q, slots):
    """六项闭合是口径线：parts 之和必须等于隔离行数，不等就整块表尾不出数。"""
    parts = ((q.get("identity") or {}).get("parts") or {})
    v = {}
    for k, f in _PARTS_MAP.items():
        if parts.get(f) is None:
            raise Missing("identity.parts 缺 %s（%s）" % (f, SRC[k]))
        v[k] = str(parts[f])
    rows = q.get("rows")
    s = sum(int(v[k]) for k in _PARTS_MAP)
    if rows is None or s != int(rows):
        raise Missing("identity.parts 六项之和 %d ≠ 隔离行 %r（六项不得拆开印）" % (s, rows))
    return v


def fill(period=None, out_json=None, cal="2013"):
    """返回 Fill：lines（可印的已填行）/ missing（键→原因）/ provenance（来源行）。"""
    period = period or DEFAULT_PERIOD
    slots, missing, prov = {}, {}, []
    q = None
    try:
        q = _quarantine(period)
        for k, src in (("硬错误A1", "hard_error"), ("期行数N1", "period_rows"),
                       ("隔离行N", "rows"), ("池行数P", "pool_rows"),
                       ("不可用U", "pool_unusable"), ("推断期级J", "inferred")):
            if q.get(src) is not None:
                slots[k] = str(q[src])
        if q.get("hard_error") is not None and q.get("period_rows"):
            slots["硬错误率R"] = _pct(q["hard_error"], q["period_rows"], 3) + "%"
        if q.get("rows") is not None and q.get("period_rows"):
            slots["隔离占比M"] = _pct(q["rows"], q["period_rows"], 2)
        prov.append("期级＝IP.city_quarantine(%s)［硬错误 %s / 期行数 %s / 隔离 %s］"
                    % (period, slots.get("硬错误A1"), slots.get("期行数N1"),
                       slots.get("隔离行N")))
    except Missing as e:
        for k in ("硬错误A1", "期行数N1", "硬错误率R", "隔离行N", "隔离占比M",
                  "池行数P", "不可用U"):
            missing[k] = str(e)
    try:
        cj = _city_json(period)
        if cj.get("status") is not None:
            slots["状态"] = str(cj["status"])
            prov.append("期级状态＝城市列位校验.json periods[%s].status" % period)
        if cj.get("pool_usable") is not None:
            slots["可用Q"] = str(cj["pool_usable"])
    except Missing as e:
        missing["状态"] = missing["可用Q"] = str(e)
    try:
        i, n, months = _intake(period[:4])
        slots["入库期数I"], slots["入库月份"] = i, months
        slots["入库年"] = period[:4]
        prov.append("入库期数＝info_meta['%s_intake']（%s/%s 期：%s）"
                    % (period[:4], i, n, months))
    except Missing as e:
        missing["入库期数I"] = missing["入库月份"] = missing["入库年"] = str(e)
    try:
        if q is not None:
            slots.update(_check_identity(q, slots))
    except Missing as e:
        for k in _PARTS_MAP:
            missing[k] = str(e)

    js_slots = {}
    if out_json:
        try:
            js = json.load(open(out_json, encoding="utf-8"))
            js_slots = _from_json(js)
            prov.append("工程槽＝出件 json %s（需计价行 %s / 已匹配 %s）"
                        % (os.path.relpath(out_json, WS), js_slots.get("条目总数D"),
                           js_slots.get("命中合计H")))
        except Exception as e:                                    # noqa: BLE001
            for k in ("城市", "条目总数D", "命中合计H", "命中市本级H1", "命中全省H2",
                      "市本级X", "全省Y", "合计Z", "未覆盖W", "跨量纲X", "五档合计S", "K"):
                missing[k] = "出件 json 读取失败：%s" % e
    slots.update(js_slots)

    derive = _derive(slots, js_slots)
    for k in ("a", "b", "c"):
        if k in derive:
            slots[k] = derive[k]

    # 计数字段统一千分位——台账写 6,588，件里也必须是 6,588（同一数不留两种写法）
    for k in list(slots):
        if k in NUMS and re.fullmatch(r"\d+", str(slots[k])):
            slots[k] = "{:,}".format(int(slots[k]))

    # 哪些槽仍缺（派生行要先判依赖）
    for k in SRC:
        if k in slots:
            continue
        if k in ("a", "b", "c"):
            need = {"a": ("命中市本级H1", "条目总数D"), "b": ("命中全省H2", "条目总数D"),
                    "c": ("命中合计H", "条目总数D")}[k]
            lack = [x for x in need if x not in slots]
            missing.setdefault(k, "派生缺 %s" % "、".join("槽「%s」" % x for x in lack))
            continue
        if k not in missing:
            missing[k] = "无源·缺 %s" % SRC[k]

    hl_out, fl_out, used = [], [], set()
    _hl, _fl = _templates(cal)
    for tpl, bucket in [(t, hl_out) for t in _hl] + [(t, fl_out) for t in _fl]:
        need = re.findall(r"\{\{([^}]+)\}\}", tpl)
        if any(k not in slots for k in need):
            continue
        line = tpl
        for k in need:
            line = line.replace("{{%s}}" % k, slots[k])
        if "{{" in line:                    # 兜底：宁可少一行，也不印字面占位
            continue
        bucket.append(line)
        used.update(need)
    lines = hl_out + fl_out
    return Fill(period=period, cal=cal, lines=lines, slots=slots,
                missing=missing, used=used, provenance=prov, out_json=out_json,
                hl=hl_out, fl=fl_out)


class Fill:
    def __init__(self, period, cal, lines, slots, missing, used, provenance, out_json,
                 hl=None, fl=None):
        self.period, self.cal = period, cal
        self.lines, self.slots, self.missing = lines, slots, missing
        self.used, self.provenance, self.out_json = used, provenance, out_json
        self._hl, self._fl = list(hl or []), list(fl or [])

    # ---- 抬头 / 表尾分开交付（同一套槽，两个模板常量）
    @property
    def header_lines(self):
        return list(self._hl)

    @property
    def foot_lines(self):
        return list(self._fl)

    def note_lines(self):
        """缺源说明 + 填数来源。**这是件内可读的结论**，不是内部日志。

        写法：先把「哪些槽没数」按槽名列全，再把「缺的是哪个源」去重后列全；
        派生槽（a/b/c、未覆盖W）不单独列源——它的源就是它依赖的那两个槽，重复列会把
        一行话说成三行，读者反而看不出真正缺的是哪一样东西。
        """
        out = []
        _hl, _fl = _templates(self.cal)
        _joined = "".join(_hl + _fl)
        miss = [k for k in self.missing if "{{%s}}" % k in _joined]
        if miss:
            srcs, seen = [], set()
            for k in miss:
                r = self.missing[k]
                if r.startswith("派生缺"):
                    continue
                src = r[len("无源·缺 "):] if r.startswith("无源·缺 ") else r
                if src not in seen:
                    seen.add(src)
                    srcs.append(src)
            out.append("抬头·填数缺源 %d 槽（不印该行、不写 0）：%s。缺的源：%s。"
                       % (len(miss), "、".join(miss),
                          "｜".join(srcs) if srcs else "派生槽依赖"))
        if self.provenance:
            out.append("填数来源（期次 %s）：%s。期级/池级是信息价库的期次状态，"
                       "与本表具体材料行无对应关系；本表材料行的取价只看「②匹配率」三行。"
                       % (self.period, "｜".join(self.provenance)))
        else:
            out.append("填数来源（期次 %s）：无一行可取到源。" % self.period)
        return out


def _templates(cal):
    import caliber_profile as CP
    hl = list((CP.HEADER_LINES.get(cal) or {}).get("表-05") or [])
    fl = list((CP.FOOT_LINES.get(cal) or {}).get("表-05") or [])
    return hl, fl


def fill_for_caliber(cal, key="表-05"):
    """出件路径入口：期次/出件 json 由环境变量或 caliber_profile 给。"""
    import caliber_profile as CP
    period = os.environ.get("JXJIA_T05_PERIOD") or getattr(CP, "T05_PERIOD", DEFAULT_PERIOD)
    oj = os.environ.get("JXJIA_T05_OUT_JSON") or None
    return fill(period=period, out_json=oj, cal=cal)


# ------------------------------------------------------------------ 自测
def _selftest():
    ok = bad = 0

    def chk(name, cond, detail=""):
        nonlocal ok, bad
        if cond:
            ok += 1
            print("  PASS %-56s" % name)
        else:
            bad += 1
            print("  FAIL %-56s %s" % (name, detail))

    print("① 期级/池级/表尾六项：无出件 json 也能填")
    f = fill(period="2021-06", out_json=None, cal="2013")
    chk("期级行已填（含硬错误率与隔离占比）",
        any("硬错误率" in x and "{{" not in x for x in f.lines),
        [x[:40] for x in f.lines])
    chk("隔离占比 M 派生正确（679/6588=10.31%）",
        f.slots.get("隔离占比M") == "10.31", f.slots.get("隔离占比M"))
    chk("硬错误率 R 三位（245/6588=3.719%）",
        f.slots.get("硬错误率R") == "3.719%", f.slots.get("硬错误率R"))
    chk("入库期数 8 期与月份取自 info_meta",
        f.slots.get("入库期数I") == "8" and
        f.slots.get("入库月份") == "04,05,06,07,08,09,10,12",
        (f.slots.get("入库期数I"), f.slots.get("入库月份")))
    chk("表尾 A–F 六项齐且六项之和 = 隔离行 679",
        all(k in f.slots for k in _PARTS_MAP) and
        sum(int(str(f.slots[k]).replace(",", "")) for k in _PARTS_MAP) == 679,
        {k: f.slots.get(k) for k in _PARTS_MAP})
    chk("无出件 json 时匹配率四行与 K 记缺源（不是 0）",
        "条目总数D" in f.missing and "K" in f.missing and
        all(x not in f.slots for x in ("条目总数D", "K")))
    chk("件内不出现字面占位",
        all("{{" not in x for x in f.lines + f.note_lines()))
    chk("缺源说明逐槽写出「缺什么」而不是「无数据」",
        any("槽" in x and "出件 json" in x for x in f.note_lines()),
        f.note_lines()[:1])

    print("② 有出件 json（合盛路）：四行匹配率与 K 全填，a/b/c 与 D/H 闭合")
    p = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "out",
                     "表-05_主要材料及价差_合盛路.json")
    if os.path.exists(p):
        g = fill(period="2021-06", out_json=p, cal="2013")
        chk("条目总数 D=74 / 命中合计 H=11",
            (g.slots.get("条目总数D"), g.slots.get("命中合计H")) == ("74", "11"),
            (g.slots.get("条目总数D"), g.slots.get("命中合计H")))
        chk("分口径命中 H1+H2 = H（10+1=11）",
            int(str(g.slots.get("命中市本级H1")).replace(",", "")) +
            int(str(g.slots.get("命中全省H2")).replace(",", "")) == 11,
            (g.slots.get("命中市本级H1"), g.slots.get("命中全省H2")))
        chk("a=13.514 b=1.351 c=14.865（模板自带 %，槽值不带；与事实表三行一致）",
            (g.slots.get("a"), g.slots.get("b"), g.slots.get("c")) ==
            ("13.514", "1.351", "14.865"),
            (g.slots.get("a"), g.slots.get("b"), g.slots.get("c")))
        chk("五档 S=63 = W 58 + X 5",
            (g.slots.get("五档合计S"), g.slots.get("未覆盖W"), g.slots.get("跨量纲X"))
            == ("63", "58", "5"),
            (g.slots.get("五档合计S"), g.slots.get("未覆盖W"), g.slots.get("跨量纲X")))
        chk("K 取作出件 json 单位推断.K", g.slots.get("K") == "0", g.slots.get("K"))
        chk("抬头 6 行 + 表尾 3 句全填齐（无一行因缺源被跳过）",
            len(g.header_lines) == 6 and len(g.foot_lines) == 3,
            (len(g.header_lines), len(g.foot_lines)))
        _third = [x for x in g.foot_lines if "单位系推断" in x]
        chk("第三句同一句里写两个范围（本表材料行 K / 整期 J）",
            bool(_third) and all(w in _third[0] for w in
                                 ("本表材料行中", "期级推断", "不可比")),
            _third[:1])
        chk("期级推断取引擎 inferred（309，整期口径）",
            str(g.slots.get("推断期级J")).replace(",", "") == "309",
            g.slots.get("推断期级J"))
        chk("2024 口径抬头每行带〔2024 待核实〕",
            all("〔2024 待核实〕" in x
                for x in fill(period="2021-06", out_json=p, cal="2024").lines))
    else:
        chk("合盛路出件 json 存在", False, p)

    print("③ 期次不存在：带槽的行整块缺源，不抛栈、不写 0")
    h = fill(period="1999-01", out_json=None, cal="2013")
    chk("期级与池级全部记缺源", "硬错误A1" in h.missing and "池行数P" in h.missing)
    chk("带槽的行一行都不印（不出 0、不出空）",
        not any(("硬错误率" in x or "池级" in x or "匹配率" in x) for x in h.lines),
        h.lines)
    chk("无槽的固定句仍印（它不含任何数值，缺源不影响它）",
        any("基期价差" in x for x in h.lines), h.lines)
    chk("缺源说明仍可读", bool(h.note_lines()))

    print()
    print("FILL_T05_SELFTEST=%s pass=%d fail=%d" % ("PASS" if not bad else "FAIL", ok, bad))
    return 0 if not bad else 1


def main(argv):
    if "--selftest" in argv:
        return _selftest()
    period, oj, cal = DEFAULT_PERIOD, None, "2013"
    for i, a in enumerate(argv):
        if a == "--period" and i + 1 < len(argv):
            period = argv[i + 1]
        elif a == "--out-json" and i + 1 < len(argv):
            oj = argv[i + 1]
        elif a == "--cal" and i + 1 < len(argv):
            cal = argv[i + 1]
    f = fill(period=period, out_json=oj, cal=cal)
    for x in f.header_lines:
        print("抬头 " + x)
    for x in f.foot_lines:
        print("表尾 " + x)
    for x in f.note_lines():
        print("说明 " + x)
    if not f.lines:
        print("（无可印行：全部缺源，见上方说明）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
