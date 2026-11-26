# -*- coding: utf-8 -*-
"""一键导出包：按当前工程清单（选择集=全部）出 xlsx，含清单、组价方案、体检三张表。

对应界面「导出即所见」：导出内容与界面当前数据同源，不再二次勾选。
"""
from __future__ import annotations

import datetime
import os
import sqlite3

import openpyxl

from tools.engine.boq_check import check_db
from tools.engine.fee_trace import fee_trace
from tools.engine.plan_price import plans_for


def export_pack(project_dir: str, out_path: str | None = None,
                sheets: tuple[str, ...] = ("清单", "组价方案", "体检", "取费依据"),
                profession: str = "建筑工程") -> str:
    db = os.path.join(project_dir, "project.db")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(boq_item)")}
    amt = "ref_amount" if "ref_amount" in cols else "0"
    feat = "feature" if "feature" in cols else "''"
    bills = con.execute(
        f"SELECT code,name,unit,qty,{feat} AS feature,{amt} AS amount FROM boq_item ORDER BY id").fetchall()
    rep = check_db(con)
    proj = con.execute("SELECT name FROM project LIMIT 1").fetchone()
    con.close()
    name = (proj[0] if proj else os.path.basename(project_dir)) or "工程"

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "清单"
    # 覆盖概览（首页顶部三行，交付时自证可用度）
    try:
        from tools.engine.quota_suggest import suggest as _sug
        hist = sug_ok = unpriced = gap = 0
        for b in bills:
            if plans_for(b["code"], limit_sources=1):
                hist += 1
                continue
            cand = _sug(b["code"], b["name"] or "", k=3)
            if any(c.score >= 50 and c.base and c.base > 0 for c in cand):
                sug_ok += 1
            elif any(c.score >= 50 for c in cand):
                unpriced += 1
            else:
                gap += 1
        total = len(bills)
        ws.append(["覆盖概览", "清单 %d 条｜历史套法 %d｜推荐可计价 %d｜有方案缺价 %d｜无方案 %d｜可用率 %.1f%%"
                   % (total, hist, sug_ok, unpriced, gap,
                      100.0 * (hist + sug_ok) / max(total, 1))])
        ws.append([])
    except Exception:
        pass
    want = set(sheets)
    ws.append(["清单编码", "名称", "单位", "工程量", "项目特征", "合价", "方案数"])
    for b in bills:
        n = len(plans_for(b["code"]))
        ws.append([b["code"], b["name"], b["unit"], b["qty"], (b["feature"] or "")[:200],
                   b["amount"], n])

    ws2 = wb.create_sheet("组价方案") if "组价方案" in want else None
    if ws2 is None:
        ws2 = wb.create_sheet("_skip")
        wb.remove(ws2)
        ws2 = None
    if ws2 is not None:
        ws2.append(["清单编码", "名称", "方案序", "来源", "定额子目", "子目名称", "含量", "基价", "小计", "方案直接费"])
    for b in (bills if ws2 is not None else []):
        for i, p in enumerate(plans_for(b["code"]), 1):
            for j, r in enumerate(p.rows):
                ws2.append([b["code"], b["name"], i if j == 0 else "", p.source if j == 0 else "",
                            r.quota, r.name, float(r.content), float(r.base), float(r.cost),
                            float(p.cost) if j == 0 else ""])

    if "体检" in want:
        ws3 = wb.create_sheet("体检")
        ws3.append(["级别", "规则", "清单编码", "说明", "依据"])
        for f in rep.findings:
            ws3.append([f.level, f.rule, f.code, f.message, f.evidence])

    if "取费依据" in want:
        try:
            trace = fee_trace(project_dir, profession)
        except Exception:
            trace = None
        ws4 = wb.create_sheet("取费依据")
        ws4.append(["序号", "费用项", "基数", "费率%", "金额", "说明"])
        if trace:
            for it in trace["items"]:
                ws4.append([it["seq"], it["name"], it["base"] or "", it["rate"] or "",
                            it["amount"], it["note"]])
            ws4.append(["", "合计校验", "", "", trace["sum"],
                        "Σ组成=%s，总造价=%s，差 %s" % (trace["sum"], trace["total"], trace["diff"])])
        else:
            ws4.append(["", "未生成取费追溯", "", "", "",
                        "该工程无可计价定额或费率缺源，按契约不推算"])

    # 说明页：口径声明（版次/可计价/缺口），随文件自证
    try:
        info = wb.create_sheet("说明", 0)
        info.append(["项目", name])
        info.append(["导出时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")])
        info.append(["定额依据", "江西省 2000–2006 序列定额库 + 2017/2023 定额书 OCR（每行标注版次与册页）"])
        info.append(["计价口径", "基价法：定额基价 × 含量；无基价条目不出数，只列缺口"])
        info.append(["2017 定额", "仅总价参考：人工费覆盖率 6%，措施费/规费链不出数"])
        info.append(["清单条数", len(bills)])
        info.append(["使用说明", "「缺口说明」页列出未套上/缺价条目与建议查册，可据此人工补录"])
        info.append([])
    except Exception:
        pass
    # 缺口说明：本工程哪些清单既无历史套法、也无 ≥50 分可计价推荐
    try:
        from tools.engine.quota_suggest import suggest as _sug
        gap_ws = wb.create_sheet("缺口说明")
        gap_ws.append(["清单编码", "名称", "单位", "工程量", "说明", "建议查册"])
        n_gap = 0
        for b in bills:
            if str(b["code"]).startswith("0413"):
                continue
            if plans_for(b["code"], limit_sources=1):
                continue
            cand = _sug(b["code"], b["name"] or "", k=3)
            if any(c.score >= 50 and c.base and c.base > 0 for c in cand):
                continue
            why = ("有候选但定额无基价，需补价" if any(c.score >= 50 for c in cand)
                   else "现有全部定额库均无 ≥50 分候选，需人工套用或补充定额")
            vol_hint = {"0401": "市政2017 第一册 土石方", "0402": "市政2017 第二册 道路",
                        "0403": "市政2017 第三册 桥涵", "0404": "市政2017 第四册 隧道",
                        "0405": "市政2017 第五册 管网", "0406": "市政2017 第六册 水处理",
                        "0407": "市政2017 第七册 生活垃圾", "0408": "市政2017 第八册 路灯",
                        "0409": "市政2017 第九册 钢筋", "0410": "市政2017 第十册 拆除",
                        "0411": "市政2017 第十一册 措施", "01": "房建与装饰(2017)",
                        "02": "房建与装饰(2017)", "03": "通用安装(2017)",
                        "05": "园林绿化(2023)", "08": "通用安装(2017)"}.get(
                str(b["code"])[:4], {"01": "房建与装饰(2017)", "02": "房建与装饰(2017)",
                                     "03": "通用安装(2017)", "05": "园林绿化(2023)"}.get(
                    str(b["code"])[:2], "—"))
            gap_ws.append([b["code"], b["name"], b["unit"], b["qty"], why, vol_hint])
            n_gap += 1
        if n_gap == 0:
            gap_ws.append(["—", "本工程无缺口", "", "", ""])
    except Exception:
        pass
    out = out_path or os.path.join(project_dir, "out",
                                   "导出包_%s.xlsx" % datetime.date.today().strftime("%Y%m%d"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    wb.save(out)
    return out
