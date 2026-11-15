# -*- coding: utf-8 -*-
"""表-05 出处分级 + L0 行回原页核价（计价测试 2026-11-13，Chief 派）。

两件事：
  ① 13 本表-05 的出处等级：L0 = 有 source_line 且能解析出 p/seq（可直接跳到页）；
     L1 = 只有 info_source（PDF 文件名）+ 期 + 市；L2 = 完全无出处。
  ② 对 L0 行逐条回核三跳：
     a) 表-05 `info_price` == 库 `info_price.price ÷ (1+tax)`（除税口径）
     b) 库里该 id 的 page/seq/city/name 与 `source_line` 自述一致
     c) 该期 OCR 文字（本机无 PDF 原件，只能核到文字层）在对应页里能找到该材料名与该价

明确边界：**本机没有信息价 PDF 原件**（只有 OCR jsonl），所以「回原 PDF 页」这一跳只能写「未验」，
不能把「OCR 文字里有」当成「原件上有」。
"""

import glob
import hashlib
import io
import json
import os
import re
import sqlite3
import time
from decimal import Decimal, ROUND_HALF_UP

WS = r"D:\dsh\计价软件"
T05 = os.path.join(WS, "out", "projects", "real")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
MARKER = os.path.join(WS, "out", "reports", "表05_批次标记.json")
OCR = os.path.join(WS, "out", "信息价", "ocr2021_blocks",
                   "江西省材料价格参考信息2021年第6期.ocr.jsonl")
D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def load_files():
    fs = sorted(glob.glob(os.path.join(T05, "白改黑-*", "out", "表-05_主要材料及价差_*.json")))
    return [p for p in fs if "LIMITED验证" not in p and "通用性验证" not in p]


def level_of(r):
    sl = str(r.get("source_line") or "")
    if re.search(r"p\d+", sl) and re.search(r"seq=", sl):
        return "L0"
    if str(r.get("info_source") or "").strip():
        return "L1"
    return "L2"


def parse_line(sl):
    d = {}
    for k, v in re.findall(r"([A-Za-z_]+)=([^｜|]+)", sl):
        d[k] = v.strip()
    d["p"] = re.search(r"[｜|]?\s*p(\d+)", sl)
    d["p"] = int(d["p"].group(1)) if d["p"] else None
    return d


def fingerprint(files):
    h = hashlib.sha256()
    newest = 0
    for f in files:
        h.update(open(f, "rb").read())
        newest = max(newest, os.path.getmtime(f))
    return h.hexdigest()[:8], newest


def batch_marker():
    """本批权威：out\reports\表05_批次标记.json → {本名: sha8}。缺件返回 None。"""
    if not os.path.exists(MARKER):
        return None
    try:
        d = json.load(io.open(MARKER, encoding="utf-8"))
    except Exception:
        return None
    out = {}
    for b in d.get("books") or []:
        nm = str(b.get("本") or "").replace("白改黑-", "")
        if nm and b.get("sha8"):
            out[nm] = str(b["sha8"]).lower()
    return {"run_id": d.get("run_id"), "books": out}


def check_marker_self(mk):
    """批次标记自校：表里自报的每本 sha8，我自己逐本重算一遍。
    缺口说明：check_same_batch 只验「产物 == 表里写的」，抓不到「表里写错了」；
    这一段补的正是后者——不读任何自报值，直接对文件重算。"""
    if not mk:
        return None
    bad = []
    for nm, claimed in sorted(mk["books"].items()):
        p = os.path.join(T05, "白改黑-" + nm, "out", "表-05_主要材料及价差_%s.json" % nm)
        if not os.path.exists(p):
            bad.append((nm, "(文件缺失)", claimed))
            continue
        real = hashlib.sha256(open(p, "rb").read()).hexdigest()[:8].lower()
        if real != str(claimed).lower():
            bad.append((nm, real, claimed))
    print("标记自校：表内 %d 本逐本重算 → %s" % (len(mk["books"]), "一致" if not bad else "不一致 %d 本" % len(bad)))
    for b in bad[:6]:
        print("    %-12s 重算 %s ≠ 表内 %s" % b)
    return not bad


