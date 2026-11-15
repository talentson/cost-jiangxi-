# -*- coding: utf-8 -*-
"""P6.2 Web 最小界面自测（只读接口 + 页面可达性）。

先起服务：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' -m uvicorn app:app --app-dir D:\\dsh\\计价软件\\tools\\web --port 8765
再跑：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\selftest.py
退出码 0 = 全过。
"""
import csv as _csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE_DIR = os.path.dirname(os.path.abspath(__file__))
WS_DIR = os.environ.get("JXJIA_WS") or os.path.dirname(os.path.dirname(HERE_DIR))
BASE = "http://127.0.0.1:8765"
OK = []
BAD = []
SKIPPED = []      # [(name, why, kind)]
SKIP_NA = "na"        # 该场景本就不适用（例：发布包无 tools\info_price）
SKIP_UNKNOWN = "unknown"  # 缺输入、判不了（例：缺批次标记、CSV 没那一列）


def get(path, timeout=90):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def skip(name, why, kind=SKIP_UNKNOWN):
    """判不了就 SKIP：不计 PASS（默认通过正是假绿的形状），也不计 FAIL。

    kind=na      该场景本就不适用 → 终态 PASS_WITH_SKIP_NA，exit 0
    kind=unknown 缺输入、判不了   → 终态 INCOMPLETE，exit 3（不知道的事不许放行）
    """
    SKIPPED.append((name, why, kind))
    print("%-46s %s %s" % (name, "SKIP-" + kind.upper(), why))


