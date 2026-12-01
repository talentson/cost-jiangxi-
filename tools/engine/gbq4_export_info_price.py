import os, sys, csv, sqlite3, glob, collections
sys.stdout.reconfigure(encoding="utf-8")

INFO_DIR = r"D:\dsh\计价软件\out\信息价"
LIB = "file:D:/dsh/计价软件/out/gbq4_library.sqlite?mode=ro"
OUT_CSV = r"D:\dsh\计价软件\out\信息价_南昌2012_挂接定额.csv"
OUT_DB = r"D:\dsh\计价软件\out\gbq4_info_price.sqlite"
OUT_LABOR = r"D:\dsh\计价软件\out\人工费调整_各期.csv"

PFX_NC = "_定额库_江西2004序列定额_信息价_南昌_"
PFX_LAB = "_定额库_"
P = os.path.join(INFO_DIR, PFX_NC + "南昌2012年2月价格信息__Resource.csv")
REL = os.path.join(INFO_DIR, PFX_NC + "Resource__SingleResRelation.csv")
CAT = os.path.join(INFO_DIR, PFX_NC + "Resource__ResCatalog.csv")
RES = os.path.join(INFO_DIR, PFX_NC + "Resource__Resource.csv")

for p in (P, REL, CAT):
    assert os.path.exists(p), p

price = {r["InfoResCode"]: r for r in csv.DictReader(open(P, encoding="utf-8-sig"))}
rels = list(csv.DictReader(open(REL, encoding="utf-8-sig")))
cats = list(csv.DictReader(open(CAT, encoding="utf-8-sig")))
print("价格条目:", len(price), " 关系:", len(rels), " 材料目录:", len(cats))

lib = sqlite3.connect(LIB, uri=True)
res_by_code = {}
for book, code, name, unit, pr in lib.execute("SELECT book,res_code,name,unit,price FROM resources"):
    res_by_code.setdefault(code, []).append((book, name, unit, pr))
lib.close()
print("定额库人材机索引:", len(res_by_code))

rows = []
hit = 0
for r in rels:
    ic = r["InfoResCode"]
    pr = price.get(ic)
    if not pr:
        continue
    mr = pr.get("MarketRate", "")
    try:
        mrf = float(mr) if mr not in ("", None) else None
    except Exception:
        mrf = None
    try:
        uf = float(r.get("UnitFactor") or 1.0)
    except Exception:
        uf = 1.0
    conv = round(mrf * uf, 6) if mrf is not None else None
    nc = r["NormDBResCode"]
    cand = res_by_code.get(nc)
    if cand:
        hit += 1
        for book, name, unit, basep in cand:
            suspect = "基价存疑" if (basep is not None and basep > 50000) else ""
            diff = round(conv - basep, 4) if (conv is not None and basep is not None) else ""
            rows.append({
                "信息价编号": ic, "信息价原值": mrf, "换算系数": uf, "换算后单价": conv,
                "定额库": book.split(" / ")[-1] if " / " in book else book,
                "定额人材机编号": nc, "定额名称": name, "规格/单位": unit,
                "定额基价": basep, "价差": diff, "备注": suspect,
            })
    else:
        rows.append({
            "信息价编号": ic, "信息价原值": mrf, "换算系数": uf, "换算后单价": conv,
            "定额库": "", "定额人材机编号": nc, "定额名称": "", "规格/单位": "",
            "定额基价": "", "价差": "", "备注": "未匹配到定额人材机",
        })

print("挂接行:", len(rows), " 命中关系:", hit, "/", len(rels), " = %.1f%%" % (100.0 * hit / max(1, len(rels))))

# 唯一化
seen = set()
uniq = []
for r in rows:
    k = (r["信息价编号"], r["定额库"], r["定额人材机编号"])
    if k in seen:
        continue
    seen.add(k)
    uniq.append(r)
print("去重后:", len(uniq))

with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()))
    w.writeheader()
    w.writerows(uniq)

# 人工费调整汇总
lab_rows = []
for p in sorted(glob.glob(os.path.join(INFO_DIR, "_定额库_*人工费调整_人工费调整*.csv"))):
    seq = os.path.basename(p).split("_")[2]
    doc = os.path.basename(p).replace("__Resource.csv", "").split("_")[-1]
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        lab_rows.append({
            "定额序列": seq, "文件": doc, "信息价编号": r.get("InfoResCode", ""),
            "人工单价(元/工日)": r.get("MarketRate", ""), "备注": r.get("Remark", ""),
        })
for p in sorted(glob.glob(os.path.join(INFO_DIR, "_定额库_江西人防2013*人防工程人工工资标准*.csv"))):
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        lab_rows.append({
            "定额序列": "江西人防2013序列定额", "文件": "江西省人防工程人工工资标准（2018）",
            "信息价编号": r.get("InfoResCode", ""),
            "人工单价(元/工日)": r.get("MarketRate", ""), "备注": r.get("Remark", ""),
        })