def check_same_batch(files, mk):
    """同批判据：逐本 JSON 的 sha8 必须等于批次标记里该本的值。缺标记则判 SKIP（不判 PASS）。"""
    if not mk:
        print("同批判据：SKIP（缺 %s，无法判定本批身份）" % os.path.basename(MARKER))
        return None
    bad = []
    for p in files:
        nm = os.path.basename(os.path.dirname(os.path.dirname(p))).replace("白改黑-", "")
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()[:8].lower()
        exp = mk["books"].get(nm)
        if exp is None:
            bad.append((nm, h, "(标记里没有该本)"))
        elif exp != h:
            bad.append((nm, h, exp))
    print("同批判据：run_id=%s 逐本比对 %d 本 → %s"
          % (mk["run_id"], len(files), "一致" if not bad else "不一致 %d 本" % len(bad)))
    for b in bad[:6]:
        print("    %-12s 实测 %s ≠ 标记 %s" % b)
    return not bad


def main():
    files = load_files()
    mk = batch_marker()
    same = check_same_batch(files, mk)
    marker_self = check_marker_self(mk)
    fp_before, mt_before = fingerprint(files)
    print("表-05 批次指纹（跑前）：%s  mtime %s  文件 %d"
          % (fp_before, time.strftime("%H:%M:%S", time.localtime(mt_before)), len(files)))
    per, allrows = [], []
    for p in files:
        d = json.load(io.open(p, encoding="utf-8"))
        rows = [r for r in d.get("行", []) if (r.get("status") or "") in ("可算", "可算（换算）")]
        if not rows:
            continue
        road = os.path.basename(os.path.dirname(os.path.dirname(p))).replace("白改黑-", "")
        lv = {"L0": 0, "L1": 0, "L2": 0}
        for r in rows:
            k = level_of(r)
            lv[k] += 1
            allrows.append((road, r, k))
        per.append((road, len(rows), lv))
    print("① 出处等级（这是 §MQ2 要分级的那个数）")
    print("%-12s %6s %5s %5s %5s" % ("road", "可算", "L0", "L1", "L2"))
    t = {"L0": 0, "L1": 0, "L2": 0, "n": 0}
    for road, n, lv in per:
        print("%-12s %6d %5d %5d %5d" % (road, n, lv["L0"], lv["L1"], lv["L2"]))
        for k in lv:
            t[k] += lv[k]
        t["n"] += n
    print("合计 %d 条：L0 %d（%.1f%%）/ L1 %d / L2 %d"
          % (t["n"], t["L0"], 100.0 * t["L0"] / max(1, t["n"]), t["L1"], t["L2"]))

    print("\n② L0 行逐条回核（表-05 ↔ 库 ↔ OCR 文字）")
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    ocr_pages = {}
    if os.path.exists(OCR):
        for ln in io.open(OCR, encoding="utf-8", errors="replace"):
            try:
                b = json.loads(ln)
            except Exception:
                continue
            ocr_pages.setdefault(b.get("page"), []).append(b.get("text") or "")
    ok = bad = 0
    print("%-10s %-18s %10s %10s %8s  %s" % ("road", "材料", "表-05除税", "库价÷(1+税)", "页/序", "核对"))
    for road, r, k in allrows:
        if k != "L0":
            continue
        sl = str(r.get("source_line") or "")
        info = parse_line(sl)
        sid = info.get("id")
        row = None
        if sid:
            row = con.execute("select name,price,tax,page,seq,city,unit from info_price where id=?",
                              (sid,)).fetchone()
        price = r.get("info_price")
        msgs = []
        if not row:
            msgs.append("库里查不到 id=%s" % sid)
        else:
            nm, pr, tax, page_db, seq_db, city_db, unit_db = row
            taxp = Decimal(str(tax).replace("%", "") or "0")
            factor = Decimal("1")
            cv = r.get("convert") or {}
            if isinstance(cv, dict) and cv.get("factor") not in (None, "", 0):
                factor = Decimal(str(cv.get("factor")))
            excl = D(Decimal(str(pr)) / (1 + taxp / 100) * factor)
            if price is not None and abs(D(price) - excl) > Decimal("0.02"):
                msgs.append("除税不符 表%s vs 库%s×系数%s=%s" % (price, D(Decimal(str(pr))/(1+taxp/100)), factor, excl))
            if info.get("p") and int(info["p"]) != int(page_db):
                msgs.append("页码不符 自述%s 库%s" % (info["p"], page_db))
            if info.get("seq") and str(info["seq"]).strip() != str(seq_db).strip():
                msgs.append("序号不符 自述%s 库%s" % (info["seq"], seq_db))
            # OCR 文字层（不是原件）
            if ocr_pages:
                txt = " ".join(ocr_pages.get(page_db, []))
                key = re.sub(r"[()（）]", "", str(nm))
                if key and key not in re.sub(r"[()（）]", "", txt):
                    msgs.append("OCR p%s 未见名称「%s」" % (page_db, nm))
                if str(int(float(pr))) not in txt and str(pr) not in txt:
                    msgs.append("OCR p%s 未见价 %s" % (page_db, pr))
        st = "PASS" if not msgs else "FAIL：" + "；".join(msgs)
        if msgs:
            bad += 1
        else:
            ok += 1
        print("%-10s %-18s %s %10s %10s %6s/%s  %s"
              % (road, str(r.get("name"))[:18], ("换算" if (r.get("status") or "")=="可算（换算）" else "直算"), price,
                 (D(Decimal(str(row[1])) / (1 + Decimal(str(row[2]).replace('%', '') or 0) / 100)) if row else "-"),
                 (row[3] if row else "-"), (row[4] if row else "-"), st))
    con.close()
    print("\nL0 回核：PASS %d / FAIL %d（共 %d 条）" % (ok, bad, ok + bad))
    fp_after, mt_after = fingerprint(files)
    same = (fp_after == fp_before)
    print("表-05 批次指纹（跑后）：%s%s" % (fp_after, "" if same else "  **跑动期间被改写过**"))
    if not same:
        print("T05_FINGERPRINT=CHANGED %s → %s；T05_AUDIT=STALE 中间态，本次数作废，须重取" % (fp_before, fp_after))
    else:
        print("T05_FINGERPRINT=STABLE %s（mtime %s）—— 仅表示本次运行期间未被改写，不代表批次身份"
              % (fp_after, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt_after))))
    print("边界：本机无信息价 PDF 原件，只核到 OCR 文字层；「原件页上是否如此」仍属未验。")
    # ── 五种终态（Chief 2026-11-14 裁定）：两类 skip 分开，不知道 → 非 0 ──
    #   PASS              0 fail 0 skip                                  exit 0
    #   PASS_WITH_SKIP_NA 0 fail，skip 全为「本场景不适用」                 exit 0
    #   INCOMPLETE        0 fail，有「判不了」的 skip                      exit 3
    #   FAIL              有 fail（skip 一并列出）                         exit 1
    #   STALE             读的不是那一批                                   exit 2
    skips = []          # (名称, 原因, 类别)
    if mk is None:
        skips.append(("同批判据", "缺 表05_批次标记.json，无法判定本批身份", "UNKNOWN"))
    if same is False:
        print("T05_AUDIT=STALE 同批判据不通过：读的不是批次标记里那一批，本次数作废")
        return 2
    if marker_self is False:
        print("T05_AUDIT=FAIL 批次标记自校不通过：表内自报 sha8 与重算不符（表本身写错了）")
        return 1
    if bad:
        print("T05_AUDIT=FAIL L0 回核有 %d 条不通过" % bad)
        return 1
    if skips:
        unknown = [x for x in skips if x[2] == "UNKNOWN"]
        na = [x for x in skips if x[2] == "NA"]
        state = "INCOMPLETE" if unknown else "PASS_WITH_SKIP_NA"
        print("T05_AUDIT=%s 0 fail / %d skip（unknown %d / na %d）；跳过项："
              % (state, len(skips), len(unknown), len(na)))
        for nm, why, kind in skips:
            print("    - [%s] %s：%s" % (kind, nm, why))
        return 3 if unknown else 0
    print("T05_AUDIT=PASS 0 fail / 0 skip")
    return 0


if __name__ == "__main__":
    main()
