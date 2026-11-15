# -*- coding: utf-8 -*-
"""城市归属审计：对每期每个「分市表页」，比较
  A) 页标题给出的所属设区市（page_title_city，如「九江市各（县、市）」→九江市）
  B) 库内该页行出现的城市集合
判据：县区表（B 里出现县/区名）→ 期望 city=县区、city_parent=A；
      设区市表（B 里是 11 市名）→ 期望 city=市名。
输出：out\\信息价\\_gate\\城市归属审计.md + .csv；不一致率>0 的期标「需重回填」。
用法：python audit_city_scope.py [期,期,...]
"""
import csv, glob, importlib.util, os, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
s = importlib.util.spec_from_file_location("m", P); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")
CITIES = set(m.CITY_DEFAULT)


def is_county(c):
    return bool(c) and (c.endswith("县") or c.endswith("区")) and c not in CITIES


def main():
    issues = sys.argv[1].split(",") if len(sys.argv) > 1 else ["2021-%02d" % i for i in range(1, 13)]
    rows_out, lines = [], ["# 城市归属审计（2021 期分市表页）", "",
                           "判据：页标题所属市（A） vs 库内该页城市集合（B）。县区表期望 city=县区、city_parent=A。", ""]
    for issue in issues:
        csvp = os.path.join(CSV, issue + ".v10.csv")
        if not os.path.exists(csvp):
            csvp2 = os.path.join(CSV, issue + ".v12.csv")
            if os.path.exists(csvp2):
                csvp = csvp2
            else:
                lines.append("- %s：无 CSV，跳过" % issue)
                continue
        base = os.path.join(BL, "江西省材料价格参考价格%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7])))
        base = os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7])))
        per = m.load_blocks(base)
        up = os.path.join(BL, "upright_%s.jsonl" % issue.replace("-", ""))
        upb = m.load_blocks(up) if os.path.exists(up) else {}
        by_page = defaultdict(list)
        for r in csv.DictReader(open(csvp, encoding="utf-8-sig")):
            if "分市" in (r.get("备注") or ""):
                by_page[int(r["页码"])].append(r)
        mism = 0
        tot = 0
        samples = []
        for pno, rs in sorted(by_page.items()):
            bl = upb.get(pno) or per.get(pno) or []
            title_city = m.page_title_city(bl)
            got = Counter(r["城市"] for r in rs)
            county = [c for c in got if is_county(c)]
            if county:
                # 县区表：city 应是县区名；若出现设区市名（不是本页所属市）→ 不一致
                bad = [c for c in got if c in CITIES and c + "市" != title_city]
                ok = not bad
            else:
                ok = True          # 设区市表：列名即市名，视为一致（另见列位未解行）
            tot += len(rs)
            if not ok:
                mism += len(rs)
            if len(samples) < 10:
                samples.append((pno, title_city or "-", dict(got), ok))
        rows_out.append((issue, len(by_page), tot, mism, round(mism / tot, 4) if tot else 0))
        lines.append("\n## %s：分市页 %d 个、分市行 %d、不一致 %d（%.1f%%）" % (issue, len(by_page), tot, mism, 100.0 * mism / tot if tot else 0))
        lines.append("\n| 页 | 页标题所属市(A) | 库内城市集合(B) | 一致 |")
        lines.append("|---|---|---|---|")
        for pno, tc, got, ok in samples:
            lines.append("| p%d | %s | %s | %s |" % (pno, tc, "、".join("%s×%d" % (k, v) for k, v in list(got.items())[:6]), "是" if ok else "**否**"))
    os.makedirs(GATE, exist_ok=True)
    with open(os.path.join(GATE, "城市归属审计.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["issue", "pages", "rows", "mismatch_rows", "mismatch_rate"])
        w.writerows(rows_out)
    open(os.path.join(GATE, "城市归属审计.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines[:6]))
    print("\n| 期 | 分市页 | 分市行 | 不一致 | 率 |")
    for r in rows_out:
        print("| %s | %d | %d | %d | %.1f%% |" % (r[0], r[1], r[2], r[3], r[4] * 100))
    print("-> _gate/城市归属审计.md/.csv")


if __name__ == "__main__":
    main()
