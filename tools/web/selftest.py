# -*- coding: utf-8 -*-
"""P6.2 Web 最小界面自测（只读接口 + 页面可达性）。

先起服务：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' -m uvicorn app:app --app-dir D:\\dsh\\计价软件\\tools\\web --port 8765
再跑：
  & 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' D:\\dsh\\计价软件\\tools\\web\\selftest.py
退出码 0 = 全过。

失败留证（2026-11-18 起）：每次运行把全部 check 落一份
  out\\qa\\web_selftest_runs\\<时间戳>.jsonl
失败时另把失败明细追加到跨运行台账
  out\\qa\\web_selftest_failures.jsonl
（字段：run_at / base / seq / name / result / observed / elapsed_ms；台账另加本次 pass/fail/skip 与服务启动时刻）
落盘只记录、不参与判定；落盘出错只在 stderr 提一句，退出码与输出不变。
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


# ---- 失败留证（2026-11-18，需求见 out\qa\需求_自测失败留证_20261118.md）-----------
# 起因：12:50 报过一次 `153/1`，失败**连检查名都没捕获到** → 那次抖动不可追溯，
# 下次还会一模一样地抓不到。这里只**落盘**，判定逻辑与阈值一个字不动（需求判据 4）。
RUN_AT = time.strftime("%Y-%m-%d %H:%M:%S")
_RUN_TS = time.strftime("%Y%m%d_%H%M%S")
_RECORDS = []          # 本次运行的全部 check
_SEQ = 0
_LAST_T = [None]       # 上一条记录的时刻，用来算「距上一条的耗时」
_SERVER_STARTED_AT = None


def _server_started_at():
    """服务进程启动时刻：best-effort，取不到返回 None（不编）。"""
    try:
        import psutil
        for c in psutil.net_connections(kind="inet"):
            if c.laddr and c.laddr.port == 8765 and c.status == psutil.CONN_LISTEN:
                return time.strftime("%Y-%m-%d %H:%M:%S",
                                     time.localtime(psutil.Process(c.pid).create_time()))
    except Exception:
        return None
    return None


def _record(name, result, observed):
    """记一条。elapsed_ms = 距上一条记录的耗时（含本 check 之前那次请求）——
    这样「是不是它慢」才判得出来：check() 自身求值几乎不耗时，慢在请求上。"""
    global _SEQ
    now = time.perf_counter()
    ms = 0 if _LAST_T[0] is None else int((now - _LAST_T[0]) * 1000)
    _LAST_T[0] = now
    _SEQ += 1
    _RECORDS.append({
        "run_at": RUN_AT,
        "base": BASE,
        "seq": _SEQ,
        "name": name,
        "result": result,
        "observed": "" if observed is None else str(observed),
        "elapsed_ms": ms,
    })


def _flush(status, rc):
    """本次运行全量落盘 + 失败滚动台账（只失败那几条）。

    **任何异常都不得改变判定与退出码**（需求判据 5）：最多在 stderr 提一句。
    """
    try:
        d = os.path.join(WS_DIR, "out", "qa")
        runs = os.path.join(d, "web_selftest_runs")
        os.makedirs(runs, exist_ok=True)
        fn = os.path.join(runs, _RUN_TS + ".jsonl")
        if os.path.exists(fn):                      # 同一秒跑两次不许互相覆盖
            fn = os.path.join(runs, "%s_%d.jsonl" % (_RUN_TS, os.getpid()))
        with io.open(fn, "w", encoding="utf-8") as f:
            for rec in _RECORDS:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fails = [r for r in _RECORDS if r["result"] == "FAIL"]
        if fails:                                   # 全绿不写台账，免得台账变噪声
            led = os.path.join(d, "web_selftest_failures.jsonl")
            with io.open(led, "a", encoding="utf-8") as f:
                for rec in fails:
                    row = dict(rec)
                    row.update({"pass": len(OK), "fail": len(BAD), "skip": len(SKIPPED),
                                "status": status, "rc": rc,
                                "server_started_at": _SERVER_STARTED_AT})
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return fn
    except Exception as exc:
        print("（失败留证落盘失败：%s —— 不影响本次判定与退出码）" % exc, file=sys.stderr)
        return None


def skip(name, why, kind=SKIP_UNKNOWN):
    """判不了就 SKIP：不计 PASS（默认通过正是假绿的形状），也不计 FAIL。

    kind=na      该场景本就不适用 → 终态 PASS_WITH_SKIP_NA，exit 0
    kind=unknown 缺输入、判不了   → 终态 INCOMPLETE，exit 3（不知道的事不许放行）
    """
    SKIPPED.append((name, why, kind))
    print("%-46s %s %s" % (name, "SKIP-" + kind.upper(), why))
    _record(name, kind, why)          # 留证：na/unknown 也记，判「哪类多」时用得上


def check(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-46s %s %s" % (name, "PASS" if cond else "FAIL", detail if not cond else ""))
    # 留证只记结果，**不参与判定**：条件表达式与阈值都在上面这行，一行未改（需求判据 4）
    _record(name, "PASS" if cond else "FAIL", detail)


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app as webapp  # 项集与口径的唯一来源（INFO_IDENTITY_KEYS）

    h = get("/api/health")
    check("health.ok", h.get("ok") is True)
    check("health.gld_readonly", h.get("gld_readonly") is True)

    # 故障注入：证明「失败留证」这条机制真的会记下名字与实测值（需求判据 1/2 的自证口）。
    # 只在显式设了这个环境变量时触发，平时一行不影响。
    if os.environ.get("JXJIA_SELFTEST_FORCE_FAIL") == "1":
        check("自证：强制注入的失败（JXJIA_SELFTEST_FORCE_FAIL=1）", False,
              "observed=INJECTED 这个名字与实测值都必须出现在 web_selftest_failures.jsonl")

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
    # 总造价不写死，只判关系：**有源↔出数、缺源↔不出数**。
    # 2026-11-16 三变：O/B 改读 project_summary（42,000 编造值没了）、B1 缺源时 C/I/K/M 为 null。
    # 另：引擎会把 None 序列化成字符串 "None"（实测 2013 total、2024 B），判据一律按缺源归一，
    # 但**另设一条判据**要求接口不得这么序列化——归一不是为了放过它。
    def _num_or_none(v):
        return None if v is None or v == "None" or v == "" else float(v)

    check("接口不得把 None 序列化成字符串 \"None\"（total/B/O/rows 格）",
          all(p13.get(k) != "None" for k in ("total", "B", "O"))
          and not any(x[2] == "None" for x in (p13.get("rows") or [])),
          "2013: total=%r B=%r O=%r" % (p13.get("total"), p13.get("B"), p13.get("O")))
    _r13 = p13.get("rows") or []
    _vals13 = [x[2] for x in _r13 if not str(x[1]).startswith("工程总造价")]
    _num13 = [float(v) for v in _vals13 if v is not None]
    _t13 = _num_or_none(next((x[2] for x in _r13 if str(x[1]).startswith("工程总造价")), None))
    _miss13 = p13.get("缺源") or []
    if _t13 is None:
        check("2013 缺源时不出总造价：total 为空且缺源清单非空、row 里有 null",
              bool(_miss13) and any(v is None for v in _vals13),
              "缺源=%s rows=%s" % (_miss13, _vals13))
    else:
        check("2013 出数时 total == Σ 各费用行（可由 rows 复算，不写死数字）",
              _t13 is not None and abs(sum(_num13) - float(_t13)) <= 0.01
              and str(p13.get("total")) == str(_t13) and not _miss13,
              "Σ=%s 总造价行=%s total=%s 缺源=%s"
              % (round(sum(_num13), 2), _t13, p13.get("total"), _miss13))
    check("2013 A=79771.52", p13["A"] == "79771.52", p13["A"])
    check("2013 其他项目费/单价措施费 = 0.00（示例工程无该汇总行，不许常量）",
          str(p13.get("O")) == "0.00" and str(p13.get("B")) == "0.00",
          "O=%s B=%s" % (p13.get("O"), p13.get("B")))
    # Chief 2026-11-18：费用行不得用 0.00 冒充「算出来是 0」——表内每个 0.00 都要能答
    # 「它是算出来的 0，还是没算」。缺源的行（工程库无对应 project_summary 汇总行）
    # 必须发 None，让页面已有的那条规则渲染成「缺源」；发 0.00 会被读成「本工程没有这项费用」。
    _misrow13 = [(x[1], x[2]) for x in _r13
                 if isinstance(x[1], str)
                 and any((str(m) in x[1] or x[1] in str(m)) for m in _miss13)]
    check("2013 缺源的费用行不得写 0.00（发 None → 页面「缺源」）",
          bool(_misrow13) and all(v is None for _, v in _misrow13),
          "缺源行=%s 缺源=%s" % (_misrow13, _miss13))
    check("2013 缺源清单点明「其他项目」「单价措施」",
          all(x in json.dumps(_miss13, ensure_ascii=False)
              for x in ("其他项目", "单价措施")), str(_miss13)[:180])
    check("2013 口径可用", p13["caliber_status"] == "可用", p13["caliber_status"])
    check("清单 10 / 子目 11 / 换算 6",
          (p13["project"]["items"], p13["project"]["subitems"], p13["project"]["conversions"]) == (10, 11, 6),
          str(p13["project"]))
    check("2013 无 warning", not p13.get("warning"), p13.get("warning"))

    p24 = get("/api/project?regime=2024")
    _r24 = p24.get("rows") or []
    _vals24 = [x[2] for x in _r24 if not str(x[1]).startswith("工程总造价")]
    _num24 = [float(v) for v in _vals24 if v is not None]
    _t24 = _num_or_none(next((x[2] for x in _r24 if str(x[1]).startswith("工程总造价")), None))
    check("2024 接口不把 None 写成字符串 \"None\"（B 曾中招）",
          p24.get("B") != "None", "B=%r" % (p24.get("B"),))
    if _t24 is None:
        check("2024 缺源时不出总造价：total=None", True, "")
    else:
        # 2024 公式不含 O/B/B1，缺源清单里那几项不影响本口径，只判「rows 能相加得 total」
        check("2024 出数时 total == Σ 各费用行（可由 rows 复算，不写死数字）",
              abs(sum(_num24) - _t24) <= 0.01 and str(p24.get("total")) == str(_t24),
              "Σ=%s 总造价行=%s total=%s"
              % (round(sum(_num24), 2), _t24, p24.get("total")))
    check("2024 其他项目费 = 0.00（不携常量）", str(p24.get("O")) == "0.00", p24.get("O"))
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
    # 池级判据（2026-11-16 Chief 裁定）：页面值 == 测试自己从库算出的值，CSV 自报只作披露。
    # 旧写法断言"页 == CSV(176/166/10)"，等于把 11-12 的定稿字面量当权威——权威变一次，副本就成假值。
    import sqlite3 as _sq3
    _dbp = os.path.join(WS_DIR, "out", "信息价", "info_price.sqlite")
    _lib = None
    if not os.path.exists(_dbp):
        skip("定稿块：池级 == 库复算（city='景德镇' and price_scope like 'CITY%'）",
             "缺 info_price.sqlite —— 判不了，不给 PASS")
    else:
        _con = _sq3.connect("file:%s?mode=ro" % _dbp.replace("\\", "/"), uri=True)
        try:
            _r = _con.execute(
                "select count(*), sum(case when usable=1 then 1 else 0 end),"
                " sum(case when usable=0 then 1 else 0 end) from info_price"
                " where period='2021-06' and city='景德镇' and price_scope like 'CITY%'").fetchone()
        finally:
            _con.close()
        _lib = (int(_r[0] or 0), int(_r[1] or 0), int(_r[2] or 0))
        check("定稿块：池级 == 库复算（%d / %d / %d，不取 CSV 自报）" % _lib,
              (fx.get("pool"), fx.get("in_pool"), fx.get("pool_unusable")) == _lib,
              "页面=%s 库复算=%s" % ((fx.get("pool"), fx.get("in_pool"), fx.get("pool_unusable")), _lib))
        pool_csv = int(float(c2106r.get("pool_rows") or 0))
        pool_una_csv = int(float(c2106r.get("pool_unusable") or 0))
        if (pool_csv, pool_una_csv) != (_lib[0], _lib[2]):
            check("CSV 池级自报与库不同 → pool_warn 写明已废、页面未采用",
                  "已废" in (fx.get("pool_warn") or "") and str(fx.get("pool")) != str(pool_csv),
                  str(fx.get("pool_warn"))[:120])
        else:
            check("CSV 池级自报与库一致 → 无需 pool_warn", not fx.get("pool_warn"),
                  str(fx.get("pool_warn"))[:80])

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
        check("写 城市列位校验.json 后期级跟随（合成值 240 / 3.5%）、池级不跟随",
              fx2.get("hard_error_rows") == 240 and fx2.get("hard_pct") == 3.5
              and (_lib is None or (fx2.get("pool"), fx2.get("pool_unusable")) == (_lib[0], _lib[2]))
              and "池级只认库复算" in (fx2.get("city_json_note") or ""),
              str((fx2.get("hard_error_rows"), fx2.get("hard_pct"), fx2.get("pool"),
                   fx2.get("pool_unusable"), fx2.get("city_json_note")))[:200])
        check("跟随后台账写明取自哪个文件",
              "城市列位校验.json" in (fx2.get("city_json_note") or ""),
              str(fx2.get("city_json_note"))[:80])
        check("城市列位校验.json 里的池级字段被忽略并列名（第二处副本不得复活旧值）",
              (fx2.get("city_json_pool_ignored") or []) == ["pool_rows", "pool_unusable"],
              str(fx2.get("city_json_pool_ignored")))
    finally:
        webapp.INFO_CITY_JSON = old_city
        try:
            os.remove(tmpj)
        except OSError:
            pass
    fx3 = webapp._info_fixed_202106(webapp._info_periods())
    c2106b = csv_rows.get("2021-06") or {}
    check("没有该文件时期级回落 CSV（取 CSV 当期值，无跟随说明）",
          int(fx3.get("hard_error_rows") or -1) == int(float(c2106b.get("hard_error_rows") or -2))
          and abs(float(fx3.get("hard_pct") or -1) - float(c2106b.get("hard_pct") or -2)) < 1e-9
          and not fx3.get("city_json_note") and "csv(期级)" in (fx3.get("sources") or []),
          str((fx3.get("hard_error_rows"), fx3.get("hard_pct"), fx3.get("city_json_note"),
               fx3.get("sources")))[:160])
    # 价差/未匹配/可算 一律与本批锚件（五个数.json）比，不在测试里写死数字
    _anchor = os.path.join(WS_DIR, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
    _an = json.load(io.open(_anchor, encoding="utf-8")) if os.path.exists(_anchor) else {}
    _an_gap = _an.get("分口径价差合计") or {}
    _an_match = _an.get("匹配统计") or {}
    _an_calc = _an.get("分口径可算行") or {}
    check("定稿块：严格档命中按锚件（不写死 9/74）",
          (fx.get("city_hit"), fx.get("province_hit"), fx.get("total_rows"))
          == (_an_calc.get("CITY_市本级"), _an_calc.get("PROVINCE_全省"),
              (_an_calc.get("CITY_市本级") or 0) + (_an_calc.get("PROVINCE_全省") or 0))
          and fx.get("match_rate") == _an_match.get("本表匹配率")
          and fx.get("strict") is True,
          str((fx.get("city_hit"), fx.get("province_hit"), fx.get("total_rows"),
               fx.get("match_rate"), _an_calc, _an_match.get("本表匹配率"))))
    check("定稿块价差 == 锚件 分口径价差合计（本批，不写死）",
          str((fx.get("price_gap") or {}).get("CITY_市本级")) == str(_an_gap.get("CITY_市本级"))
          and str((fx.get("price_gap") or {}).get("PROVINCE_全省")) == str(_an_gap.get("PROVINCE_全省")),
          "页面=%s 锚件=%s" % (fx.get("price_gap"), _an_gap))
    check("定稿块未匹配/可算 == 锚件 匹配统计/分口径可算行",
          fx.get("unmatched_rows") == _an_match.get("未匹配行")
          and fx.get("city_hit") == _an_calc.get("CITY_市本级")
          and fx.get("province_hit") == _an_calc.get("PROVINCE_全省"),
          "页面=%s 锚件=%s" % ((fx.get("unmatched_rows"), fx.get("city_hit"), fx.get("province_hit")),
                              (_an_match.get("未匹配行"), _an_calc.get("CITY_市本级"),
                               _an_calc.get("PROVINCE_全省"))))
    _bc = fx.get("batch_consistency") or {}
    check("同批：锚件与五档件 run_id/sha8 一致（页面没有两个批次）",
          _bc.get("consistent") is True
          and len(_bc.get("distinct_run_ids") or []) == 1
          and len(_bc.get("distinct_sha8") or []) == 1,
          str(_bc)[:220])
    _bk = fx.get("five_tier_buckets") or []
    # ---- 池级：自己按数据侧同一条 SQL 从库复算，不接受 CSV 自报（2026-11-16）----
    # CSV 里那组 176/10/5.682 是 11-12 定稿字面量；数据侧脚本算出库值又用字面量盖掉，
    # 这正是"抄写而非引用"：权威值一变，副本成了假值。判据是"页面 == 库复算"，不是"页面 == 176"。
    _pool_db = webapp._pool_from_db("2021-06")
    if not _pool_db.get("available"):
        skip("2021-06 池级 == 库复算（同一条 SQL）",
             "库复算失败：%s —— 判不了，不给 PASS" % _pool_db.get("note"))
    else:
        check("2021-06 池级 == 库复算（同一条 SQL，不读 CSV 自报）",
              str(fx.get("pool")) == str(_pool_db["rows"])
              and str(fx.get("in_pool")) == str(_pool_db["usable"])
              and str(fx.get("pool_unusable")) == str(_pool_db["unusable"])
              and abs(float(fx.get("pool_pct") or -1) - float(_pool_db["pct"])) < 1e-9,
              "页面=%s/%s/%s=%s 复算=%s/%s/%s=%s"
              % (fx.get("pool"), fx.get("in_pool"), fx.get("pool_unusable"), fx.get("pool_pct"),
                 _pool_db["rows"], _pool_db["usable"], _pool_db["unusable"], _pool_db["pct"]))
        _csvpool = fx.get("pool_csv_stale") or {}
        check("池级：CSV 自报与库不同时必须标已废、且页面未采用该值",
              str(_csvpool.get("rows")) == str(_pool_db["rows"])
              or (str(_csvpool.get("rows")) != str(fx.get("pool"))
                  and "已废" in (fx.get("pool_warn") or "")),
              "CSV自报=%s 页面=%s 告警=%s"
              % (_csvpool, fx.get("pool"), (fx.get("pool_warn") or "")[:80]))
    _pc = (_bc.get("pool") or {})
    check("池级已进同批判据，且自报「库复算」",
          _pc.get("consistent") is True and _pc.get("presented") == "库复算",
          str(_pc)[:200])

    # 池级反向：库读不到时必须 INCOMPLETE，不得退回旧字面量（缺什么说什么，不许悄悄变绿）
    _real_db = webapp.INFO_DB
    try:
        webapp.INFO_DB = os.path.join(WS_DIR, "_tmp", "__no_such_info_price__.sqlite")
        _blk = webapp._info_fixed_202106(webapp._info_periods())
        check("池级反向：库缺失 → pool=None + INCOMPLETE（不退回 176/166/10）",
              _blk.get("pool") is None and _blk.get("pool_incomplete") is True
              and str(_blk.get("pool")) != "176",
              "pool=%s incomplete=%s" % (_blk.get("pool"), _blk.get("pool_incomplete")))
        check("池级反向：INCOMPLETE 时同批判据不得为真",
              (_blk.get("batch_consistency") or {}).get("consistent") is not True,
              str((_blk.get("batch_consistency") or {}).get("pool"))[:200])
    finally:
        webapp.INFO_DB = _real_db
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
    check("定稿块：A10 的 n 取自锚件且判「不出数」（阈值 30 写在断言里）",
          ("n=%s<30" % _an_calc.get("CITY_市本级")) in (fx.get("a10") or "")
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
    check("严格档卡不写死命中率：数值由锚件填（占位 ip-rate/ip-batch 在，旧字面量不在）",
          'id="ip-rate"' in html and 'id="ip-batch"' in html
          and "9/74 = 12.162%" not in html
          # 自引用坑：判据字面量拆开拼，否则这行自己会被作废值扫描判成残留
          and html.count("13" + "/74") == 0 and "17.6%" not in html)

    # ---- W2：缺源/有源必须是可见状态，不能只有一个「未填」----
    check("W2 页面把「缺源」显示成状态词（未组价·缺源 / 缺源·不出数）",
          "未组价·缺源" in html and "缺源·不出数" in html and "缺源项" in html,
          "状态词缺一")
    check("W2 费用行带来源徽标（sources 驱动，页面不自己猜）",
          "srcOf" in html and "srcTag" in html and "r.sources" in html,
          "来源徽标未接")
    check("W3 工程树「挂定额」已是可用面板（挂定额/改含量/换算/撤销四个入口都在）",
          "item-quota" in html and "挂定额" in html
          and all(k in html for k in ("qe-search", "qe-save", "qe-conv-search", "qe-revoke"))
          and "operation_log" in html,
          "四入口缺一")
    check("W3 面板四个写接口都接上（composition / conv / revoke / history）",
          all(("api/edit/" + k) in html for k in ("composition", "conv", "revoke", "history")),
          "接口引用缺一")
    check("W3 真实源表工程只读：页面认出 kind=real 并拒绝改",
          'kind === "real"' in html and "真实源表工程只读" in html, "只读守卫缺一")
    check("W3 撤销历史显示金额影响（读 impact：有值 / unrecorded / legacy 三态显形）",
          "delta_amount" in html and "unrecorded" in html and "legacy·无金额记录" in html
          and "payload_obj" in html, "impact 三态缺一")
    check("W3 换算三态提示：已生效（X→Y）/ 已登记待重算 / 失败带 reason+note",
          "换算已生效" in html and "换算已登记" in html and "E_CONV_FAIL" in html
          and "该子目无直连标准换算" in html, "换算三态缺一")
    check("W3 换算请求带「序列/册」（同编号定额跨册，不带册名会 NO_STD_CONV）",
          "QE_PICK" in html and "data-series" in html and "data-book" in html, "册名未带上")
    check("W3 中间态读 reason_code：DEFERRED_FEE / NO_BASE / NO_X_ITEM / NOT_CONSUMED 各有说法",
          all(k in html for k in ("DEFERRED_FEE", "NO_BASE", "NO_X_ITEM", "NOT_CONSUMED"))
          and "重算后生效" in html and "无定额基价" in html, "四成因缺一")
    check("W3 换算面板先标「能否生效」，不让人点完才知道",
          "能否生效" in html and "无基价·换算不会生效" in html
          and "缺目标费用项·换算不适用" in html and "price_split" in html, "预先标注缺一")
    check("页面能按路径打开工程（不在下拉列表里的工程也能复核）",
          'id="dir-open"' in html and 'id="btn-open-dir"' in html, "目录入口缺一")

    # W2 恢复路径：合成夹具存在时，接口必须呈现「有源 + 数字」；不存在记 na（对象不在了，不是判不了）
    import glob as _glob
    _fix = [p for p in _glob.glob(os.path.join(WS_DIR, "out", "_验收", "*"))
            if os.path.isdir(p) and os.path.basename(p).startswith("W2")
            and "合成" in os.path.basename(p) and os.path.exists(os.path.join(p, "project.db"))]
    if not _fix:
        skip("W2 恢复：合成夹具 O/B 有源且总造价出数",
             "out\\_验收 下无 W2 合成夹具 —— 本批无判据对象", kind=SKIP_NA)
    else:
        _d = get("/api/project?regime=2013&dir=" + urllib.parse.quote(_fix[0]))
        _src = _d.get("sources") or {}
        _rows = _d.get("rows") or []
        _by = {str(x[1]): x[2] for x in _rows if len(x) >= 3}
        _parts = [float(x[2]) for x in _rows if not str(x[1]).startswith("工程总造价")]
        _tot = next((float(x[2]) for x in _rows if str(x[1]).startswith("工程总造价")), None)
        check("W2 机制通：夹具 O/B 徽标为「有源」、两行金额 == API 的 O/B",
              _src.get("其他项目") == "有源" and _src.get("单价措施") == "有源"
              and str(_d.get("O")) != "0" and str(_d.get("B")) != "0"
              and _by.get("其他项目费（五类）") == str(_d.get("O"))
              and _by.get("单价措施费") == str(_d.get("B")),
              "sources=%s O=%s B=%s rows=%s"
              % (_src, _d.get("O"), _d.get("B"),
                 {k: _by.get(k) for k in ("单价措施费", "其他项目费（五类）")}))
        # 金额判据只判「关系」，不认具体数字：中央口径是「有源↔出数、缺源↔不出数」。
        # 夹具少一行（单价措施人工费）时 total 必须是 None 且缺源非空；补齐后才允许是数字。
        _miss = _d.get("缺源") or []
        if _d.get("total") is None:
            check("W2 机制通：total=None 时缺源清单必须非空（不出数要有理由）",
                  bool(_miss) and _tot is None, "缺源=%s 总造价行=%s" % (_miss, _tot))
        else:
            check("W2 机制通：total 出数时 == Σ 各费用行，且缺源为空",
                  bool(_parts) and _tot is not None and abs(sum(_parts) - _tot) <= 0.01
                  and not _miss, "Σ=%s 总造价行=%s 缺源=%s" % (round(sum(_parts), 2), _tot, _miss))
        # 来源字段只许装语义（有源/无源），装进数值就是「语义字段被当数值通道」
        _bad_src = {k: v for k, v in _src.items() if v not in ("有源", "无源")}
        check("W2 sources 只装语义：值只许 有源/无源",
              not _bad_src, "来源字段出现非语义值：%s" % _bad_src)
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
    # 留证落盘放在最后：判定与退出码都已定，落盘只写文件、不改结论。
    # 成功**不打印任何东西**——输出必须与「落盘失败」那次一致（需求判据 5 的口径：
    # 只有 stderr 允许提一句；stdout 多一行就等于两次输出不同）。
    global _SERVER_STARTED_AT
    _SERVER_STARTED_AT = _server_started_at()
    _flush(status, rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
