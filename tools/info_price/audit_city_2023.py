# -*- coding: utf-8 -*-
"""2023–26 横版列位抽检：每期 10 行，核「库内 city 价」=「原图该城市列的值」。
用中点分格取词（与 2021 校验器同一判据），按块/词位置判重。
用法：python audit_city_2023.py 2023-06-01 2024-06-03 2025-06-04 2026-06-05
输出：_gate/列位校验_<期>.csv + 控制台一致率
"""
import csv, glob, os, random, re, sys
sys.stdout.reconfigure(encoding="utf-8")
import pymupdf
WS = r"D:\dsh\计价软件"
BASE = r"D:\文档\个人知识库\sources\江西造价信息\files\各期常用材料价格参考信息"
SRC = os.path.join(WS, "out", "信息价", "csv_v3")
GATE = os.path.join(WS, "out", "信息价", "_gate")
CITY = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]


def find_pdf(issue):
    d = next(os.path.join(BASE, n) for n in os.listdir(BASE) if n.startswith(issue))
    return os.path.join(d, next(f for f in os.listdir(d) if f.lower().endswith(".pdf")))


def split_cell(t):
    """并词拆分（只对已知并词生效，纯数字一律不动）：
      '150'       → ('', '150')       纯数字不动
      '150.00'    → ('', '150.00')    纯数字不动
      'm³150'     → ('m³', '150')
      't17100.00' → ('t', '17100.00')
      '15013%'    → ('', '150')       价+税率并词
    其余无法确定 → ('', '')（视为无效，交给 LOCATE_AMBIGUOUS/未定位）"""
    s = str(t).strip().replace(" ", "")
    if not s:
        return "", ""
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return "", s                                    # 纯数字：原样，不清洗
    m = re.fullmatch(r"(t|kg|m³|m²|m2|m3|m|千块|套|块|个|只|吨|米)(\d+(?:\.\d+)?)", s, re.I)
    if m:
        u, v = m.group(1), m.group(2)
        return (u, v) if u and v else ("", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(\d{1,2})%", s)     # 价+税率并词：有两种拆法 → 不猜，报歧义
    if m:
        return "AMBIG", ""
    return "", s                                          # 其它：原样返回，不拆


def selftest_split():
    """4 必过 + 1 必报歧义（Chief 2026-11-11）"""
    cases = [("150", "", "150"), ("150.00", "", "150.00"), ("m³150", "m³", "150"),
             ("t17100.00", "t", "17100.00"), ("15013%", "AMBIG", "")]
    bad = 0
    for t, eu, ev in cases:
        u, v = split_cell(t)
        ok = (u == eu and v == ev)
        print("  %s %-12r → 单位=%-5r 价=%-10r（期望 %r / %r）" % ("PASS" if ok else "FAIL", t, u, v, eu, ev))
        bad += 0 if ok else 1
    print("SPLIT_SELFTEST=%s" % ("PASS" if bad == 0 else "FAIL"))
    return bad


def run(prefix, nrows=10):
    p = next(x for x in glob.glob(os.path.join(SRC, "*.csv")) if os.path.basename(x).startswith(prefix))
    issue = os.path.basename(p)[:-4]
    rows = [r for r in csv.DictReader(open(p, encoding="utf-8-sig")) if r.get("布局") == "横版全省"]
    rnd = random.Random(hash(prefix) & 0xffff)
    sample = rnd.sample(rows, min(nrows, len(rows)))
    doc = pymupdf.open(find_pdf(prefix))
    out = []
    for r in sample:
        page = doc[int(r["页码"]) - 1]
        words = page.get_text("words")
        hdr = {w[4]: (w[0] + w[2]) / 2 for w in words if w[4] in CITY}
        nm = (r["材料名称"] or "")[:4]
        spec = (r["规格型号"] or "").strip()
        cands = [w for w in words if nm and nm in w[4] and w[1] > 90]
        hit = None
        amb = False
        for c in cands:
            yc = (c[1] + c[3]) / 2
            band_txt = "".join(w[4] for w in words if abs((w[1] + w[3]) / 2 - yc) < 8)
            if not spec or spec.replace(" ", "")[:6] in band_txt.replace(" ", ""):
                hit = c
                break
        if hit is None and len(cands) > 1:
            amb = True
        ok, why = False, ""
        if amb:
            why = "LOCATE_AMBIGUOUS(同名多规格 %d 行)" % len(cands)
        elif hit and r["城市"] in hdr:
            xs = sorted(hdr.items(), key=lambda kv: kv[1])
            names = [k for k, _ in xs]; poss = [v for _, v in xs]
            i = names.index(r["城市"])
            L = (poss[i - 1] + poss[i]) / 2 if i > 0 else poss[i] - 35
            R = (poss[i] + poss[i + 1]) / 2 if i < len(poss) - 1 else poss[i] + 60
            yc = (hit[1] + hit[3]) / 2
            band = [w for w in words if abs((w[1] + w[3]) / 2 - yc) < 8]
            cell = [w for w in band if L <= (w[0] + w[2]) / 2 <= R]
            raw = [w[4].strip() for w in cell if w[4].strip()]
            vals = []
            for t in raw:
                _u, v = split_cell(t)
                if v and re.fullmatch(r"\d+(?:\.\d+)?", v):
                    vals.append(v)
            if len(vals) > 1:
                why = "LOCATE_AMBIGUOUS(%s)" % "/".join(vals[:3])
            else:
                try:
                    ok = abs(float(vals[0]) - float(r["价格"])) < 0.011 if vals else False
                except ValueError:
                    ok = False
                why = "cell=%r 库内=%s" % (vals[0] if vals else "", r["价格"])
        else:
            why = "未定位"
        out.append(dict(期次=issue, 页码=r["页码"], 城市=r["城市"], 材料名称=r["材料名称"],
                        规格=r["规格型号"], 单位=r["单位"], 库内价=r["价格"],
                        是否一致="一致" if ok else "不一致", 原因=why))
    doc.close()
    op = os.path.join(GATE, "列位校验_%s.csv" % issue[:10])
    with open(op, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    okn = sum(1 for x in out if x["是否一致"] == "一致")
    print("%-12s 一致 %2d/%2d（%.0f%%）-> %s" % (prefix, okn, len(out), 100.0 * okn / len(out), os.path.basename(op)))
    for x in out:
        if x["是否一致"] != "一致":
            print("    ✗ p%s %-14s %-4s %s" % (x["页码"], x["材料名称"][:14], x["城市"], x["原因"][:60]))
    return okn, len(out)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(1 if selftest_split() else 0)
    tot_ok = tot_n = 0
    for pre in sys.argv[1:]:
        a, b = run(pre)
        tot_ok += a; tot_n += b
    print("\n合计 %d/%d（%.0f%%）" % (tot_ok, tot_n, 100.0 * tot_ok / tot_n if tot_n else 0))

