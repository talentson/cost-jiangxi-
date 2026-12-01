import os, sys, re, io, csv, zipfile, sqlite3, glob, collections
sys.stdout.reconfigure(encoding="utf-8")

B = r"D:\Program Files (x86)\GrandSoft\数据库\江西"
CHM = r"D:\dsh\计价软件\out\chm"
OUT_RPT = r"D:\dsh\计价软件\out\报表模板清单.csv"
OUT_GSP = r"D:\dsh\计价软件\out\取费程序结构字典.csv"
OUT_DB = r"D:\dsh\计价软件\out\gbq4_meta.sqlite"

# ---------- 1. 报表模板 ----------
rpts = []
for root, ds, fs in os.walk(B):
    for f in fs:
        if f.lower().endswith(".rpt"):
            rpts.append(os.path.join(root, f))
rpts.sort()
print("RPT:", len(rpts))

rpt_rows = []
fail = 0
for p in rpts:
    rel = os.path.relpath(p, B)
    grp = rel.split(os.sep)[1] if os.sep in rel else ""
    name = os.path.splitext(os.path.basename(p))[0]
    meta = {"Name": "", "Version": "", "Type": "", "Description": ""}
    try:
        z1 = zipfile.ZipFile(p)
        for n in z1.namelist():
            inner = z1.read(n)
            if inner[:2] != b"PK":
                continue
            z2 = zipfile.ZipFile(io.BytesIO(inner))
            for m in z2.namelist():
                d = z2.read(m)
                if d[:5] == b"<?xml":
                    s = d.decode("utf-8", "replace")
                    for k in meta:
                        mm = re.search(r'\b%s="([^"]*)"' % k, s)
                        if mm:
                            meta[k] = mm.group(1)
                    break
            break
    except Exception as e:
        fail += 1
    rpt_rows.append({
        "报表组": grp, "文件名": name, "报表名称": meta["Name"] or name,
        "类型": meta["Type"], "版本": meta["Version"], "说明": meta["Description"],
        "相对路径": rel, "字节": os.path.getsize(p),
    })
print("解析失败:", fail)

with open(OUT_RPT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rpt_rows[0].keys()))
    w.writeheader()
    w.writerows(rpt_rows)

print("\n=== 按报表组 ===")
for g, n in collections.Counter(r["报表组"] for r in rpt_rows).most_common():
    print("  %-24s %4d" % (g, n))
print("\n=== 按类型 ===")
for g, n in collections.Counter(r["类型"] for r in rpt_rows).most_common():
    print("  Type=%-6s %4d" % (g or "(空)", n))

# ---------- 2. GSPModel 结构字典 ----------
gsp_files = []
for root, ds, fs in os.walk(B):
    for f in fs:
        if f.lower().endswith((".zyfy", ".gsp", ".csx", ".dj", ".fy", ".qtf", ".tbl", ".lxf", ".dlf")):
            gsp_files.append(os.path.join(root, f))
gsp_files.sort()

RE_TAB = re.compile(r"(?is)<o:Table\b.*?</o:TableSchema>")
RE_NAME = re.compile(r"<a:Name>([^<]*)</a:Name>")
RE_DISP = re.compile(r"<a:DisplayName>([^<]*)</a:DisplayName>")
RE_CATA = re.compile(r"<a:Catalog>([^<]*)</a:Catalog>")
RE_FIELD = re.compile(r"(?is)<o:FieldSchema\b.*?</o:FieldSchema>")
RE_FNAME = re.compile(r"<a:FieldName>([^<]*)</a:FieldName>")
RE_FDISP = re.compile(r"<a:DisplayName>([^<]*)</a:DisplayName>")
RE_FTYPE = re.compile(r"<a:DataType>([^<]*)</a:DataType>")
RE_LOOKUP = re.compile(r"<a:LookupTableName>([^<]*)</a:LookupTableName>")

