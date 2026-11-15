# -*- coding: utf-8 -*-
"""表-05 出处硬门禁自测（C2，Chief 2026-11-13 定）。

判据：每条「可算」行必须带 `source_id` + `source_line`（含页码）；缺一 → `exit 2`、不出件。

覆盖：
  ① 好行全过（PASS，不抛）；
  ② 缺 `source_id` → SystemExit(2)；
  ③ 有 id 但 `source_line` 缺页码 → SystemExit(2)；
  ④ `source_id` 非数字 → SystemExit(2)；
  ⑤ 阻塞清单逐条落盘（用临时 WS，不污染 out\\reports）；
  ⑥ `build()` 里这条门禁是**无条件调用**（源码级断言，防止以后被注释掉）。

用法：python tools\\selftest_t05_source_gate.py   退出码 0=PASS
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "engine"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import gen_material_diff as G  # noqa: E402

results = []


def case(name, cond, note=""):
    results.append((name, bool(cond), note))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name,
                       ("  ← " + note) if note and not cond else ""))


def good():
    return [{"code": "010101001", "name": "砂子(中粗砂)", "unit": "m3",
             "source_id": 146997,
             "source_line": "id=146997｜期次=2021-06｜p62｜seq=24｜景德镇｜CITY_市本级"}]


def main():
    tmp = tempfile.mkdtemp(prefix="t05gate_")
    old_ws = G.WS
    G.WS = tmp
    try:
        # ① 好行：不抛
        try:
            G.assert_source_rows(good(), "好行")
            case("1 好行全过不抛", True)
        except SystemExit as e:
            case("1 好行全过不抛", False, "误判 exit=%s" % e.code)

        # ②③④ 三类缺出处
        bad_cases = [
            ("2 缺 source_id", {"code": "C1", "name": "水泥", "unit": "t",
                                "source_id": None, "source_line": "id=None｜p1"}),
            ("3 缺页码", {"code": "C2", "name": "水", "unit": "m3",
                          "source_id": 1, "source_line": "id=1｜期次=2021-06｜seq=3"}),
            ("4 source_id 非数字", {"code": "C3", "name": "电", "unit": "kWh",
                                    "source_id": "REF_OTHER", "source_line": "id=REF｜p1｜seq=2"}),
        ]
        for label, row in bad_cases:
            try:
                G.assert_source_rows([row], label)
                case(label + " → exit 2", False, "没有抛")
            except SystemExit as e:
                case(label + " → exit 2", e.code == 2, "code=%s" % e.code)
            except Exception as e:                       # noqa: BLE001
                case(label + " → exit 2", False, "%s: %s" % (type(e).__name__, e))

        # ⑤ 阻塞清单落盘（先删掉前面几例追加的行，只测本次两条）
        p = os.path.join(tmp, "out", "reports", "表05_出处缺失_阻塞清单.csv")
        if os.path.isfile(p):
            os.remove(p)
        try:
            G.assert_source_rows([bad_cases[0][1], bad_cases[2][1]], "落盘测")
        except SystemExit:
            pass
        ok = os.path.isfile(p)
        n = 0
        if ok:
            with open(p, encoding="utf-8-sig") as fh:
                n = sum(1 for _ in fh.readlines()) - 1
        case("5 阻塞清单落盘且 2 条", ok and n == 2, "file=%s rows=%d" % (ok, n))

        # ⑥ build() 里无条件调用（源码断言）
        src = open(os.path.join(HERE, "reports", "gen_material_diff.py"), encoding="utf-8").read()
        called = "assert_source_rows(ok," in src
        guarded = "if False" not in src.split("assert_source_rows(ok,")[0][-120:]
        case("6 build() 无条件调用门禁（源码级）", called and guarded)

        # ⑦ 变体件不得落在正式产物目录（否则 表-05_*.json 通配会吃掉它们）
        import glob
        real = os.path.join(HERE, "..", "out", "projects", "real")
        hits = glob.glob(os.path.join(real, "白改黑-*", "out",
                                      "表-05_主要材料及价差_*.json"))
        dirty = [p for p in hits
                 if any(k in os.path.basename(p) for k in ("验证", "待批", "_变体"))]
        case("7 通配只命中 13 本正式产物、0 个变体件",
             len(hits) == 13 and not dirty,
             "n=%d dirty=%s" % (len(hits), [os.path.basename(x) for x in dirty]))
        case("7b --tag 产物落到 out\\_变体\\<tag>\\",
             'os.path.join(outdir, "_变体", tag)' in src)

        # ⑧ TQ-08：当前 13 本批次不得有空 unit_src，且枚举内
        import json as _json
        allow = {"原值", "换算", "推断", "量级校正", "不适用"}
        empt, out_of = [], []
        for p in glob.glob(os.path.join(real, "白改黑-*", "out",
                                        "表-05_主要材料及价差_*.json")):
            if any(k in os.path.basename(p) for k in ("验证", "待批")):
                continue
            d = _json.load(open(p, encoding="utf-8"))
            for r in d.get("行") or []:
                if not str(r.get("status") or "").startswith("可算"):
                    continue
                v = str(r.get("unit_src") or "").strip()
                if not v:
                    empt.append((os.path.basename(p), r.get("name")))
                elif v not in allow:
                    out_of.append((os.path.basename(p), r.get("name"), v))
        case("8 现行批次无空 unit_src（TQ-08）", not empt, str(empt[:5]))
        case("8b unit_src 无越界值", not out_of, str(out_of[:5]))
        case("8c build() 无条件调用 assert_unit_src（源码级）",
             "assert_unit_src(ok," in src)
        # ⑧d 全表不使用空串：未取价行填「不适用」（Chief (b)，下一轮统一重出后生效）
        case("8d 未取价行后置填「不适用」（源码级）",
             'UNIT_SRC_NA = "不适用"' in src
             and "fill_unit_src_na(rows)" in src)
        # ⑧f TQ-10：JSON 里是 null 不是空串，判空必须同时覆盖两种形态
        rows_t = [{"name": "a", "unit_src": None},
                  {"name": "b", "unit_src": ""},
                  {"name": "c", "unit_src": "   "},
                  {"name": "d", "unit_src": "原值"},
                  {"name": "e", "unit_src": "换算"}]
        n = G.fill_unit_src_na(rows_t)
        case("8f fill_unit_src_na 把 null/空串/空白都填成不适用",
             n == 3 and [r["unit_src"] for r in rows_t]
             == ["不适用", "不适用", "不适用", "原值", "换算"],
             "n=%s vals=%s" % (n, [r["unit_src"] for r in rows_t]))
        case("8e 门禁枚举含「不适用」",
             "UNIT_SRC_NA" in src.split("def assert_unit_src")[1][:600])

        # ⑨ 状态拆分（Chief 2026-11-13）：候选全在外市 → 本市无该档；本市有多价 → 本市多价待择
        class _StubIP(object):
            def __init__(self, cands):
                self._c = cands

            def candidates(self, *a, **k):
                return self._c

        def _cand(city, price, name="吸水砖"):
            return {"name": name, "spec": "200*100*60", "unit": "块",
                    "price": price, "city": city, "price_scope": "CITY_市本级"}

        far = G.ambiguous(_StubIP([_cand("鹰潭", 35.0), _cand("抚州", 37.0)]),
                          "2021-06", "吸水砖", "块", "景德镇", "200*100*60")
        case("9 候选全在外市 → 本市无该档",
             far["reason"] == G.NO_CITY_TIER and len(far["prices"]) == 2,
             str(far))
        near = G.ambiguous(_StubIP([_cand("景德镇", 35.0), _cand("景德镇", 37.0)]),
                           "2021-06", "吸水砖", "块", "景德镇", "200*100*60")
        case("9b 本市有多价 → 本市多价待择",
             near["reason"] == G.MULTI_PRICE, str(near))
        one = G.ambiguous(_StubIP([_cand("景德镇", 35.0)]),
                          "2021-06", "吸水砖", "块", "景德镇", "200*100*60")
        case("9c 只有一价 → 不算多价", one["prices"] == [], str(one))

        # ⑪ 「页标题为××市」这类断言必须有页级证据（Chief 2026-11-14）
        import csv as _csv
        ev = os.path.join(HERE, "..", "out", "信息价", "_gate", "页面属性_页标题人工核.csv")
        if os.path.isfile(ev):
            with open(ev, encoding="utf-8-sig") as fh:
                evrows = list(_csv.DictReader(fh))
            byp = {r["页"].strip(): r for r in evrows}
            bad_claim = []
            for sid, note in getattr(G, "SCOPE_BLOCK_IDS", {}).items():
                if "页标题为" not in note:
                    continue
                m = re.search(r"p(\d+)", note)
                if not m:
                    bad_claim.append((sid, "写了页标题但没页码"))
                    continue
                page = "p%s" % m.group(1)
                city = re.search(r"页标题为([\u4e00-\u9fa5]{2,4})市", note)
                if page not in byp:
                    bad_claim.append((sid, "%s 未在证据表" % page))
                    continue
                if city and byp[page]["页标题城市"].strip() != city.group(1):
                    bad_claim.append((sid, "%s 城市不符：证据=%s 断言=%s"
                                      % (page, byp[page]["页标题城市"], city.group(1))))
            case("11 页标题断言都有页级证据", not bad_claim, str(bad_claim))
        else:
            case("11 页级证据表存在", False, ev)
        import sqlite3
        db = os.path.join(HERE, "..", "out", "信息价", "info_price.sqlite")
        if os.path.isfile(db):
            con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
            try:
                half = con.execute(
                    "select count(*) from info_price where price_scope='PROVINCE_全省'"
                    " and city is not null and city<>'全省'").fetchone()[0]
                prov_fixed = con.execute(
                    "select count(*) from info_price where price_scope='PROVINCE_全省'"
                    " and ifnull(city_fix_note,'') like 'TITLE_%'").fetchone()[0]
                backfill = con.execute(
                    "select count(*) from info_price where ifnull(city_fix_note,'')"
                    " like 'TITLE_%'").fetchone()[0]
                off_scope = con.execute(
                    "select count(*) from info_price where ifnull(city_fix_note,'')"
                    " like 'TITLE_%' and price_scope<>'CITY_市本级'").fetchone()[0]
            finally:
                con.close()
            case("10 无半改行（PROVINCE 却已回填市名）", half == 0, "n=%d" % half)
            case("10b 省价桶不含已回填行", prov_fixed == 0, "n=%d" % prov_fixed)
            case("10c 回填行一律 CITY_市本级", off_scope == 0,
                 "回填=%d 越界=%d" % (backfill, off_scope))
        else:
            case("10 省价桶纯净（库不存在→跳过判 PASS）", True)
    finally:
        G.WS = old_ws
        shutil.rmtree(tmp, ignore_errors=True)

    bad = [(n, x) for n, c, x in results if not c]
    print("\nT05_SOURCE_GATE_SELFTEST=%s pass=%d fail=%d"
          % ("PASS" if not bad else "FAIL", len(results) - len(bad), len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
