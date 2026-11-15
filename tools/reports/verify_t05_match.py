# -*- coding: utf-8 -*-
"""表-05 材料匹配门禁：单字假匹配 + 单位推断 K 自洽（2026-11-13）。

起因：池级匹配器出现「材料名里有个字撞上就给价」——`EVA防水板` 命中信息价项`水`(4.45)、
`LCR电桥` 命中`电`(1.02)，9,975 行已匹配里 2,544 行（25.5%）信息价名只有 1–2 字。
表-05 是直接对外出数的表，这一类必须先机检，不能靠人看。

判据（每本 表-05 json）：
  M1 已匹配行都能回查源行（source_id 在 info_price 库内存在）
  M2 无单字/双字假匹配：信息价名长度 ≤2 且 ≠ 材料名 → 判假匹配（电/水这类"材料本身就叫电/水"不算）
  M3 单位推断字段自洽：K == len(明细)，口径字段非空
  M4 K 与明细互证：明细每条都有 族 或 依据（不许空手推断）
  M5 已匹配行的信息价与库内该 id 的价一致（±0.01，容忍税差口径差异时记 WARN 不判红）

用法：
  python tools\\reports\\verify_t05_match.py            # 扫 out\\projects\\real\\*\\out\\表-05*.json
退出码：0 全过 / 1 有红 / 2 没有可扫的件
"""

import glob
import io
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
PROJ = os.path.join(WS, "out", "projects", "real")
OUT = os.path.join(WS, "out", "reports", "表05_匹配门禁.json")
OK, BAD, WARN, DETAIL = 0, 0, [], []


def chk(name, cond, detail="", warn=False):
    global OK, BAD
    if cond:
        OK += 1
        print("%-46s PASS" % name)
    elif warn:
        WARN.append({"check": name, "detail": detail})
        print("%-46s WARN %s" % (name, detail))
    else:
        BAD += 1
        DETAIL.append({"check": name, "detail": detail})
        print("%-46s FAIL %s" % (name, detail))


def find_db():
    for c in ("out\\信息价\\info_price.sqlite", "out\\info_price.sqlite"):
        p = os.path.join(WS, c)
        if os.path.exists(p):
            return p
    return None


