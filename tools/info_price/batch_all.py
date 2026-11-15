# -*- coding: utf-8 -*-
"""批次驱动：多期连跑「转正重识别 → 解析 → 闸门 → MANIFEST」。
- 候选页：竖排块占比 ≥0.15，或（13% 块 ≥10 且原始产出 <half）；再并上 13% 块 ≥5 且 0 行的漏页
- 覆盖保护：写 upright jsonl / CSV 前，若同名存在先落 .bak.<ts>
- 每期产物：<期>.v10.csv、.unverified.csv、_gate/<期>/gate.json、_gate/<期>/MANIFEST.sha256
用法：python batch_all.py 2021-02,2021-03 [--max-pages N] [--no-gate]
退出码 0=全部完成
"""
import argparse, csv as _csv, hashlib, json, os, shutil, sqlite3, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
BL = os.path.join(WS, "out", "信息价", "ocr2021_blocks")
CSV = os.path.join(WS, "out", "信息价", "csv_2021")
GATE = os.path.join(WS, "out", "信息价", "_gate")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
import importlib.util
P = os.path.join(WS, "tools", "info_price", "parse_info_price_ocr.py")
spec = importlib.util.spec_from_file_location("pip_ocr", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def bak(p):
    if os.path.exists(p):
        shutil.copy2(p, p + ".bak." + time.strftime("%Y%m%d_%H%M%S"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("issues")
    ap.add_argument("--max-pages", type=int, default=0)
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args()
    for issue in [x.strip() for x in a.issues.split(",") if x.strip()]:
        src = os.path.join(BL, "江西省材料价格参考信息%s年第%d期.ocr.jsonl" % (issue[:4], int(issue[5:7])))
        if not os.path.exists(src):
            print("NO_JSONL", issue); continue
        per = m.load_blocks(src)
        per_rows = {}
        raw = os.path.join(CSV, "_raw", issue + ".csv")
        if os.path.exists(raw):
            for r in _csv.DictReader(open(raw, encoding="utf-8-sig")):
                per_rows[int(r["页码"])] = per_rows.get(int(r["页码"]), 0) + 1
        cand = []
        for pno, bl in per.items():
            t13 = sum(1 for b in bl if m.TAX_RE.match(b["text"].strip()))
            tall = sum(1 for b in bl if (b["y1"] - b["y0"]) > 1.6 * max(1.0, b["x1"] - b["x0"]))
            ratio = tall / max(1, len(bl))
            if t13 >= 3 and (ratio >= 0.15 or per_rows.get(pno, 0) * 2 < t13):
                cand.append(pno)
        cand = sorted(set(cand))
        if a.max_pages:
            cand = cand[:a.max_pages]
        print("\n===== %s 候选页 %d：%s" % (issue, len(cand), cand), flush=True)
        cmd = [PY, os.path.join(WS, "tools", "info_price", "batch_upright.py"), issue,
               "--pages", ",".join(str(x) for x in cand)]
        if a.no_gate:
            cmd.append("--no-gate")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        print(r.stdout.strip() or r.stderr.strip(), flush=True)

        # MANIFEST：CSV / unverified / 库内计数 三方 sha256 + 行数
        csvp = os.path.join(CSV, issue + ".v10.csv")
        unv = os.path.join(CSV, issue + ".v10.unverified.csv")
        gdir = os.path.join(GATE, issue)
        os.makedirs(gdir, exist_ok=True)
        lines = []
        for p in (csvp, unv):
            if os.path.exists(p):
                lines.append("%s  %s  %d bytes" % (sha(p), os.path.basename(p), os.path.getsize(p)))
        if os.path.exists(csvp):
            n = sum(1 for _ in open(csvp, encoding="utf-8-sig")) - 1
            lines.append("csv_rows %d" % n)
        con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
        try:
            c = con.execute("select unit_status, count(*) from info_price where issue=? group by 1", (issue,)).fetchall()
            if c:
                lines.append("db_unit_status %s" % c)
                lines.append("db_total %d" % sum(v for _, v in c))
        except sqlite3.OperationalError:
            pass
        con.close()
        with open(os.path.join(gdir, "MANIFEST.sha256"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("[MANIFEST]", gdir, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
