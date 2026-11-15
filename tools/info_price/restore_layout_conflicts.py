# -*- coding: utf-8 -*-
"""冲突行改判：不物理删，恢复入库并置 usable=0 + conflict_flag='LAYOUT_V0x'。
同时出 6 组逐组明细（含 差%、是否仅档位更细）。
用法：python restore_layout_conflicts.py
"""
import csv, glob, os, sqlite3, sys
sys.path.insert(0, os.path.join(r"D:\dsh\计价软件", "tools", "info_price"))
sys.stdout.reconfigure(encoding="utf-8")
from city_scope import norm_city

WS = r"D:\dsh\计价软件"
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
CN = os.path.join(WS, "out", "信息价", "_gate", "layout_conflict")
SRC = os.path.join(WS, "out", "信息价", "csv_v2")


def parse_prices(s):
    out = []
    for x in s.strip("[]").split(","):
        x = x.strip().strip("'\"")
        try:
            out.append(round(float(x), 2))
        except ValueError:
            pass
    return out


con = sqlite3.connect(DB)
cur = con.cursor()
cols = {r[1] for r in cur.execute("pragma table_info(info_price)")}
if "conflict_flag" not in cols:
    cur.execute("alter table info_price add column conflict_flag text")

rows_detail, ins = [], 0
idx = 0
for p in sorted(glob.glob(os.path.join(CN, "*.csv"))):
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        idx += 1
        flag = "LAYOUT_V%02d" % idx
        hp, vp = parse_prices(r["横版价"]), parse_prices(r["竖版价"])
        # 明细：取最近的两价算差
        diff = None
        if hp and vp:
            a, b = min(hp), min(vp)
            diff = round((b - a) / a * 100, 2) if a else None
        # 是否只是档位更细：同名同规格同单位下，竖版价有多个而横版单值，且横版值落在竖版区间内
        spec_issue = "档位更细" if (len(vp) > len(hp) and hp and min(vp) <= min(hp) <= max(vp)) else "同物不同价"
        rows_detail.append(dict(conflict_flag=flag, period=r["期号"][:10], issue=r["期号"], city=r["城市"],
                                name=r["材料名称"], spec=r["规格"], unit=r["单位"],
                                横版价="/".join(str(x) for x in hp), 横版页=r["横版页"],
                                竖版价="/".join(str(x) for x in vp), 竖版页=r["竖版页"],
                                差百分=diff, 判定=spec_issue))
        # 恢复入库（横版、竖版各一条，usable=0）
        src_csv = os.path.join(SRC, r["期号"] + ".csv")
        if not os.path.exists(src_csv):
            continue
        for row in csv.DictReader(open(src_csv, encoding="utf-8-sig")):
            if (row.get("城市", "") != r["城市"] or row.get("材料名称", "") != r["材料名称"]
                    or (row.get("规格型号") or "") != (r["规格"] or "")
                    or (row.get("单位") or "") != (r["单位"] or "")):
                continue
            try:
                pr = round(float(row.get("价格") or 0), 2)
            except ValueError:
                continue
            if pr not in hp + vp:
                continue
            s, par = norm_city(row.get("城市", ""), "")
            cur.execute("""insert into info_price(issue,year,month,page,seq,name,spec,unit,city,price,tax,src_pdf,
                            unit_status,level,price_scope,city_parent,unit_src,usable,conflict_flag,period)
                           select ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?
                           where not exists (select 1 from info_price where issue=? and page=? and name=?
                                             and ifnull(spec,'')=? and ifnull(unit,'')=? and city=?
                                             and abs(ifnull(price,0)-?)<0.011)""",
                        (row["期号"], row.get("年", ""), row.get("月", ""), int(row.get("页码") or 0),
                         row.get("序号", ""), row.get("材料名称", ""), row.get("规格型号", ""),
                         row.get("单位", ""), row.get("城市", ""), pr, row.get("税率", ""),
                         row.get("来源PDF", ""),
                         "VERIFIED" if row.get("单位") else "UNVERIFIED",
                         1 if row.get("单位") else 0, s, par,
                         row.get("布局", ""), flag, None,
                         row["期号"], int(row.get("页码") or 0), row.get("材料名称", ""),
                         row.get("规格型号", ""), row.get("单位", ""), row.get("城市", ""), pr))
            ins += cur.rowcount
con.commit()
print("恢复入库 %d 行（usable=0, conflict_flag 已标）" % ins)
print("全库 usable=1 行数 %d；usable=0 行数 %d"
      % (cur.execute("select count(*) from info_price where ifnull(usable,1)=1").fetchone()[0],
         cur.execute("select count(*) from info_price where usable=0").fetchone()[0]))
print("\n== 6 组冲突逐组明细 ==")
print("%-12s %-6s %-18s %-14s %-4s %-16s %-16s %8s %s"
      % ("flag", "city", "name", "spec", "unit", "横版价(页)", "竖版价(页)", "差%", "判定"))
for d in rows_detail:
    print("%-12s %-6s %-18s %-14s %-4s %-16s %-16s %8s %s"
          % (d["conflict_flag"], d["city"], d["name"][:18], d["spec"][:14], d["unit"],
             "%s(p%s)" % (d["横版价"], d["横版页"]), "%s(p%s)" % (d["竖版价"], d["竖版页"]),
             d["差百分"], d["判定"]))
p = os.path.join(WS, "out", "信息价", "_gate", "横竖版冲突_逐组明细.csv")
with open(p, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows_detail[0].keys())); w.writeheader(); w.writerows(rows_detail)
print("\n->", p)
# 全库材料种数
n_all = cur.execute("select count(*) from (select distinct name, spec, unit from info_price)").fetchone()[0]
n_inuse = cur.execute("select count(*) from (select distinct name, spec, unit from info_price where ifnull(usable,1)=1)").fetchone()[0]
print("\n全库去重材料种数（name+spec+unit）：%d（其中 usable=1 口径 %d）" % (n_all, n_inuse))
con.close()