def main():
    db = find_db()
    if not db:
        print("MISSING info_price.sqlite")
        return 2
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    files = sorted(glob.glob(os.path.join(PROJ, "*", "out", "表-05_主要材料及价差_*.json")))
    files = [f for f in files if "_pre_" not in f
             and not any(k in os.path.basename(f) for k in ("验证", "撤圆钉", "待批"))]
    if not files:
        print("没有可扫的 表-05 json")
        return 2
    for fp in files:
        d = json.load(io.open(fp, encoding="utf-8"))
        tag = os.path.basename(fp).replace("表-05_主要材料及价差_", "").replace(".json", "")
        rows = d.get("行") or []
        hit = [r for r in rows if r.get("info_price") not in (None, "", 0)]
        # M1 源行可回查
        ids = [r.get("source_id") for r in hit if r.get("source_id")]
        found = {}
        if ids:
            ph = ",".join("?" * len(ids))
            for x in con.execute("select * from info_price where id in (%s)" % ph, ids):
                found[x["id"]] = x
        miss = [i for i in ids if i not in found]
        chk("%s M1 已匹配行可回查源行（%d 行）" % (tag, len(hit)), not miss, str(miss[:5]))
        # M2 单字假匹配。豁免：matched_by 明写「综合价后缀剥离(铁件综合→铁件)；名称精确」
        # 这类是今天修好的合法命中，剥掉括号后缀后与信息价同名，不是短名撞字。
        fake = []
        for r in hit:
            x = found.get(r.get("source_id"))
            if x is None:
                continue
            mb = str(r.get("matched_by") or "")
            if "综合价后缀剥离" in mb:
                continue
            iname = str(x["name"] or "").strip()
            mname = str(r.get("name") or "").strip()
            if 0 < len(iname) <= 2 and iname != mname:
                fake.append((mname[:16], iname, x["price"]))
        chk("%s M2 无单字/双字假匹配" % tag, not fake, str(fake[:4]))
        # M3 两个不同性质的数都要在：K（无依据推断）与换算行数（有依据换算），禁止合并
        ui = d.get("单位推断")
        conv_factor = [r for r in rows
                       if (r.get("convert") or {}).get("factor") not in (None, 1.0)]
        chk("%s M3 单位推断/换算行数并列且自洽" % tag,
            isinstance(ui, dict) and ui.get("K") == len(ui.get("明细") or [])
            and bool(ui.get("口径"))
            and ui.get("换算行数") == len(ui.get("换算明细") or [])
            and ui.get("换算行数") == len(conv_factor),
            "K=%s 推断明细=%s 换算=%s 表内 factor≠1 行=%d"
            % (ui and ui.get("K"), len((ui or {}).get("明细") or []),
               ui and ui.get("换算行数"), len(conv_factor)))
        empt = [x for x in ((ui or {}).get("明细") or [])
                if not (x.get("族") or x.get("依据"))]
        chk("%s M4 推断明细均带族/依据" % tag, not empt, str(empt[:3]))
        # M5 价与库一致：只在「单位相同、无换算」的行上判；除税/含税差按 1.03/1.13 容忍
        diff = []
        for r in hit:
            x = found.get(r.get("source_id"))
            if x is None or r.get("convert") or (r.get("info_unit") or "") != (x["unit"] or ""):
                continue
            try:
                ratio = float(x["price"]) / float(r["info_price"])
                # 库价是含税、表内为除税：常见比 1.03（3%）与 1.13（13%），四舍五入后略有偏差
                if min(abs(ratio - t) for t in (1.0, 1.03, 1.13)) > 0.01:
                    diff.append((r.get("name", "")[:12], r["info_price"], x["price"],
                                 round(ratio, 4)))
            except Exception:
                continue
        chk("%s M5 已匹配价与库内一致（同单位/无换算行）" % tag, not diff, str(diff[:3]),
            warn=True)
        # M6 三级判据（引擎 2026-11-13 指出 PDF 文本层会切碎句子）：
        #   M6a xlsx A5 整串强断言：正则「单位换算N行…｜单位推断M行」，且数字与 json 一致；
        #   M6b PDF 弱断言：关键片段出现过（PDF 可能把标签与数字拆成不同文本对象）。
        import re as _re
        ui2 = d.get("单位推断") or {}
        xlsx = fp.replace(".json", ".xlsx")
        a5 = ""
        if os.path.exists(xlsx):
            import openpyxl
            a5 = str(openpyxl.load_workbook(xlsx).active["A5"].value or "")
        m = _re.search(r"单位换算(\d+)行.*?｜单位推断(\d+)行", a5.replace(" ", ""))
        chk("%s M6a xlsx A5 整串（换算N行｜推断M行，数字与 json 一致）" % tag,
            bool(m) and int(m.group(1)) == (ui2.get("换算行数") or 0)
            and int(m.group(2)) == (ui2.get("K") or 0),
            "A5 尾段=%s" % (a5[-56:] if a5 else "无 xlsx"))
        # M6b PDF 弱断言：只证「关键片段出现过」——PDF 会把标签与数字拆成不同文本对象，
        # 连续串搜不到属已知限制，强断言由 M6a 在 xlsx 上做。
        pdf = fp.replace(".json", ".pdf")
        if os.path.exists(pdf):
            import pymupdf
            t = "".join(p.get_text() for p in pymupdf.open(pdf)).replace("\n", "")
            t = t.replace(" ", "")
            frag_conv = "%d行" % (ui2.get("换算行数") or 0)
            frag_inf = "%d行" % (ui2.get("K") or 0)
            chk("%s M6b PDF 可见第三句关键片段（弱）" % tag,
                "单位推断" in t and "单位换算" in t,
                "PDF 缺「单位换算/单位推断」：%s（%s / %s）"
                % (os.path.basename(pdf), frag_conv, frag_inf))
            # M8（Chief 2026-11-13）：同一单元格文本在 PDF 文字层出现**重叠重复**即 WARN。
            # 例：「无同期信息价·待核实期信息价·待核实」——一个格子的尾巴又画了一遍。
            # 判据：同一段 8 字串在**相距 ≤ 8 字**处再次出现（重叠或紧邻），
            # 实测样例「无同期信息价·待核实」+「期信息价·待核实」相距正好 8 字，
            # 起点落在 [i+1, i+L] 内即判；不同列的正常重复词相距远，不会误伤。
            hits = []
            L = 8
            n = len(t)
            for i in range(max(0, n - L)):
                seg = t[i:i + L]
                # 排除自相似串（分隔线「————————」这类，set 只有 1–2 个字符），
                # 否则每份表都会被装饰线刷成 WARN，判据就废了。
                if len(set(seg)) < 4:
                    continue
                if t.find(seg, i + 1, i + L + 1) != -1:
                    hits.append((i, seg))
                    if len(hits) >= 4:
                        break
            chk("%s M8 PDF 文字层无相邻重复子串" % tag, not hits,
                "窜行/重复 %d 处，样例=%s" % (len(hits), hits[:2]), warn=True)
            # M9（Chief 2026-11-13 采纳测试的阈值）：同一单元格尾片段被打印两遍。
            # 观察词「无同期信息价·待核实」；尾片段「期信息价·待核实」正常应 ≈1.0 倍，
            # 实测 13 本落在 1.95–1.99（每个未取价行都印了两遍），>1.5 判 WARN。
            WHOLE = "无同期信息价·待核实"
            TAIL = "期信息价·待核实"
            cw, ct = t.count(WHOLE), t.count(TAIL)
            ratio = (ct / cw) if cw else None
            chk("%s M9 尾片段/整串 ≤1.5（整串 %d 尾片段 %d 比 %s）"
                % (tag, cw, ct, "%.2f" % ratio if ratio else "—"),
                not (ratio and ratio > 1.5),
                "比值 %.2f > 1.5：同一格文字被印两遍，按后缀切分读 PDF 会读到双份"
                % (ratio or 0), warn=True)
        # M7 unit_src 枚举（契约 2026-11-13 定：原值/换算/推断/量级校正）。
        # **空串判红**（Chief 2026-11-13 定）：空值分不清「确实是原值」与「字段没写」，
        # 让"忘了写"立刻暴露，而不是悄悄混进"原值"。
        ENUM = {"原值", "换算", "推断", "量级校正"}
        bad_enum = [(r.get("name", "")[:12], repr(r.get("unit_src")))
                    for r in rows
                    if r.get("info_price") not in (None, "", 0)
                    and str(r.get("unit_src") or "") not in ENUM]
        bad_conv = [(r.get("name", "")[:12], r.get("unit_src"))
                    for r in rows
                    if (r.get("convert") or {}).get("factor") not in (None, 1.0)
                    and str(r.get("unit_src") or "") != "换算"]
        chk("%s M7 unit_src 枚举合法（空串判红）且换算行标「换算」" % tag,
            not bad_enum and not bad_conv,
            "空串/越界 %d 行%s；换算未标=%s"
            % (len(bad_enum), bad_enum[:2], bad_conv[:2]))

        # M7b 未取价行：Chief 2026-11-13 定 (b) 新增「不适用」、全表禁 null/空串。
        # 判空必须区分 null 与 ""（TQ-10：`or ""` 会把 null 抹成空串，值形态就报错了）。
        UNPRICED_ENUM = {"不适用"}
        unpriced = [r for r in rows if r.get("info_price") in (None, "", 0)]
        n_null = sum(1 for r in unpriced if r.get("unit_src") is None)
        n_empty = sum(1 for r in unpriced if r.get("unit_src") == "")
        n_other = sum(1 for r in unpriced
                      if r.get("unit_src") is not None and r.get("unit_src") != ""
                      and str(r.get("unit_src")) not in UNPRICED_ENUM)
        bad_unpriced = n_null + n_empty + n_other
        chk("%s M7b 未取价 %d 行 unit_src 应为「不适用」（落地前 WARN）"
            % (tag, len(unpriced)), bad_unpriced == 0,
            "值形态：null %d / 空串 %d / 越界 %d（待引擎落 不适用，随 usable 过滤统一重出）"
            % (n_null, n_empty, n_other), warn=True)

    res = {"files": len(files), "pass": OK, "fail": BAD, "warn": WARN,
           "results": "PASS" if BAD == 0 else "FAIL",
           "failures": DETAIL,
           "复现": "python tools\\reports\\verify_t05_match.py"}
    io.open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
    print("T05_MATCH_RESULT=%s pass=%d fail=%d warn=%d 本=%d"
          % (res["results"], OK, BAD, len(WARN), len(files)))
    print("落盘：%s" % OUT)
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
