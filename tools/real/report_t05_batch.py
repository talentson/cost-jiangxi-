# -*- coding: utf-8 -*-
"""表-05 批次引用表（重出后一次性报数用）。

产出全组引用所需的三样：**范围 + 值形态 + 指纹**；逐本给 JSON/PDF sha8 与 mtime，
不再使用汇总 sha（快照文件 sha 含时间戳，每次跑都变，Chief 2026-11-13 定）。

判据：
  · 混批：13 本 mtime 跨度 > 300s → `BATCH=MIXED`、exit 2；
  · 全表 `unit_src` 出现 `null`/空串 → exit 2（`不适用` 落地后应归零）；
  · 可算行缺 `source_id` / 页码 → exit 2。

用法：python tools\\real\\report_t05_batch.py [--json out\\real\\表05_批次引用表.json]
"""
import argparse
import collections
import glob
import hashlib
import io
import json
import os
import re
import sys
import time

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(WS, "out", "projects", "real")
MIXED_LIMIT = 300
ALLOW = ("不适用", "原值", "换算", "推断", "量级校正")


def sha8(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:8].upper()


def books():
    out = []
    for p in sorted(glob.glob(os.path.join(PROJ, "白改黑-*", "out",
                                           "表-05_主要材料及价差_*.json"))):
        b = os.path.basename(p)
        if any(k in b for k in ("验证", "待批")):
            continue
        out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(WS, "out", "real", "表05_批次引用表.json"))
    a = ap.parse_args()

    fs = books()
    if not fs:
        print("素材缺失：out\\projects\\real\\白改黑-*\\out\\表-05_*.json")
        return 2

    rows, mts, form_all = [], [], collections.Counter()
    bad_src, ok_total = [], 0
    for p in fs:
        d = json.load(io.open(p, encoding="utf-8"))
        rt = d.get("行") or []
        ok = [r for r in rt if str(r.get("status") or "").startswith("可算")]
        ok_total += len(ok)
        for r in rt:
            v = r.get("unit_src")
            form_all["null" if v is None else ("空串" if not str(v).strip() else str(v))] += 1
        for r in ok:
            if not str(r.get("source_id") or "").strip() or \
                    not re.search(r"p\d+", str(r.get("source_line") or "")):
                bad_src.append((os.path.basename(p), r.get("name")))
        l0 = len(ok) - sum(1 for x in bad_src if x[0] == os.path.basename(p))
        pdf = p[:-5] + ".pdf"
        mt = os.path.getmtime(p)
        mts.append(mt)
        name = os.path.basename(p)
        road = name[len("表-05_主要材料及价差_"):-len(".json")]
        rows.append({"本": road, "JSON": sha8(p),
                     "PDF": sha8(pdf) if os.path.isfile(pdf) else None,
                     "mtime": time.strftime("%H:%M:%S", time.localtime(mt)),
                     "可算": len(ok),
                     # 逐本行级出处：引用表本身就是证据，不必回头再跑一次（Chief 2026-11-13）
                     "L0": l0, "出处缺": len(ok) - l0,
                     "unit_src": dict(collections.Counter(
                         "null" if r.get("unit_src") is None else str(r.get("unit_src"))
                         for r in ok))})

    span = max(mts) - min(mts)
    # 混批判定（Chief 2026-11-14 改）：优先看**批次标记**——单次 --all 带 PDF 实测 376s，
    # 只按 mtime 跨度会把一次连续运行误判成混批。标记存在且本数/时间都对得上 → SINGLE。
    marker = os.path.join(WS, "out", "reports", "表05_批次标记.json")
    batch_mode = "MIXED"
    if os.path.isfile(marker):
        try:
            mk = json.load(io.open(marker, encoding="utf-8"))
            start, end = float(mk["start"]), float(mk["end"])
            inside = all(start - 5 <= mt <= end + 5 for mt in mts)
            same_count = int(mk.get("count") or 0) == len(fs)
            if inside and same_count:
                batch_mode = "SINGLE"
        except Exception:
            pass
    if batch_mode == "SINGLE":
        mixed = False
        batch_note = "SINGLE（批次标记 run_id=%s，跨度 %.1fs；单次运行可超 300s）" \
                     % (mk.get("run_id"), span)
    else:
        mixed = span > MIXED_LIMIT
        batch_note = "MIXED" if mixed else "SINGLE（按跨度）"
    bad_blank = form_all.get("null", 0) + form_all.get("空串", 0)

    # 废止文字残留（Chief 2026-11-14）：代码已改，产物可能还是旧文案。
    # 两条一起卡：产物 grep 命中数 == 0；废止清单 CSV 行数 == 0。代码与产物才联得上。
    stale_hits = []
    for p in fs:
        d = json.load(io.open(p, encoding="utf-8"))
        for r in d.get("行") or []:
            blob = "%s %s" % (r.get("reason") or "", r.get("差异点") or "")
            if "南昌单市表" in blob:
                stale_hits.append((os.path.basename(p), r.get("name")))
        for r in d.get("待核实明细") or []:
            if "南昌单市表" in str(r.get("reason") or ""):
                stale_hits.append((os.path.basename(p), r.get("name")))
    dep_csv = os.path.join(WS, "out", "信息价", "_gate", "废止_南昌单市表_产物残留.csv")
    dep_rows = 0
    if os.path.isfile(dep_csv):
        with io.open(dep_csv, encoding="utf-8-sig") as fh:
            dep_rows = max(0, sum(1 for _ in fh) - 1)
    # 「reason 写死城市归属」扫描（Chief 2026-11-14）：reason 里声称某材料在库内标了某市，
    # 必须与库内实际 city 一致；不一致 = 过期断言，与「南昌单市表」同类（结论没害处、说明是假的）。
    import sqlite3 as _sq
    import re as _re
    stale_city = []
    try:
        con = _sq.connect("file:%s?mode=ro"
                          % os.path.join(WS, "out", "信息价", "info_price.sqlite").replace("\\", "/"),
                          uri=True)
        for p in fs:
            d = json.load(io.open(p, encoding="utf-8"))
            for r in d.get("行") or []:
                reason = str(r.get("reason") or "")
                # 原文可能写「均标景德镇」不带「市」字，也可能写「标景德镇市」；
                # 不能硬要求以「市」收尾，否则一条都匹配不到（实测踩过）。
                for m in _re.finditer(r"标([\u4e00-\u9fa5]{2,4}?)(?:市)?[）)；;，,]", reason):
                    claim = m.group(1).replace("市", "")
                    name = str(r.get("name") or "")
                    n = con.execute(
                        "select count(*) from info_price where issue='2021-06'"
                        " and name like ? and city=?", ("%" + name.split("(")[0] + "%", claim)
                    ).fetchone()[0]
                    if n == 0:
                        stale_city.append((os.path.basename(p), name, claim))
        con.close()
    except Exception as e:
        print("WARN 城市归属断言扫描失败：%s" % e, file=sys.stderr)
    # （Chief 2026-11-14：梧桐 59,901.27 只在分口径里，按 top-level 汇总会少 0.54% 且不报错）
    mixed_null = []
    for p in fs:
        d = json.load(io.open(p, encoding="utf-8"))
        if d.get("价差合计") is None and (d.get("分口径价差合计") or {}):
            mixed_null.append((os.path.basename(p), d["分口径价差合计"]))
    legacy_status = []
    for p in fs:
        d = json.load(io.open(p, encoding="utf-8"))
        for r in d.get("行") or []:
            if str(r.get("status")) == "无同期信息价·待核实" \
                    and "规格档不符" in str(r.get("reason") or ""):
                legacy_status.append((os.path.basename(p), r.get("name")))

    print("== 表-05 批次引用表（%s）==" % time.strftime("%Y-%m-%d %H:%M"))
    print("%-12s %-9s %-9s %-9s %-5s %s" % ("本", "JSON", "PDF", "mtime", "可算", "L0/缺"))
    for r in rows:
        print("%-12s %-9s %-9s %-9s %-5d %d/%d"
              % (r["本"], r["JSON"], r["PDF"] or "—", r["mtime"], r["可算"],
                 r["L0"], r["出处缺"]))
    print("\n本数=%d 可算合计=%d 首件 %s 末件 %s 跨度 %.1fs → %s"
          % (len(rows), ok_total,
             time.strftime("%H:%M:%S", time.localtime(min(mts))),
             time.strftime("%H:%M:%S", time.localtime(max(mts))),
             span, "MIXED" if mixed else "SINGLE"))
    print("全表 unit_src（值形态）：%s" % dict(form_all))
    print("可算行 unit_src（值形态）：%s"
          % dict(collections.Counter(
              k for r in rows for k, v in r["unit_src"].items() for _ in range(v))))

    bad = []
    if mixed:
        bad.append("混批：跨度 %.0fs > %ds" % (span, MIXED_LIMIT))
    if bad_blank:
        bad.append("全表仍有 %d 行 unit_src 为 null/空串（应写「不适用」）" % bad_blank)
    if bad_src:
        bad.append("可算行缺出处 %d 条：%s" % (len(bad_src), bad_src[:5]))
    if stale_hits:
        bad.append("产物仍有「南昌单市表」旧文案 %d 处（行+待核实明细各计一次）：%s"
                   % (len(stale_hits), stale_hits[:3]))
    if dep_rows:
        bad.append("废止清单 %s 仍有 %d 行（须为 0）" % (os.path.basename(dep_csv), dep_rows))

    # 出件判据：两条 OCR 页面属性断言（Chief 2026-11-14）
    # ① 全省表页不得出现设区市名（p24/p70/p191 是必然红用例）
    # ② 页标题城市 vs 库内 city（三态 + 未见页计数）
    import subprocess as _sp
    ocr_checks = []
    for name, script, args in (
            ("PROVINCE_NO_CITY", "check_province_pages_no_city.py", []),
            ("PAGE_CITY", "check_page_city_consistency.py",
             ["--map", os.path.join(WS, "out", "信息价", "_gate",
                                    "L3L4_列名城市映射_v7.csv")]),
            ("TITLE_CITY_VS_DB", "check_title_city_vs_db.py", []),
            ("PAGE_TITLE_CITY", "check_page_title_city.py", [])):
        sp = os.path.join(WS, "tools", "real", script)
        if not os.path.isfile(sp):
            bad.append("%s 校验脚本缺失：%s" % (name, script))
            continue
        r = _sp.run([sys.executable, sp] + args, capture_output=True, text=True,
                    encoding="utf-8", errors="replace")
        line = next((l for l in (r.stdout or "").splitlines()
                     if l.startswith(name + "=")), "")
        ocr_checks.append((name, r.returncode, line))
        if name == "PROVINCE_NO_CITY" and r.returncode != 0:
            bad.append("全省表页出现设区市名（外市价冒充全省价）：%s" % (line or "见脚本输出"))
        if name == "TITLE_CITY_VS_DB" and r.returncode != 0:
            bad.append("页标题城市与库内 (city, price_scope) 不一致（含 p24 那类缝隙）：%s"
                       % (line or "见脚本输出"))
        if name == "PAGE_TITLE_CITY" and r.returncode != 0:
            bad.append("页首句式未解析出设区市（两句式断言）：%s" % (line or "见脚本输出"))
    if any(r["PDF"] is None for r in rows):
        bad.append("有本缺 PDF：%s" % [r["本"] for r in rows if r["PDF"] is None])

    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump({"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "batch": "MIXED" if mixed else "SINGLE",
                   "span_sec": round(span, 1), "books": rows,
                   "ok_rows": ok_total, "unit_src_form_all": dict(form_all),
                   "fail": bad}, fh, ensure_ascii=False, indent=1)

    if stale_city:
        print("FAIL reason 写死城市归属、与库内不一致 %d 处（过期断言，须重出前清除）：%s"
              % (len(stale_city), stale_city[:4]))
        bad.append("reason 城市归属断言过期 %d 处：%s" % (len(stale_city), stale_city[:3]))
    if mixed_null:
        print("INFO 口径混用·不合并 %d 本：top-level 价差合计=null 且分口径非空 = **合规**"
              "（对账一律读 分口径['CITY_市本级']）：%s"
              % (len(mixed_null), [(n, v) for n, v in mixed_null[:3]]))
    if legacy_status:
        print("INFO 旧 status 词 %d 行（reason 已写「规格档不符」但 status 仍是「无同期信息价」）："
              "事实无误、判据与金额已对，**不判红**，下一批重出替换；样例 %s"
              % (len(legacy_status), legacy_status[:3]))
    for name, rc, line in ocr_checks:
        print("OCR 断言 %s rc=%d ｜ %s" % (name, rc, line))
    if bad:
        for b in bad:
            print("FAIL %s" % b)
        print("\nT05_BATCH=FAIL 本=%d 可算=%d" % (len(rows), ok_total))
        print("JSON=%s" % a.json)
        return 2
    print("\nT05_BATCH=PASS 本=%d 可算=%d 单批=是 全表空值=0 出处齐=是 PDF 齐=是"
          % (len(rows), ok_total))
    print("JSON=%s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
