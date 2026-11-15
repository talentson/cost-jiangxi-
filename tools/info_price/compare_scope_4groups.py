# -*- coding: utf-8 -*-
"""四组对照：景德镇市本级 / 景德镇下辖县区 / 其他设区市 / 全省 —— 修正前 vs 修正后。
用法：
  python compare_scope_4groups.py before   # 从当前库（旧城市口径）取 2021-06
  python compare_scope_4groups.py after    # 从重算后的 CSV 取
输出：out\\信息价\\_gate\\四组对照_2021-06.md / .json
"""
import csv, json, os, sqlite3, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")
WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
CSV = os.path.join(WS, "out", "信息价", "csv_2021", "2021-06.v10.csv")
GATE = os.path.join(WS, "out", "信息价", "_gate")
sys.path.insert(0, os.path.join(WS, "tools", "info_price"))
from city_scope import norm_city

GROUPS = ["CITY_市本级", "COUNTY_县区", "OTHER_其他设区市", "PROVINCE_全省", "UNKNOWN"]


def jz_group(city, parent):
    s, p = norm_city(city, parent)
    if s == "CITY_市本级":
        return "CITY_市本级" if city.startswith("景德镇") else "OTHER_其他设区市"
    if s == "COUNTY_县区":
        return "COUNTY_县区" if (parent or "").startswith("景德镇") else "OTHER_其他设区市"
    return s


def from_db():
    con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    rows = con.execute("""select city, '', price from info_price where issue='2021-06'""").fetchall()
    con.close()
    return rows


def from_csv():
    out = []
    for r in csv.DictReader(open(CSV, encoding="utf-8-sig")):
        try:
            p = float(r["价格"]) if r.get("价格") else 0.0
        except ValueError:
            p = 0.0
        out.append((r.get("城市", ""), r.get("城市上级", ""), p))
    return out


def stat(rows):
    g = defaultdict(lambda: [0, 0.0])
    for city, parent, price in rows:
        k = jz_group(city, parent)
        g[k][0] += 1
        g[k][1] += float(price or 0)
    return g


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else "before"
    rows = from_db() if phase == "before" else from_csv()
    g = stat(rows)
    res = {k: dict(rows=g[k][0], sum_price=round(g[k][1], 2)) for k in GROUPS}
    jp = os.path.join(GATE, "四组对照_2021-06.json")
    data = json.load(open(jp, encoding="utf-8")) if os.path.exists(jp) else {}
    data[phase] = res
    data["note"] = "抬头：A10 605 条与 25.6% 覆盖率作废；金额=Σ单价（元，仅量级参照，非合计造价）"
    json.dump(data, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("[%s] 2021-06 四组：" % phase)
    for k in GROUPS:
        print("  %-14s 行 %5d  Σ单价 %14.2f" % (k, res[k]["rows"], res[k]["sum_price"]))
    if "before" in data and "after" in data:
        lines = ["# 四组对照（2021-06 城市口径修正前后）", "",
                 "> **A10 605 条与 25.6% 覆盖率作废**（旧口径把上饶/九江县区价写成景德镇分市价）。",
                 "> 金额 = Σ单价（元），仅作量级参照，不是合计造价。", "",
                 "| 组 | 修正前行数 | 修正后行数 | 行数差 | 修正前Σ单价 | 修正后Σ单价 |", "|---|---|---|---|---|---|"]
        for k in GROUPS:
            b, a = data["before"].get(k, {}), data["after"].get(k, {})
            lines.append("| %s | %d | %d | %+d | %.2f | %.2f |"
                         % (k, b.get("rows", 0), a.get("rows", 0), a.get("rows", 0) - b.get("rows", 0),
                            b.get("sum_price", 0), a.get("sum_price", 0)))
        mp = os.path.join(GATE, "四组对照_2021-06.md")
        open(mp, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("->", mp)
    return 0


if __name__ == "__main__":
    sys.exit(main())