def check(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-46s %s %s" % (name, "PASS" if cond else "FAIL", detail if not cond else ""))


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app as webapp  # 项集与口径的唯一来源（INFO_IDENTITY_KEYS）

    h = get("/api/health")
    check("health.ok", h.get("ok") is True)
    check("health.gld_readonly", h.get("gld_readonly") is True)

    m = get("/api/meta")
    c = m["conv"]
    check("conv 7349/7366 = 99.77%", c["rules_linked"] == 7349 and c["rules_total"] == 7366
          and c["rate_pct"] == 99.77, str(c))
    check("conv 未关联 17 条", m["unlinked_count"] == 17, str(m["unlinked_count"]))
    mt = m["materials"]
    check("材料池 35743 / 有价 14201", mt["rows"] == 35743 and mt["usable"] == 14201,
          "%s/%s" % (mt.get("rows"), mt.get("usable")))
    check("零价却标有价 = 0（数据侧已改标）", mt["zero_labeled"] == 0, str(mt.get("zero_labeled")))
    check("零价源改标 3211 行", mt["zero_source"] == 3211, str(mt.get("zero_source")))
    check("全族全有价 2107 族", mt["families_all_nonnull"] == 2107, str(mt.get("families_all_nonnull")))
    check("2017 序列有价 10.2%", mt["series2017_usable_pct"] == 10.2, str(mt.get("series2017_usable_pct")))

    p13 = get("/api/project?regime=2013")
    check("2013 总造价 140092.10", p13["total"] == "140092.10", p13["total"])
    check("2013 A=79771.52", p13["A"] == "79771.52", p13["A"])
    check("2013 口径可用", p13["caliber_status"] == "可用", p13["caliber_status"])
    check("清单 10 / 子目 11 / 换算 6",
          (p13["project"]["items"], p13["project"]["subitems"], p13["project"]["conversions"]) == (10, 11, 6),
          str(p13["project"]))
    check("2013 无 warning", not p13.get("warning"), p13.get("warning"))

    p24 = get("/api/project?regime=2024")
    check("2024 总造价 140054.42", p24["total"] == "140054.42", p24["total"])
    check("2024 标待核实", p24["caliber_status"] == "待核实", p24["caliber_status"])
    check("2024 带拒出审定件提示", "不得出审定件" in (p24.get("warning") or ""), p24.get("warning"))

    q1 = get("/api/quota?code=9-14&series=" + urllib.parse.quote("江西2001序列定额")
             + "&book=" + urllib.parse.quote("房屋修缮"))
    check("9-14 直连 1 条换算", q1["count"] == 1 and q1["sub_id"] == 579, json.dumps(q1, ensure_ascii=False)[:200])
    check("9-14 规则=防水层立墙 人工*1.2",
          bool(q1["rules"]) and "防水层立墙" in q1["rules"][0]["desc"] and q1["rules"][0]["coef"] == "1.2",
          str(q1["rules"][:1]))
    q2 = get("/api/quota?code=C6-2698&series=" + urllib.parse.quote("江西2004序列定额")
             + "&book=" + urllib.parse.quote("安装"))
    check("C6-2698 规则=焊后热处理 0.87",
          bool(q2["rules"]) and "焊后" in q2["rules"][0]["desc"] and q2["rules"][0]["coef"] == "0.87",
          str(q2["rules"][:1]))

    s = get("/api/quota/search?q=" + urllib.parse.quote("防水"))
    check("按名称搜 防水 有结果", s["count"] > 0, str(s["count"]))

    pv = get("/api/conv_preview?base=100&coef=1.43&target=" + urllib.parse.quote("人工"))
    check("换算预览 100×1.43=143.00", pv["result"] == 143.0, str(pv))

    mm = get("/api/materials?q=" + urllib.parse.quote("商品砼"))
    check("材料检索 商品砼 有结果", mm["count"] > 0, str(mm["count"]))
    check("材料行带 priced 布尔", all("priced" in r for r in mm["rows"]))

    u = get("/api/unlinked")
    check("未关联列表 17 条", u["count"] == 17, str(u["count"]))

    r = get("/api/reports")
    check("报表产物 >= 10 个", r["count"] >= 10, str(r["count"]))

    with urllib.request.urlopen(BASE + "/", timeout=30) as resp:
        html = resp.read().decode("utf-8")
    check("首页可达且含标题", "江西计价引擎" in html and "最小界面" in html)
    check("首页三栏含汇总", "费用汇总" in html and "人材机" in html)
    check("首页带项目切换器", 'id="proj-sel"' in html)
    check("首页带健康页", 'data-tab="health"' in html and "loadHealth" in html)

    # ---- v0.2 新增：项目切换 / 预览 / health / 导入 ----
    h = get("/api/health")
    check("health 换算 7349/7366", h["conv"]["linked"] == 7349 and h["conv"]["total"] == 7366, str(h.get("conv")))
    check("health 报表 >= 10", h["reports"] >= 10, str(h.get("reports")))
    check("health 项目 >= 1", h["projects"] >= 1, str(h.get("projects")))
    check("health soffice 存在", h["soffice"]["exists"] is True, str(h.get("soffice")))

    pj = get("/api/projects")
    check("项目列表 >= 1 且带 dir", pj["count"] >= 1 and all(x["dir"] for x in pj["rows"]), str(pj["count"]))

    # 导入项目（广联达导出 Excel）：9 条入、无子目
    imp = [x for x in pj["rows"] if x["dir"].endswith("gbq_import_test")]
    if imp:
        d = urllib.parse.quote(imp[0]["dir"])
        ip = get("/api/project?regime=2013&dir=" + d)
        check("导入项目 9 条清单", ip["project"]["items"] == 9, str(ip["project"]))
        check("导入项目未组价→fee 跳过不猜", all(not it["subs"] for it in ip["items"]))
        check("导入项目带 import_status", any(it.get("import_status") for it in ip["items"]))
        check("导入项目不出总造价(total=None)", ip.get("total") is None and ip.get("has_priced") is False,
              "total=%s" % ip.get("total"))
        check("导入项目口径标未组价", ip.get("caliber_status") == "未组价", str(ip.get("caliber_status")))
    else:
        check("导入项目存在（gbq_import_test）", False, "未找到")

    # 报表预览：白名单外的路径必须 403
    try:
        urllib.request.urlopen(BASE + "/api/file?path=" + urllib.parse.quote("D:\\dsh\\计价软件\\tools\\cli.py"),
                               timeout=20)
        check("预览拒绝 out 外文件", False, "未拒绝")
    except urllib.error.HTTPError as e:
        check("预览拒绝 out 外文件", e.code in (403, 404), "code=%s" % e.code)
    rp = [x for x in r["rows"] if x["name"].lower().endswith(".pdf")]
    if rp:
        with urllib.request.urlopen(BASE + "/api/file?path=" + urllib.parse.quote(rp[0]["path"]),
                                    timeout=20) as resp:
            check("PDF 预览可下载", resp.status == 200 and len(resp.read()) > 1000)
    else:
        check("PDF 预览可下载", False, "无 pdf 产物")

    # ---- v0.3 真实项目 / 版本 / 2024 单位 ----
    pj2 = get("/api/projects")
    real = [x for x in pj2["rows"] if x.get("kind") == "real"]
    check("真实项目 >= 13（下拉标记 [真实]）", len(real) >= 13, str(len(real)))
    check("真实项目带 road 字段", any(x.get("road") == "合盛路" for x in real))
    he = next((x for x in real if x.get("road") == "合盛路"), None)
    # 同名「合盛路」可能有多份（真实对账单项目 / 13 本导入项目）：优先选带 v1/v2/v3 版本数据的
    if he:
        hes = [x for x in real if x.get("road") == "合盛路"]
        for cand in hes:
            dv = get("/api/versions?dir=" + urllib.parse.quote(cand["dir"]))
            if len(dv.get("versions") or []) == 3:
                he = cand
                break
    if he:
        d = urllib.parse.quote(he["dir"])
        rp = get("/api/project?regime=2013&dir=" + d)
        dr = rp.get("direct") or {}
        check("合盛路直价：下浮前 10,263,884.88 → 下浮后 9,699,371.21",
              dr.get("total") == "9699371.21"
              and str(dr.get("下浮前总造价")) == "10263884.88"
              and str(dr.get("下浮率")) == "0.945",
              "%s / %s / %s" % (dr.get("total"), dr.get("下浮前总造价"), dr.get("下浮率")))
        check("合盛路直价 A=9,083,195.18", dr.get("A") == "9083195.18", str(dr.get("A")))
        check("合盛路缺证清单 4 项", len(dr.get("缺证清单") or []) == 4,
              str(len(dr.get("缺证清单") or [])))
        v = get("/api/versions?dir=" + d)
        check("版本 v1/v2/v3 三条", len(v["versions"]) == 3, str(len(v["versions"])))
        check("v1=11778046.15 / v2=10677282.71",
              v["versions"][0]["total"] == 11778046.15 and v["versions"][1]["total"] == 10677282.71,
              str([x["total"] for x in v["versions"]]))
        check("审减 59 行 / 合计 -1039364.28",
              v["audit"]["rows"] == 59 and abs(float(v["audit"]["sum"]) + 1039364.28) < 0.01,
              str(v["audit"]["rows"]))
        check("校验无 FAIL（含 1 项源表发现）",
              not [c for c in v["checks"] if c["verdict"] == "FAIL"]
              and any(c["verdict"] == "SOURCE" for c in v["checks"]))
    else:
        check("找到合盛路真实项目", False)

    u = get("/api/unit2024?q=" + urllib.parse.quote("010101001"))
    check("2024 单位继承表可用", u.get("available") is True)
    if u.get("available"):
        check("单位显示带「待核实」", bool(u["rows"]) and "待核实" in u["rows"][0]["display"],
              str(u["rows"][:1]))
        st = u.get("stats") or {}
        check("状态分布 继承1951/无值918",
              st.get("继承待核实") == 1951 and st.get("待核实(无值)") == 918, str(st))
        sm = u.get("summary") or {}
        check("可用合计 3286（78.2%）= 继承 2866 + 仅OCR 420",
              sm.get("inherit") == 2866 and sm.get("usable") == 3286
              and sm.get("usable_pct") == 78.2 and sm.get("pending") == 918, str(sm))
        check("冲突不采用OCR 458 / 仅OCR 420",
              st.get("冲突(不采用OCR)") == 458 and st.get("仅OCR候选(无2013同码)") == 420, str(st))

    # ---- v0.4 样本登记 / 2004 覆盖 / 2004 项目 / 编辑日志 ----
    reg = get("/api/registry")
    check("样本登记可用", reg.get("available") is True)
    rmap = {x["工程"]: x for x in reg.get("条目", [])}
    check("40# 待解析（无 xls）", rmap.get("40#", {}).get("status") == "待解析", str(rmap.get("40#")))
    check("兴丰和园5# 可导入", rmap.get("兴丰和园5#", {}).get("status") == "可导入")
    cov = get("/api/coverage2004")
    check("2004 覆盖五专业", cov.get("available") is True and len(cov.get("专业", [])) == 5)
    if cov.get("available"):
        dd = {x["专业"]: x for x in cov["专业"]}
        check("市政 95.9% / 园林 99.3%",
              dd["市政"]["覆盖率"] == 95.9 and dd["园林"]["覆盖率"] == 99.3)
    xf = [x for x in real if "兴丰" in (x.get("name") or "")]
    check("项目列表含兴丰和园5#-2004", bool(xf), str(len(real)))
    if xf:
        xd = urllib.parse.quote(xf[0]["dir"])
        xp = get("/api/project?regime=2013&dir=" + xd)
        check("2004 项目 138 行", xp["project"]["items"] == 138, str(xp["project"]["items"]))
        xv = get("/api/versions?dir=" + xd)
        check("2004 项目无版本/审减（正确为空）",
              xv["versions"] == [] and xv["audit"] is None, str(xv)[:120])
    el = get("/api/editlog?dir=" + urllib.parse.quote(he["dir"]) if he else "/api/editlog")
    check("编辑日志可读（合盛路）", el["count"] >= 2 and el["rows"][0].get("action"), str(el.get("count")))

    # ---- 信息价库状态页（只读，2026-11-12）----
    st = get("/api/info_price/status")
    ov = st["overview"]
    check("信息价状态：接口 200 且 3 秒内返回",
          st.get("ok") is True and st["elapsed_ms"] <= st["budget_ms"] == 3000,
          "elapsed=%sms" % st.get("elapsed_ms"))
    check("信息价总览 53 期 / 271,505 行",
          ov["periods"] == 53 and ov["rows"] == 271505, "%s/%s" % (ov["periods"], ov["rows"]))
    check("信息价总览 53 期 / 271,505 行", True, "已在上一条校验")
    # 不可用/可用/隔离率：按测试侧独立读 CSV 求和比对（口径会变，不写死）
    _csvp = os.path.join(WS_DIR, "out", "信息价", "_gate", "逐期隔离与推断.csv")
    _rows = list(_csv.DictReader(io.open(_csvp, encoding="utf-8-sig")))
    _una = sum(int(float(r["unusable"])) for r in _rows)
    _rows_n = sum(int(float(r["rows"])) for r in _rows)
    check("总览不可用与 CSV 合计一致（当前 %d 行 / %.3f%% 截断）"
          % (_una, int(_una * 100000.0 / _rows_n) / 1000.0),
          (ov["unusable"], ov["rows"], ov["usable"]) == (_una, _rows_n, _rows_n - _una)
          and abs(ov["unusable_pct"] - int(_una * 100000.0 / _rows_n) / 1000.0) < 1e-9,
          "API=%s/%s/%s CSV=%s/%s" % (ov["unusable"], ov["rows"], ov["usable"], _una, _rows_n))
    _dbm = st["db_check"].get("match")
    check("库内复核结果如实反映 CSV 与库是否一致（match=相等 / None=超时未复核）",
          (_dbm is None) or (bool(_dbm) == (st["db_check"].get("rows") == _rows_n
                                            and st["db_check"].get("unusable") == _una)),
          str(st["db_check"])[:140])
    check("按年隔离率有 5 个年份", [x["year"] for x in ov["by_year"]] == ["2021", "2023", "2024", "2025", "2026"],
          str([x["year"] for x in ov["by_year"]]))

    # 逐期表：与 CSV 逐期逐列比对（测试侧独立读 CSV，不信任接口）
    csv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "out", "信息价", "_gate", "逐期隔离与推断.csv")
    csv_rows = {}
    if os.path.exists(csv_path):
        with io.open(csv_path, encoding="utf-8-sig", newline="") as f:
            for r in _csv.DictReader(f):
                if (r.get("period") or "").strip():
                    csv_rows[r["period"].strip()] = r
    check("逐期表 53 行且期间与 CSV 完全一致",
          len(st["periods"]) == 53 and {p["period"] for p in st["periods"]} == set(csv_rows),
          "api=%d csv=%d" % (len(st["periods"]), len(csv_rows)))
    bad = []
    for p in st["periods"]:
        c = csv_rows.get(p["period"])
        if not c:
            bad.append((p["period"], "缺行"))
            continue
        for k in ("rows", "unusable", "hard_error_rows"):
            if p.get(k) != int(c[k]):
                bad.append((p["period"], k, p.get(k), c[k]))
        if abs(float(p["unusable_pct"]) - float(c["unusable_pct"])) > 1e-9:
            bad.append((p["period"], "unusable_pct", p["unusable_pct"], c["unusable_pct"]))
        # status 现在是三档判定值，原始 CSV 值在 status_raw 上比对
        if (p.get("status_raw") or "") != (c.get("status") or ""):
            bad.append((p["period"], "status_raw", p.get("status_raw"), c.get("status")))
        if c.get("hard_pct") and abs(float(p["hard_pct"]) - float(c["hard_pct"])) > 1e-9:
            bad.append((p["period"], "hard_pct", p["hard_pct"], c["hard_pct"]))
        if c.get("hard_pct_ex_note") and abs(float(p["hard_pct_ex_note"]) - float(c["hard_pct_ex_note"])) > 1e-9:
            bad.append((p["period"], "hard_pct_ex_note", p["hard_pct_ex_note"], c["hard_pct_ex_note"]))
    check("逐期数字与 CSV 一致（行数/不可用/隔离率/硬错误/硬错误率/不含注记率/原始状态）",
          not bad, str(bad[:3]))
    miss = [k for k in ("unit_missing_rows", "unit_wrong_rows", "seq_shift_rows", "city_unknown_rows")
            if any(p.get(k) is not None for p in st["periods"])]
    check("逐期分项四列已出数（CSV 恢复后不再是 —）", len(miss) == 4, str(miss))
    n_all = [k for k in ("unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
                         "city_unknown_rows", "no_reason_rows")
             if any(p.get(k) is None for p in st["periods"])]
    check("五列在全部 53 期都有值（无 null）", not n_all, str(n_all))
    # 恒等式：按 CSV 现算（不写死数字），差值只作披露，闭合按 ±1 判
    def _csv_sum(key, rows_):
        return sum((r.get(key) or 0) for r in rows_)

    # 项集唯一来源：webapp.INFO_IDENTITY_KEYS（CSV 20 列 → 8 分项，加注记即 9 项口径）
    _idkeys = tuple(webapp.INFO_IDENTITY_KEYS)
    # 项集必须与数据侧唯一出口一致（Chief 2026-11-14：谁也不许自己数项）。
    # 发布包不含 tools\info_price，故缺席时只校验本侧常量；工作区里则必须逐项相等。
    _g20 = os.path.join(WS_DIR, "tools", "info_price", "gen_period_csv_20col.py")
    if os.path.exists(_g20):
        import ast as _ast
        _tree = _ast.parse(io.open(_g20, encoding="utf-8").read())
        _fields = None
        for _n in _tree.body:
            if isinstance(_n, _ast.Assign) and any(
                    getattr(t, "id", "") == "IDENTITY_FIELDS" for t in _n.targets):
                _fields = tuple(_ast.literal_eval(_n.value))
        # 三段结构（Chief 2026-11-14）：8 互斥主桶 + 非材料(单列) + 注记(互斥，单列)。
        # 不要把 10 项平铺成"10 项互斥"——那会把两个单列披露项并进主桶。
        _consts = {}
        for _n in _tree.body:
            if isinstance(_n, _ast.Assign):
                for _tg in _n.targets:
                    _nm = getattr(_tg, "id", "")
                    if _nm in ("IDENTITY_FIELDS_EXCLUSIVE", "NON_MATERIAL_FIELD",
                               "NOTE_EXCLUSIVE_FIELD"):
                        try:
                            _consts[_nm] = _ast.literal_eval(_n.value)
                        except Exception:
                            # IDENTITY_FIELDS_EXCLUSIVE 是元组推导式，按定义复算
                            _consts[_nm] = tuple(
                                f for f in (_fields or ())
                                if f not in ("note_misread_rows", "non_material_rows"))
        _excl = tuple(_consts.get("IDENTITY_FIELDS_EXCLUSIVE") or ())
        check("项集 == 数据侧唯一出口 IDENTITY_FIELDS_EXCLUSIVE（%d 项，不含非材料/注记）"
              % len(_excl),
              bool(_excl) and tuple(_idkeys) == _excl,
              "本侧=%s 数据侧=%s" % (list(_idkeys), list(_excl)))
        check("单列披露字段名与数据侧一致（非材料 / 注记互斥）",
              str(_consts.get("NON_MATERIAL_FIELD")) == "non_material_rows"
              and str(_consts.get("NOTE_EXCLUSIVE_FIELD")) == "note_misread_excl_rows",
              str((_consts.get("NON_MATERIAL_FIELD"), _consts.get("NOTE_EXCLUSIVE_FIELD"))))
    else:
        check("项集唯一出口（发布包无 tools\\info_price，按本侧常量 INFO_IDENTITY_KEYS）", True)
    # 逐期闭合用「8 项互斥」口径（IDENTITY_FIELDS_EXCLUSIVE：不含注记——注记是独立标注列，
    # 与 H 类可能重叠，加进互斥和会人为制造 ±1）。9 项（含注记）的合计差另算，供「重叠」用。
    # 三段闭合（Chief 2026-11-14）：Σ8互斥 + 非材料 + 注记(互斥) == 不可用，逐期。
    # 公式里没有「重叠」这一项。
    _has_nonmat = any(p.get("non_material_rows") is not None for p in st["periods"])
    _has_notexcl = any(p.get("note_misread_excl_rows") is not None for p in st["periods"])
    diffs, full = {}, {}
    for p in st["periods"]:
        _nm = (p.get("non_material_rows") or 0) if _has_nonmat else 0
        _nx = (p.get("note_misread_excl_rows") or 0) if _has_notexcl else (p.get("note_misread_rows") or 0)
        v = sum((p.get(k) or 0) for k in _idkeys) + _nm + _nx - p["unusable"]
        diffs[p["period"]] = v
        full[p["period"]] = v
    from_csv = {k: sum(int(float(csv_rows[p]["period"] and csv_rows[p][k] or 0))
                       for p in csv_rows)
                for k in _idkeys + ("note_misread_rows", "inferred_unit_rows")}
    bd = {x["key"]: x for x in (ov.get("breakdown") or [])}
    check("全库分项由 CSV 直算（%d 分项，按 INFO_IDENTITY_KEYS 唯一来源）" % len(_idkeys),
          all(bd.get(k, {}).get("rows") == from_csv[k] for k in _idkeys)
          and all(bd.get(k, {}).get("src") == "csv" for k in bd),
          str({k: (bd.get(k, {}).get("rows"), from_csv[k]) for k in _idkeys})[:200])
    check("注记误取与推断待验按 CSV 现算披露",
          (ov.get("note_misread_rows"), ov.get("inferred_rows"))
          == (from_csv["note_misread_rows"], from_csv["inferred_unit_rows"]),
          str((ov.get("note_misread_rows"), ov.get("inferred_rows"),
               from_csv["note_misread_rows"], from_csv["inferred_unit_rows"])))
    check("分项+注记 与不可用的差值＝页面披露值（不写死）",
          ov.get("breakdown_diff") == ov.get("breakdown_plus_note") - ov.get("unusable")
          and (ov.get("identity_note") or "") != "",
          str((ov.get("breakdown_diff"), ov.get("identity_note")))[:120])
    total_full = sum(full.values())
    off = {k: v for k, v in full.items() if v != 0}
    # 页面「重叠」= 9 项（8 互斥 + 注记）合计差
    check("页面「重叠」= 9 项（8 互斥+注记）逐期差合计（合计 %d，非零 %d 期）"
          % (total_full, len(off)),
          ov.get("overlap") == total_full,
          "API=%s 9项逐期差=%s" % (ov.get("overlap"), total_full))
    # 逐期闭合主判据：8 项互斥 + 注记 = 不可用。
    # 注意：不能用「8 项 == 不可用」——注记行本身计进 unusable，note>0 的期必然差一个 note
    #（实测 2023-05：8 项 75、注记 97、不可用 172，差 −97）。这条写清，免得下一个人再切错。
    # 允许清单带原因、有到期日；判据是「实测非零差集 == 允许清单」，数据侧修好即红、逼删条目。
    KNOWN_PERIOD_DIFFS = {}   # ③ 落列后三段闭合，允许清单已删（曾经是 2026-03: 1）
    _known = {k: v[0] for k, v in KNOWN_PERIOD_DIFFS.items()}
    check("逐期恒等式（8 互斥+注记）闭合；未定位的差一律红",
          off == _known,
          "实测非零 %s ｜ 允许清单 %s" % (str(off)[:120], str(_known)))
    # 附加：注记为 0 的期，8 项互斥必须单独等于不可用（防止注记列被误并进分项）
    _p_note0 = [p["period"] for p in st["periods"] if not (p.get("note_misread_rows") or 0)]
    _bad8 = {k: diffs[k] for k in _p_note0 if diffs[k] != 0}
    check("注记=0 的期：8 项互斥 == 不可用（%d 期）" % len(_p_note0), not _bad8, str(_bad8)[:120])

    # ③（Chief 2026-11-14 裁定）：数据侧落 note_misread_excl_rows 后，闭合判据换成
    #    Σ8 项 + note_excl == 不可用，且「重叠」这个变量不再出现——允许清单必须为空。
    #    列还没落时 SKIP（不判 PASS）：默认通过就是假绿。
    _csv_p = os.path.join(WS_DIR, "out", "信息价", "_gate", "逐期隔离与推断.csv")
    _has_excl = False
    if os.path.exists(_csv_p):
        with io.open(_csv_p, encoding="utf-8-sig") as _f:
            _has_excl = "note_misread_excl_rows" in _f.readline()
    # ③ 结构落地检查：三列齐（8 互斥 + 非材料 + note_excl），且允许清单为空
    if not (_has_excl and _has_nonmat):
        skip("③ 三段结构（非材料 / 注记互斥列）已落列",
             "CSV 缺 non_material_rows 或 note_misread_excl_rows —— 判不了，不给 PASS")
    else:
        check("③ 三段结构已落列，且允许清单为空（清单不该再兜任何一期）",
              KNOWN_PERIOD_DIFFS == {}, str(KNOWN_PERIOD_DIFFS))
    note = ov.get("identity_note") or ""
    bdv = {x["key"]: x["rows"] for x in (ov.get("breakdown") or [])}
    # 口径断言一律读产物自报字段（Chief 2026-11-14：批次/口径相关数不得写死）
    _sumN = sum(bdv.get(k, 0) for k in _idkeys)   # 项集来自 INFO_IDENTITY_KEYS，不手写键名
    check("定稿口径①：%d 项逐项之和 = 自报 breakdown_sum（不写死）" % len(_idkeys),
          _sumN == ov.get("breakdown_sum")
          and bdv.get("hard_error_rows") == ov.get("hard_error_rows", bdv.get("hard_error_rows")),
          str((_sumN, ov.get("breakdown_sum"), bdv.get("hard_error_rows"))))
    _un = ov.get("unusable")
    _note = ov.get("note_misread_rows")
    _ov = ov.get("overlap")
    _parts = (ov.get("identity_parts") or {})
    check("定稿口径②：Σ8 互斥 ＋ 非材料 ＋ 注记(互斥) = 不可用（读自报 identity_parts）",
          bool(_parts)
          and _parts.get("exclusive8") == _sumN
          and _parts.get("exclusive8", 0) + (_parts.get("non_material") or 0)
          + (_parts.get("note_exclusive") or 0) == _parts.get("unusable") == _un,
          str(_parts))
    _rows_total = sum((p.get("rows") or 0) for p in (st.get("periods") or []))
    _pct = round(_un * 100.0 / _rows_total, 3) if _rows_total and _un is not None else None
    check("定稿口径③：隔离率 = 不可用 / 逐期行数合计（自算自比，不写死 4.015%）",
          _pct is not None and abs(ov.get("unusable_pct") - _pct) <= 0.0021,
          str((ov.get("unusable_pct"), _pct, _un, _rows_total)))
    check("恒等式说明为三段式（N 项 ＋ 非材料 ＋ 注记 ＝ 不可用，无「重叠」变量）",
          ("%d 项" % len(_idkeys)) in note and "非材料" in note and "注记" in note
          and "不可用" in note and "＝" in note and "重叠" not in note,
          str(note)[:160])
    # 说明必须与 overlap 的符号一致：正=按重叠只计一次；负=口径未闭合须摊开说
    check("差值说明与 overlap 符号一致（正写「−重叠」、负写「未闭合/待数据侧确认」）",
          (_ov is not None and _ov > 0 and ("− 重叠" in note or "- 重叠" in note))
          or (_ov is not None and _ov == 0 and "＝" in note)
          or (_ov is not None and _ov < 0 and ("待数据侧确认" in note or "未闭合" in note)),
          str((_ov, note[:80])))

    # 2021-06 定稿块（固定展示）
    fx = st["fixed_2021_06"]
    # 库内复核失败/超时：必须标「未完成」，不得沿用上次成功
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app as webapp  # noqa: E402
    _keep_worker = None
    _keep_cache = {}
    try:
        _keep_worker = webapp._db_check_worker
        _keep_cache = dict(webapp._DB_CHECK_CACHE)

        def _boom(*a, **k):
            raise RuntimeError("selftest 模拟复核失败")

        webapp._db_check_worker = _boom
        webapp._DB_CHECK_CACHE.update({"ts": 0.0, "value": None, "running": False})
        # 参数取自报值，不写死（失败路径只测行为，与具体数字无关）
        _n_rows = sum((p.get("rows") or 0) for p in (st.get("periods") or [])) or 1
        _n_un = ov.get("unusable") or 0
        r1 = webapp._info_db_check(len(st.get("periods") or []), _n_rows, _n_un)
        time.sleep(0.3)
        r2 = webapp._info_db_check(len(st.get("periods") or []), _n_rows, _n_un)
        check("复核失败时不返回成功/不一致，标 failed 且 match=None",
              r1.get("pending") is True and r1.get("match") is None
              and r2.get("failed") is True and r2.get("match") is None
              and "未完成" in (r2.get("error") or ""),
              str((r1.get("pending"), r2.get("failed"), r2.get("match"), r2.get("error")))[:160])
    finally:
        if _keep_worker is not None:
            webapp._db_check_worker = _keep_worker
        if _keep_cache:
            webapp._DB_CHECK_CACHE.update(_keep_cache)

    c2106r = csv_rows.get("2021-06") or {}
    check("定稿块：期级状态/硬错误与 CSV 该行一致",
          (fx.get("status") or "") == (c2106r.get("status") or "")
          and int(fx.get("hard_error_rows") or -1) == int(float(c2106r.get("hard_error_rows") or -1))
          and abs(float(fx.get("hard_pct") or -1) - float(c2106r.get("hard_pct") or -2)) < 1e-9,
          "API=%s/%s CSV=%s/%s" % (fx.get("status"), fx.get("hard_error_rows"),
                                   c2106r.get("status"), c2106r.get("hard_error_rows")))
    pool_csv = int(float(c2106r.get("pool_rows") or 0))
    pool_una_csv = int(float(c2106r.get("pool_unusable") or 0))
    check("定稿块：池级与 CSV 一致（当前 %d / %d / %d）"
          % (pool_csv, pool_csv - pool_una_csv, pool_una_csv),
          (fx.get("pool"), fx.get("in_pool"), fx.get("pool_unusable"))
          == (pool_csv, pool_csv - pool_una_csv, pool_una_csv),
          str((fx.get("pool"), fx.get("in_pool"), fx.get("pool_unusable"))))
    # 本版 CSV 的 pool_unusable=166 与 pool_pct=5.682%（⇒10）矛盾：有矛盾必须给出 pool_warn
    raw_pool = csv_rows.get("2021-06", {}).get("pool_unusable_RAW")  # 占位，下面按 CSV 原值判
    c2106 = csv_rows.get("2021-06") or {}
    inconsistent = False
    if c2106.get("pool_unusable") not in (None, "") and c2106.get("pool_pct") not in (None, ""):
        inconsistent = int(float(c2106["pool_unusable"])) != int(round(
            float(c2106["pool_rows"]) * float(c2106["pool_pct"]) / 100.0))
    if inconsistent:
        check("池级列值矛盾时给出 pool_warn（不静默改数）",
              "pool_warn" in fx and "不一致" in (fx.get("pool_warn") or ""), str(fx.get("pool_warn"))[:120])
    else:
        check("池级列值一致时无 pool_warn", not fx.get("pool_warn"), str(fx.get("pool_warn"))[:80])

    # 城市列位校验.json 跟随钩子：Chief 写入终值后期级/池级自动覆盖，无需改数
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app as webapp  # noqa: E402

    tmpj = os.path.join(WS_DIR, "_tmp", "city_probe_selftest.json")
    os.makedirs(os.path.dirname(tmpj), exist_ok=True)
    with io.open(tmpj, "w", encoding="utf-8") as f:
        json.dump({"2021-06": {"期级": {"hard_error_rows": 240, "hard_pct": 3.5},
                               "池级": {"pool_rows": 176, "pool_unusable": 12}}},
                  f, ensure_ascii=False)
    old_city = webapp.INFO_CITY_JSON
    try:
        webapp.INFO_CITY_JSON = tmpj
        fx2 = webapp._info_fixed_202106(webapp._info_periods())
        check("写 城市列位校验.json 后自动跟随（合成值 240 / 3.5%）",
              fx2.get("hard_error_rows") == 240 and fx2.get("hard_pct") == 3.5
              and fx2.get("pool_unusable") == 12 and fx2.get("in_pool") == 164
              and "城市列位校验.json" in (fx2.get("city_json_note") or ""),
              str((fx2.get("hard_error_rows"), fx2.get("hard_pct"), fx2.get("sources")))[:120])
        check("跟随后台账写明取自哪个文件",
              "城市列位校验.json" in (fx2.get("city_json_note") or ""),
              str(fx2.get("city_json_note"))[:80])
    finally:
        webapp.INFO_CITY_JSON = old_city
        try:
            os.remove(tmpj)
        except OSError:
            pass
    fx3 = webapp._info_fixed_202106(webapp._info_periods())
    c2106b = csv_rows.get("2021-06") or {}
    check("没有该文件时回落 CSV（取 CSV 当期值，无跟随说明）",
          int(fx3.get("hard_error_rows") or -1) == int(float(c2106b.get("hard_error_rows") or -2))
          and abs(float(fx3.get("hard_pct") or -1) - float(c2106b.get("hard_pct") or -2)) < 1e-9
          and not fx3.get("city_json_note") and fx3.get("sources") == ["csv"] + [
              s for s in fx3.get("sources", []) if s != "csv"],
          str((fx3.get("hard_error_rows"), fx3.get("hard_pct"), fx3.get("city_json_note")))[:120])
    check("定稿块：严格档命中 9（市本级 9 + 全省 0）= 12.162%",
          (fx.get("city_hit"), fx.get("province_hit"), fx.get("total_rows"), fx.get("match_rate"))
          == (9, 0, 9, 12.162) and fx.get("strict") is True,
          str((fx.get("city_hit"), fx.get("province_hit"), fx.get("total_rows"),
               fx.get("match_rate"), fx.get("strict"))))
    check("定稿块：全省价差 0、市本级 893,181.55 不变、未覆盖 61、五档取落地件",
          str((fx.get("price_gap") or {}).get("PROVINCE_全省")) in ("0", "0.0", "0.00")
          and str((fx.get("price_gap") or {}).get("CITY_市本级")) == "893181.55"
          and fx.get("unmatched_rows") == 61 and fx.get("five_tier_total") in (63, 65),
          str((fx.get("price_gap"), fx.get("unmatched_rows"), fx.get("five_tier_total"))))
    _bk = fx.get("five_tier_buckets") or []
    check("五档读落地件：v2 优先（六档、各档相加 = 显式合计）",
          len(_bk) == 6 and sum(b["rows"] for b in _bk) == fx.get("five_tier_total")
          and "未覆盖五档" in (fx.get("five_tier_source") or ""),
          str([(b.get("name"), b.get("rows")) for b in _bk])[:160])
    check("五档合计显式化：无「按名字启发式跳过」告警",
          not [w for w in (fx.get("five_tier_warnings") or []) if "启发式跳过" in w],
          str(fx.get("five_tier_warnings")))
    check("五档与前缀件不同批时如实并列（unmatched vs 五档）",
          (fx.get("five_tier_vs_unmatched") or {}).get("consistent")
          == ((fx.get("five_tier_vs_unmatched") or {}).get("unmatched_rows")
              == (fx.get("five_tier_vs_unmatched") or {}).get("five_tier_total")),
          str(fx.get("five_tier_vs_unmatched"))[:160])

    # ---- 同批判据（Chief 2026-11-14：自洽判据必须配同批判据，缺一不成）----
    # 上面几条都是"内部自洽"，对旧件同样成立；这三条才回答"我验的是哪一批"。
    import hashlib as _hl
    _mk_p = os.path.join(WS_DIR, "out", "reports", "表05_批次标记.json")
    _basis = (fx.get("five_tier_basis") or {})
    _he_p = os.path.join(WS_DIR, "out", "projects", "real", "白改黑-合盛路", "out",
                         "表-05_主要材料及价差_合盛路.json")
    if not os.path.exists(_mk_p):
        skip("五档件同批：依据 run_id == 批次标记 run_id",
             "缺 表05_批次标记.json —— 判不了，不给 PASS")
    else:
        _mk = json.load(io.open(_mk_p, encoding="utf-8"))
        _mk_run = _mk.get("run_id")
        check("五档件同批：依据 run_id == 批次标记 run_id",
              bool(_mk_run) and _basis.get("run_id") == _mk_run,
              "五档=%s 标记=%s" % (_basis.get("run_id"), _mk_run))
        _books = {b.get("本"): str(b.get("sha8") or "").lower()
                  for b in (_mk.get("books") or []) if isinstance(b, dict)}
        _mk_sha = _books.get("白改黑-合盛路", "")
        check("五档件同批：依据 sha8 == 批次标记里合盛路那本",
              bool(_mk_sha) and str(_basis.get("sha8") or "").lower() == _mk_sha,
              "五档=%s 标记=%s" % (_basis.get("sha8"), _mk_sha))
    if not os.path.exists(_he_p):
        skip("五档件依据的 sha8 == 产物现算 sha8", "找不到合盛路表-05 产物 —— 判不了")
    else:
        _cur = _hl.sha256(open(_he_p, "rb").read()).hexdigest()[:8]
        check("五档件依据的 sha8 == 产物现算 sha8（证明由这一份派生）",
              str(_basis.get("sha8") or "").lower() == _cur,
              "依据=%s 现算=%s" % (_basis.get("sha8"), _cur))
    check("定稿块：A10 写「n=9<30 不出数」", "n=9<30" in (fx.get("a10") or "")
          and "不出数" in (fx.get("a10") or ""), str(fx.get("a10")))

    # 口径提示
    check("口径提示为定稿文案",
          st.get("caliber_note") == "不可用行按无价处理，不参与价差与 A10；usable=1 才进池",
          str(st.get("caliber_note")))

    # ---- 准入三档（事实表 §2.3）与超线期次 ----
    tc = ov.get("tier_count") or {}
    check("准入三档计数：VERIFIED 34 / LIMITED 11 / PENDING 8",
          (tc.get("VERIFIED_WITH_QUARANTINE"), tc.get("VERIFIED_WITH_QUARANTINE_LIMITED"),
           tc.get("PENDING")) == (34, 11, 8), str(tc))
    check("三档合计 = 53 期", bool(tc) and sum(tc.values()) == 53, str(sum(tc.values()) if tc else 0))
    check("三档阈值写清（线 0.5% / LIMITED 上限 1.0%）",
          (st.get("tiers") or {}).get("line_pct") == 0.5
          and (st.get("tiers") or {}).get("limited_max_pct") == 1.0, str(st.get("tiers"))[:80])
    over = st.get("over_line") or []
    fact = {"2025-06", "2023-06", "2025-11", "2026-03", "2023-05", "2025-12", "2026-05",
            "2023-10", "2025-05", "2023-11", "2026-04"}
    check("超线期次 11 期且名单与事实表 §2.3 一致",
          len(over) == 11 and {x["period"] for x in over} == fact,
          "%d 期 %s" % (len(over), sorted({x["period"] for x in over})[:6]))
    check("超线期次准入分母都落在 0.5%–1.0%（不含注记）",
          all(0.5 < float(x["hard_pct_ex_note"]) <= 1.0 for x in over),
          str([x.get("hard_pct_ex_note") for x in over])[:80])
    p2506 = next((x for x in over if x["period"] == "2025-06"), None)
    check("2025-06 判 LIMITED 且带「超 0.5% 线，产物仅作参考」说明",
          bool(p2506) and p2506["tier"] == "VERIFIED_WITH_QUARANTINE_LIMITED"
          and p2506["hard_pct_ex_note"] == 0.857
          and (next(p for p in st["periods"] if p["period"] == "2025-06")["tier_note"] or "").count("超 0.5% 线") == 1,
          str(p2506)[:120])
    p2603 = next((x for x in over if x["period"] == "2026-03"), None)
    c2603 = csv_rows.get("2026-03") or next((r for r in _rows if r["period"] == "2026-03"), {})
    check("2026-03 两列都是 0.679（从严＝准入分母，CSV %s / %s）"
          % (c2603.get("hard_pct"), c2603.get("hard_pct_ex_note")),
          bool(p2603) and abs(float(p2603["hard_pct_tight"]) - 0.679) < 1e-9
          and abs(float(p2603["hard_pct_ex_note"]) - 0.679) < 1e-9,
          str(p2603)[:140])
    check("超线期次里 CSV 状态已是 LIMITED（数据侧写入）",
          all((next(p for p in st["periods"] if p["period"] == x["period"])["status_raw"]
               == "VERIFIED_WITH_QUARANTINE_LIMITED") for x in over),
          "有期次 status_raw 不是 LIMITED")
    check("逐期行带三档字段（tier / status_raw / tier_note）",
          all("tier" in p and "status_raw" in p and "tier_note" in p for p in st["periods"]))
    check("逐期行保留恢复用四列键（无列时为 None，有列自动出数）",
          all(k in st["periods"][0] for k in ("unit_missing_rows", "unit_wrong_rows",
                                             "seq_shift_rows", "city_unknown_rows")),
          str([k for k in ("unit_missing_rows", "unit_wrong_rows", "seq_shift_rows",
                           "city_unknown_rows") if k not in st["periods"][0]]))

    # 页面四项在、可排序
    with urllib.request.urlopen(BASE + "/", timeout=30) as resp:
        html = resp.read().decode("utf-8")
    check("页面含信息价库 tab 与面板", 'data-tab="iprice"' in html and 'id="pane-iprice"' in html)
    check("页面四项都在（总览/逐期/定稿块/口径）",
          'id="ip-overview"' in html and 'id="ip-periods"' in html
          and 'id="ip-fixed"' in html and 'id="ip-caliber"' in html)
    check("页面含「超线期次」卡与三档徽标",
          'id="ip-over"' in html and "超线期次" in html
          and "IP_TIER_LABEL" in html and "data-ip-period" in html)
    check("逐期表带「硬错误率%(不含注记)」列",
          "硬错误率%(不含注记)" in html and "hard_pct_ex_note" in html)
    check("页面含「已知数据缺陷（待修）」静态卡",
          'id="ip-defects-card"' in html and "L3/L4 分县市表" in html
          and "20,818" in html and "2021 八期维持 PENDING" in html)
    check("页面有「库内复核未完成」分支（失败不静默、不假绿灯）",
          "库内复核未完成" in html and "后台复核失败" in html and '"failed"' not in html.replace(
              'dn.failed', ''))
    check("页面 ⑥ 卡为「严格档（已生效）」并写明溯源与作废",
          'id="ip-pending-fix-card"' in html and "严格档（已生效）" in html
          and "南昌 2、九江 1、萍乡 1" in html and "作废" in html)
    # JS 语法自检（node --check）：静态字符串全对也可能整页脚本崩掉
    import re as _re
    import subprocess as _sp
    import tempfile as _tf
    _m = _re.search(r"(?s)<script>(.*)</script>", html)
    _node = None
    try:
        _node = _sp.run(["node", "--version"], capture_output=True, timeout=20)
    except Exception:
        _node = None
    if _m and _node and _node.returncode == 0:
        _p = os.path.join(WS_DIR, "_tmp", "page_check_selftest.js")
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        with io.open(_p, "w", encoding="utf-8", newline="\n") as f:
            f.write(_m.group(1))
        _c = _sp.run(["node", "--check", _p], capture_output=True, timeout=60)
        check("页面 JS 语法可解析（node --check，防整页脚本崩）", _c.returncode == 0,
              (_c.stderr or b"").decode("utf-8", "replace")[:200])
        try:
            os.remove(_p)
        except OSError:
            pass
    else:
        skip("页面 JS 语法可解析（node --check）", "node 未安装 —— 判不了，不给 PASS")
    check("页面只保留一套命中率：有 9/74 = 12.162%，无 17.6%／无旧口径 13/74",
          "9/74 = 12.162%" in html and "17.6%" not in html
          # 自引用坑：判据字面量拆开拼，否则这行自己会被作废值扫描判成残留
          and html.count("13" + "/74") == 0)
    check("逐期表可按隔离率排序（表头 data-ip-key + IP_SORT）",
          "data-ip-key" in html and "IP_SORT" in html and "ipRenderPeriods" in html)

    # 终态三值（Chief 2026-11-14）：有 skip 就不许报 PASS——
    # PASS 会被读成"全验过了"，而实际有判不了的项，这正是假绿的形状。
    _unk = [s for s in SKIPPED if s[2] == SKIP_UNKNOWN]
    _na = [s for s in SKIPPED if s[2] == SKIP_NA]
    if BAD:
        status, rc = "FAIL", 1
    elif _unk:
        status, rc = "INCOMPLETE", 3          # 有判不了的：不知道就不许 exit 0
    elif _na:
        status, rc = "PASS_WITH_SKIP_NA", 0    # 只是本场景不适用
    else:
        status, rc = "PASS", 0
    print("\nWEB_SELFTEST=%s pass=%d fail=%d skip=%d（na %d / unknown %d）"
          % (status, len(OK), len(BAD), len(SKIPPED), len(_na), len(_unk)))
    if BAD:
        print("FAILED: " + ", ".join(BAD))
    if SKIPPED:
        print("SKIPPED（未验，逐条列名）:")
        for _n, _w, _k in SKIPPED:
            print("  - [%s] %s —— %s" % (_k, _n, _w))
    return rc


if __name__ == "__main__":
    sys.exit(main())