with open(OUT_LABOR, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["定额序列", "文件", "信息价编号", "人工单价(元/工日)", "备注"])
    w.writeheader()
    w.writerows(lab_rows)
print("人工费调整行:", len(lab_rows))

# sqlite
for _p in (OUT_DB, OUT_DB + "-journal"):
    if os.path.exists(_p):
        try:
            os.remove(_p)
        except Exception as e:
            print("clean warn", _p, e)
con = sqlite3.connect(OUT_DB)
con.execute("PRAGMA journal_mode=OFF")
con.execute("PRAGMA synchronous=OFF")
con.execute("PRAGMA temp_store=MEMORY")
for _t in ("price_item", "price_map", "res_catalog", "price_linked", "labor_adjust"):
    con.execute("DROP TABLE IF EXISTS %s" % _t)
con.commit()
con.execute("""CREATE TABLE price_item(
  id INTEGER PRIMARY KEY, info_code TEXT, res_id INTEGER,
  market_rate REAL, remark TEXT, is_supply_rate TEXT)""")
con.execute("""CREATE TABLE price_map(
  id INTEGER PRIMARY KEY, info_code TEXT, info_res_id INTEGER,
  norm_code TEXT, norm_db_id INTEGER, norm_res_id INTEGER,
  unit_factor REAL, is_default TEXT)""")
con.execute("""CREATE TABLE res_catalog(
  id INTEGER PRIMARY KEY, cat_id INTEGER, pid INTEGER, name TEXT, code TEXT, ord INTEGER)""")
con.execute("""CREATE TABLE price_linked(
  id INTEGER PRIMARY KEY, info_code TEXT, market_rate REAL, unit_factor REAL,
  conv_price REAL, book TEXT, norm_code TEXT, name TEXT, spec TEXT,
  base_price REAL, diff REAL, note TEXT)""")
con.execute("""CREATE TABLE labor_adjust(
  id INTEGER PRIMARY KEY, seq TEXT, doc TEXT, info_code TEXT, wage REAL, remark TEXT)""")

for r in price.values():
    try:
        mr = float(r.get("MarketRate") or 0)
    except Exception:
        mr = None
    con.execute("INSERT INTO price_item(info_code,res_id,market_rate,remark,is_supply_rate) VALUES(?,?,?,?,?)",
                (r.get("InfoResCode"), r.get("ResID"), mr, r.get("Remark"), r.get("IsSupplyRate")))
for r in rels:
    def f(k, t=str):
        v = r.get(k, "")
        try:
            return t(v) if v not in ("", None) else None
        except Exception:
            return None
    con.execute("INSERT INTO price_map(info_code,info_res_id,norm_code,norm_db_id,norm_res_id,unit_factor,is_default) VALUES(?,?,?,?,?,?,?)",
                (r.get("InfoResCode"), f("InfoResID", int), r.get("NormDBResCode"),
                 f("NormDBID", int), f("NormResID", int), f("UnitFactor", float), r.get("IsDefault")))
for r in cats:
    con.execute("INSERT INTO res_catalog(cat_id,pid,name,code,ord) VALUES(?,?,?,?,?)",
                (int(r["ResCatalogID"]) if r.get("ResCatalogID", "").isdigit() else None,
                 int(r["PID"]) if r.get("PID", "").isdigit() else None,
                 r.get("Description"), r.get("Code"),
                 int(r["Order"]) if r.get("Order", "").isdigit() else None))
for r in uniq:
    con.execute("INSERT INTO price_linked(info_code,market_rate,unit_factor,conv_price,book,norm_code,name,spec,base_price,diff,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (r["信息价编号"], r["信息价原值"], r["换算系数"], r["换算后单价"], r["定额库"],
                 r["定额人材机编号"], r["定额名称"], r["规格/单位"], r["定额基价"],
                 r["价差"] if r["价差"] != "" else None, r["备注"]))
for r in lab_rows:
    try:
        w = float(r["人工单价(元/工日)"]) if r["人工单价(元/工日)"] not in ("", None) else None
    except Exception:
        w = None
    con.execute("INSERT INTO labor_adjust(seq,doc,info_code,wage,remark) VALUES(?,?,?,?,?)",
                (r["定额序列"], r["文件"], r["信息价编号"], w, r["备注"]))
con.commit()
con.execute("CREATE INDEX ix_pl_code ON price_linked(info_code)")
con.execute("CREATE INDEX ix_pl_norm ON price_linked(norm_code)")
con.commit()

for t in ("price_item", "price_map", "res_catalog", "price_linked", "labor_adjust"):
    print("  %-14s %d 行" % (t, con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]))
con.close()
print("\nCSV:", OUT_CSV, os.path.getsize(OUT_CSV), "B")
print("CSV:", OUT_LABOR, os.path.getsize(OUT_LABOR), "B")
print("DB :", OUT_DB, os.path.getsize(OUT_DB), "B")
