# -*- coding: utf-8 -*-
"""量化「归一化规则里『去括号内容』」对 2004 借价口径的风险（回应 Chief 质疑）。

问题：01 §20.5 的归一化含「去括号内容」。若两条名称只差括号里的参数（运距/规格），去括号会误判同名，
      把不同子目的基价借过来。
做法：安装2004(az2005)、装饰2004(zs2005/tj2005) 逐编号配对，比较三种归一化：
  A 原样相同；B 完整归一化（含去括号，§20.5 现行）；C 保守归一化（不去括号，只归一空格/标点/全半角/大小写）。
  B 有 C 没有 = 「去括号」单独贡献的配对；逐条按括号内容分类：
    无害·册号 / 无害·计量单位 / 无害·计价说明 / 危险·参数类括号（运距/埋深/檐高/厚度/直径/规格/Φ/N km）/ 待人工判

输出：out\\engine\\借价_去括号风险清单.csv（全部 B-C 配对 + 分类 + 处置）
只读三库。复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\38_check_normalization_risk.py
"""
import csv
import io
import re
import sqlite3
import sys
import pathlib
from collections import Counter, defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(r"D:\dsh\计价软件")

PUNCT = set(" ·、，；：-—/_,;:()（）【】[]")
BRACKET = re.compile(r"[（(【\[][^）)】\]]*[）)】\]]")
PARAM = re.compile(r"运距|埋深|檐高|高度|深度|厚度|直径|规格|Φ|φ|[0-9.]+\s*km")
UNIT = re.compile(r"^[0-9.]*\s*(?:m2|m3|套|台|个|元|t|km|m|根|组|块|座|樘|付|对|只|件|处|项)$", re.I)
BOOKNO = re.compile(r"第[一二三四五六七八九十百]+册")


def norm_base(s):
    s = (s or "").strip()
    for a, b in (("×", "x"), ("*", "x"), ("＊", "x"), ("～", "~"), ("〜", "~")):
        s = s.replace(a, b)
    s = re.sub(r"\s+", "", s)
    s = s.replace("M", "m")
    s = "".join(ch for ch in s if ch not in PUNCT)
    return s.lower()


def norm_strip(s):
    return norm_base(BRACKET.sub("", s or ""))


def classify(gname):
    m = BRACKET.search(gname or "")
    inner = m.group(0)[1:-1].strip() if m else ""
    if not inner:
        return "无括号/非括号差异"
    if BOOKNO.search(inner):
        return "无害·册号"
    if UNIT.match(inner):
        return "无害·计量单位"
    if any(k in inner for k in ("系数", "计取", "按")):
        return "无害·计价说明"
    if PARAM.search(inner):
        return "危险·参数类括号"
    return "待人工判"


BOOKS = {
    "安装(2004)": ("江西省安装工程消耗量定额及单位估价表(2004)", ["az2005"]),
    "装饰(2004)": ("江西省建筑装饰装修工程消耗量定额及统一基价表(2004)", ["zs2005", "tj2005"]),
}


def main():
    gld = sqlite3.connect(str(BASE / "out" / "gld.sqlite"))
    jx = sqlite3.connect(str(BASE / "out" / "jiangxi.sqlite"))
    sj = defaultdict(list)
    for lib, code, name, price in jx.execute(
            "select 库,编号,名称,基价 from norm_sjms where 库 in ('az2005','zs2005','tj2005')"):
        sj[(lib, code)].append((name, price))

    all_rows, summary = [], {}
    for label, (book, libs) in BOOKS.items():
        rows = gld.execute("select code,name from norm_item where book=?", (book,)).fetchall()
        cnt = Counter()
        flips = []
        for code, name in rows:
            cands = []
            for lib in libs:
                cands += sj.get((lib, code), [])
            if not cands:
                cnt["无同编号"] += 1
                continue
            cnt["有同编号"] += 1
            names = [c[0] for c in cands]
            if any((name or "").strip() == (s or "").strip() for s in names):
                cnt["A"] += 1
            b = any(norm_strip(name) == norm_strip(s) for s in names)
            c = any(norm_base(name) == norm_base(s) for s in names)
            if b:
                cnt["B"] += 1
            if c:
                cnt["C"] += 1
            if b and not c:
                best = min(names, key=lambda s: abs(len(s or "") - len(name or "")))
                flips.append((code, name, best, classify(name)))
        cat = Counter(f[3] for f in flips)
        summary[label] = {"子目": len(rows), "计数": dict(cnt), "去括号贡献": len(flips),
                          "括号分类": dict(cat)}
        print("=" * 90)
        print("%s 子目 %d  有同编号 %d  A %d / B %d / C %d  去括号贡献 %d"
              % (label, len(rows), cnt["有同编号"], cnt["A"], cnt["B"], cnt["C"], len(flips)))
        print("   括号分类:", dict(cat))
        for f in flips:
            if f[3].startswith("危险") or f[3] == "待人工判":
                print("   [%s] %-10s 广联达=%-40s sjms=%s" % (f[3], f[0], (f[1] or "")[:40], (f[2] or "")[:40]))
        for code, gname, sname, cls in flips:
            all_rows.append({"分册": label, "编号": code, "广联达名称": gname, "sjms名称": sname,
                             "括号分类": cls,
                             "处置": ("人工复核，不自动借价" if cls.startswith("危险")
                                    else ("可豁免" if cls.startswith("无害") else "抽样人工判"))})
    dest = BASE / "out" / "engine" / "借价_去括号风险清单.csv"
    with open(dest, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)
    print("\n合计 B-C 配对 %d 条 -> %s" % (len(all_rows), dest))
    print("汇总:", summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
