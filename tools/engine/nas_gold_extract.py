# -*- coding: utf-8 -*-
"""对 55 个含表-09 的导出件做配对抽取，产出金样本清单（只读原件，转换结果落 _tmp）。

流程：xls → LibreOffice 转 xlsx（_tmp/lo_hits，hash 命名避免同名冲突）→
      extract_nas_pairs.pairs_with_billname_from_book（只读调用，不改源码）
输出：D:\\dsh\\计价软件\\out\\nas_table09_gold_inventory.csv
"""
import csv, hashlib, os, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, r"D:\dsh\计价软件")

from tools.engine import extract_nas_pairs as E   # 只读调用

HITS = r"D:\dsh\计价软件\_tmp\nas_xls_t09.csv"
BASE = r"D:\dsh\计价软件\out\bill_quota_map_nas.csv"
OUT = r"D:\dsh\计价软件\out\nas_table09_gold_inventory.csv"
LO = r"C:\Program Files\LibreOffice\program\soffice.exe"
WORK = r"D:\dsh\计价软件\_tmp\lo_hits"
os.makedirs(WORK, exist_ok=True)

PROF = ("建筑", "装饰", "安装", "市政", "园林", "土建", "人防", "绿化", "仿古")


def prof_of(path):
    name = os.path.basename(path)
    base = os.path.splitext(name)[0]
    for k in PROF:
        if k in base:
            return k
    d = path
    for k in PROF:
        if k in d:
            return k + "(路径)"
    return "未标"


def to_xlsx(p, ext):
    if ext in (".xlsx", ".xlsm"):
        return p
    h = hashlib.sha1(p.encode("utf-8")).hexdigest()[:12]
    dst = os.path.join(WORK, "%s__%s.xlsx" % (h, os.path.splitext(os.path.basename(p))[0]))
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    subprocess.run([LO, "--headless", "--convert-to", "xlsx", "--outdir", WORK, p],
                   capture_output=True, timeout=180)
    # LO 用原文件名输出，改名到 hash 名
    raw = os.path.join(WORK, os.path.splitext(os.path.basename(p))[0] + ".xlsx")
    if os.path.exists(raw):
        if os.path.exists(dst):
            os.remove(dst)
        os.rename(raw, dst)
    return dst if os.path.exists(dst) else ""


old_pairs = set()
with open(BASE, encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        old_pairs.add((r["清单编码"], r["定额编号"]))
print("已有配对 %d 条（%d 清单 / %d 定额）"
      % (len(old_pairs), len({a for a, _ in old_pairs}), len({b for _, b in old_pairs})))

hits = [r for r in csv.DictReader(open(HITS, encoding="utf-8-sig")) if r["含表09"] == "是"]
rows, t0 = [], time.time()
allpairs = {}
for i, r in enumerate(hits, 1):
    p, ext = r["path"], r["ext"].lower()
    xlsx = to_xlsx(p, ext)
    npair = nbill = nquota = novl = 0
    err = ""
    if not xlsx:
        err = "转换失败"
    else:
        try:
            pairs = E.pairs_with_billname_from_book(xlsx)
            npair = len(pairs)
            nbill = len({x[0] for x in pairs})
            nquota = len({x[2] for x in pairs})
            novl = sum(1 for x in pairs if (x[0], x[2]) in old_pairs)
            for x in pairs:
                allpairs.setdefault((x[0], x[2]), set()).add(p)
        except Exception as e:  # noqa: BLE001
            err = e.__class__.__name__
    rows.append([p, ext, r["size"], prof_of(p), r["表09类型"], npair, nbill, nquota, novl,
                 "是" if novl and novl == npair else ("部分" if novl else "否"), err])
    print("  %2d/%d %-6s %-6s pairs=%-4d 清单=%-4d 已覆盖=%-4d %s"
          % (i, len(hits), ext, rows[-1][3], npair, nbill, novl, err), flush=True)

with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["绝对路径", "扩展名", "字节", "专业", "表09类型", "配对条数",
                "清单数", "定额数", "与已有样例重复条数", "是否已被已有样例覆盖", "备注"])
    w.writerows(rows)

print("\n合计：文件 %d，配对 %d（去重 %d），覆盖清单 %d，定额 %d，耗时 %.0fs"
      % (len(rows), sum(r[5] for r in rows), len(allpairs),
         len({a for a, _ in allpairs}), len({b for _, b in allpairs}), time.time() - t0))
print("->", OUT)