gsp_rows = []
xml_files = 0
bin_files = 0
for p in gsp_files:
    raw = open(p, "rb").read()
    if not (raw[:5] == b"<?xml" or raw[:3] == b"\xef\xbb\xbf"):
        bin_files += 1
        continue
    xml_files += 1
    s = raw.decode("utf-8-sig", "replace")
    rel = os.path.relpath(p, B)
    ext = os.path.splitext(p)[1].lower()
    kind = os.path.basename(os.path.dirname(p))
    for m in RE_TAB.finditer(s):
        seg = m.group(0)
        nms = RE_NAME.findall(seg)
        disp = RE_DISP.findall(seg)
        cata = RE_CATA.findall(seg)
        tname = nms[0] if nms else ""
        tdisp = disp[0] if disp else ""
        tcata = cata[0] if cata else ""
        for fm in RE_FIELD.finditer(seg):
            fseg = fm.group(0)
            fn = RE_FNAME.findall(fseg)
            fd = RE_FDISP.findall(fseg)
            ft = RE_FTYPE.findall(fseg)
            lk = RE_LOOKUP.findall(fseg)
            gsp_rows.append({
                "文件类型": ext, "语义目录": kind, "相对路径": rel,
                "表名": tname, "表显示名": tdisp, "表分类": tcata,
                "字段名": fn[0] if fn else "", "字段显示名": fd[0] if fd else "",
                "数据类型": ft[0] if ft else "", "引用表": lk[0] if lk else "",
            })

with open(OUT_GSP, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["文件类型", "语义目录", "相对路径", "表名", "表显示名", "表分类", "字段名", "字段显示名", "数据类型", "引用表"])
    w.writeheader()
    w.writerows(gsp_rows)

print("\nGSP 类文件:", len(gsp_files), " 明文XML:", xml_files, " 加密二进制:", bin_files)
print("结构行:", len(gsp_rows))
print("\n=== 表清单（去重） ===")
seen = {}
for r in gsp_rows:
    seen.setdefault((r["表名"], r["表显示名"]), 0)
    seen[(r["表名"], r["表显示名"])] += 1
for (t, d), n in sorted(seen.items(), key=lambda x: -x[1])[:40]:
    print("  %-28s %-24s %5d 字段行" % (t[:28], d[:24], n))

# ---------- 3. sqlite ----------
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
con.execute("""CREATE TABLE rpt_template(id INTEGER PRIMARY KEY, grp TEXT, fname TEXT, report_name TEXT,
  rtype TEXT, ver TEXT, descr TEXT, relpath TEXT, bytes INTEGER)""")
con.execute("""CREATE TABLE gsp_schema(id INTEGER PRIMARY KEY, ext TEXT, kind TEXT, relpath TEXT,
  table_name TEXT, table_disp TEXT, table_catalog TEXT, field_name TEXT, field_disp TEXT,
  dtype TEXT, lookup_table TEXT)""")
con.executemany("INSERT INTO rpt_template(grp,fname,report_name,rtype,ver,descr,relpath,bytes) VALUES(?,?,?,?,?,?,?,?)",
                [(r["报表组"], r["文件名"], r["报表名称"], r["类型"], r["版本"], r["说明"], r["相对路径"], r["字节"]) for r in rpt_rows])
con.executemany("INSERT INTO gsp_schema(ext,kind,relpath,table_name,table_disp,table_catalog,field_name,field_disp,dtype,lookup_table) VALUES(?,?,?,?,?,?,?,?,?,?)",
                [(r["文件类型"], r["语义目录"], r["相对路径"], r["表名"], r["表显示名"], r["表分类"], r["字段名"], r["字段显示名"], r["数据类型"], r["引用表"]) for r in gsp_rows])
con.commit()
con.execute("CREATE INDEX ix_gsp_tab ON gsp_schema(table_name)")
con.commit()
for t in ("rpt_template", "gsp_schema"):
    print("  %-14s %d 行" % (t, con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]))
con.close()
print("\nCSV:", OUT_RPT, os.path.getsize(OUT_RPT), "B")
print("CSV:", OUT_GSP, os.path.getsize(OUT_GSP), "B")
print("DB :", OUT_DB, os.path.getsize(OUT_DB), "B")
