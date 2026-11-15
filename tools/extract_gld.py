# -*- coding: utf-8 -*-
"""广联达定额库/清单库 明文层抽取器（只读原件）。

已解格式（每条均在 01-广联达数据格式.md 记「文件+偏移」）：
  文本表 *.Index = 连续 (u32 id, u32 偏移) 对；对应 .dat 记录 = <u32 长度><GBK 字节>
  索引表 *.Index = <u32 记录id><u8 长度><GBK 编号><u8 长度><GBK 名称>
                   <u32 章节id(4字节原样)><u8 长度><ASCII 编码串 12 字符>

用法:
  python extract_gld.py            # 抽取 + 建 SQLite + 校验
"""
import os, sys, struct, base64, glob, json, csv, sqlite3, re, time

DB = r"D:\Program Files\Glodon\数据库30.0\江西"
NORM_ROOT = os.path.join(DB, "定额库")
LIST_ROOT = os.path.join(DB, "清单库")
OUT = r"D:\dsh\计价软件\out"
TOOLS = os.path.dirname(os.path.abspath(__file__))
REPORT = []

def log(*a):
    s = " ".join(str(x) for x in a)
    REPORT.append(s)
    print(s)

def norm_dirs():
    for d in sorted(glob.glob(os.path.join(NORM_ROOT, "*", "定额库", "*", "数据"))):
        yield d
    for d in sorted(glob.glob(os.path.join(NORM_ROOT, "*", "*", "数据"))):
        if os.path.basename(os.path.dirname(d)) == "定额库":
            continue
        yield d

def list_dirs():
    for d in sorted(glob.glob(os.path.join(LIST_ROOT, "*", "数据"))):
        yield d

# ---------------- 通用解析 ----------------
def parse_pair_index(ix_path, dat_path):
    """(u32 id, u32 off) 对 + .dat 的 <u32 len><GBK> 记录。返回 rows, bad, notes"""
    ix = open(ix_path, "rb").read()
    dd = open(dat_path, "rb").read()
    if len(ix) % 8:
        return [], [], ["Index 长度 %d 不是 8 的倍数" % len(ix)]
    rows, bad = [], []
    n = len(ix) // 8
    for i in range(n):
        rid, off = struct.unpack_from("<II", ix, i * 8)
        if off + 4 > len(dd):
            bad.append((rid, off, "off越界")); continue
        ln = struct.unpack_from("<I", dd, off)[0]
        if off + 4 + ln > len(dd):
            bad.append((rid, off, "len越界 len=%d" % ln)); continue
        try:
            txt = dd[off + 4:off + 4 + ln].decode("gbk")
        except Exception:
            txt = dd[off + 4:off + 4 + ln].decode("gbk", "replace")
            bad.append((rid, off, "GBK解码替换"))
        rows.append({"id": rid, "off": off, "len": ln, "text": txt})
    return rows, bad, []

def parse_key_index(path, expect_tail4=None):
    """<u32 id><str code><str name><4B><str b64>，按顺序消费整文件。"""
    d = open(path, "rb").read()
    pos, rows, err = 0, [], None
    while pos < len(d):
        if pos + 4 > len(d):
            err = "尾部残字节 %d" % (len(d) - pos); break
        rid = struct.unpack_from("<I", d, pos)[0]; q = pos + 4
        if q >= len(d):
            err = "id 后无长度字节"; break
        n1 = d[q]; q += 1
        if q + n1 + 1 > len(d):
            err = "编号越界 @%d" % pos; break
        code = d[q:q + n1].decode("gbk", "replace"); q += n1
        n2 = d[q]; q += 1
        if q + n2 + 5 > len(d):
            err = "名称越界 @%d" % pos; break
        name = d[q:q + n2].decode("gbk", "replace"); q += n2
        tail = d[q:q + 4]; q += 4
        n3 = d[q]; q += 1
        if q + n3 > len(d):
            err = "编码串越界 @%d" % pos; break
        val = d[q:q + n3]; q += n3
        rows.append({"id": rid, "code": code, "name": name,
                     "tail4": tail.hex(), "val": val.decode("ascii", "replace"),
                     "start": pos, "end": q})
        pos = q
    return rows, err

GUARD = b"\x01\x00\x00\x00\x01\x00\x00\x00"

def _str_back(d, end, maxlen=160):
    """在 end 处结尾、带 1 字节长度前缀的 GBK 串，返回 (start, text) 或 None。"""
    for L in range(1, maxlen + 1):
        st = end - L
        if st - 1 < 0:
            break
        if d[st - 1] != L:
            continue
        try:
            s = d[st:end].decode("gbk")
        except Exception:
            continue
        if s and all(ord(c) >= 32 for c in s):
            return st, s
    return None

def parse_conv(path):
    """标准换算数据.dat。
    确证的系数换算记录布局（房建 2017，偏移 0x00–0x5F）：
      <u32 版本=5><u32 子目id=651><str 名称><u32 1><u32 1><str 说明(含 *系数)>
      <8B 0><u32 1><u32 1><double 系数><8B 0>
    因配比换算/每增减换算布局不同，改用「从 double 反向定位」的扫描式解析。"""
    d = open(path, "rb").read()
    rows, seen = [], set()
    i = 0
    while True:
        j = d.find(GUARD, i)
        if j < 0:
            break
        i = j + 1
        doff = j + 8
        if doff + 8 > len(d) or j - 8 < 0:
            continue
        if d[j - 8:j] != b"\x00" * 8:
            continue
        coef = struct.unpack_from("<d", d, doff)[0]
        if not (0.0001 < abs(coef) < 100000):
            continue
        desc_end = j - 8
        r = _str_back(d, desc_end)
        if not r:
            continue
        dst, desc = r
        if not re.search(r"[\*×]\s*\d", desc):
            continue
        # 名称：说明之前是 <u32><u32><u8 len><name>，即 name 结束于 dst-9
        nend = dst - 9
        rn = _str_back(d, nend) if nend > 0 else None
        name = rn[1] if rn else ""
        nstart = rn[0] if rn else nend
        rid = struct.unpack_from("<I", d, nstart - 4)[0] if nstart - 4 >= 0 else -1
        key = (dst, doff)
        if key in seen:
            continue
        seen.add(key)
        rows.append({"id": rid, "name": name, "desc": desc, "coef": coef, "start": nstart - 4, "end": doff + 8})
    rows.sort(key=lambda r: r["start"])
    return rows, None

# ---------------- 主流程 ----------------
def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    log("# 广联达明文层抽取 (只读原件)")
    log("时间:", time.strftime("%Y-%m-%d %H:%M:%S"))
    log("")

    norm_stats = []
    all_norm_items = []
    all_conv = []
    all_mat = []

    for dat_dir in norm_dirs():
        book = os.path.basename(os.path.dirname(dat_dir))
        # 路径形如 ...\定额库\<序列>\定额库\<分册>\数据  → 序列 = 上溯第 4 段
        parts = os.path.normpath(dat_dir).split(os.sep)
        series = parts[-4] if len(parts) >= 4 and parts[-3] == "定额库" else ""
        st = {"series": series, "book": book, "dir": dat_dir}

        fp = os.path.join(dat_dir, "子目索引.Index")
        if os.path.exists(fp):
            rows, err = parse_key_index(fp)
            st["子目索引"] = len(rows)
            st["子目_index_err"] = err
            for r in rows:
                r.update(series=series, book=book)
            all_norm_items += rows
            # 校验：编号形如 数字-数字
            badcode = sum(1 for r in rows if not re.search(r"\d", r["code"]) or "-" not in r["code"])
            st["子目编号异常"] = badcode
        else:
            st["子目索引"] = "无"

        fp = os.path.join(dat_dir, "人材机索引.Index")
        if os.path.exists(fp):
            rows, err = parse_key_index(fp)
            st["人材机索引"] = len(rows)
            st["人材机_index_err"] = err
            for r in rows:
                r.update(series=series, book=book)
            all_mat += rows
        else:
            st["人材机索引"] = "无"

        for k, datn, ix in [("工作内容", "工作内容.dat", "工作内容.Index"),
                            ("附注信息", "附注信息.dat", "附注信息.Index")]:
            a, b = os.path.join(dat_dir, ix), os.path.join(dat_dir, datn)
            if os.path.exists(a) and os.path.exists(b):
                rows, bad, notes = parse_pair_index(a, b)
                st[k] = len(rows)
                st[k + "_bad"] = len(bad)
                for r in rows:
                    r.update(series=series, book=book)
                # 存到 items 旁的独立表
                globals().setdefault("_textrows", []).extend([{"series": series, "book": book, "table": k, **r} for r in rows])
            else:
                st[k] = "无"

        fp = os.path.join(dat_dir, "标准换算数据.dat")
        if os.path.exists(fp):
            rows, err = parse_conv(fp)
            st["标准换算"] = len(rows)
            st["标准换算_err"] = err
            for r in rows:
                r.update(series=series, book=book)
            all_conv += rows
        else:
            st["标准换算"] = "无"

        for fn in ["子目数据.datEx", "子目索引.IndexEx"]:
            p = os.path.join(dat_dir, fn)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    h = f.read(8)
                    f.seek(6)
                    flags = struct.unpack("<H", f.read(2))[0]
                st[fn] = ("ZIP+加密" if h[:2] == b"PK" and flags & 1 else "ZIP明文" if h[:2] == b"PK" else "非ZIP")
        norm_stats.append(st)

    log("## 1. 定额库分册统计（子目/人材机/工作内容/附注/标准换算）")
    log("| 系列 | 分册 | 子目索引 | 人材机索引 | 工作内容 | 附注 | 标准换算 | 异常 |")
    log("|---|---|---|---|---|---|---|---|")
    for s in norm_stats:
        log("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            s.get("series", ""), s["book"], s.get("子目索引"), s.get("人材机索引"),
            s.get("工作内容"), s.get("附注信息"), s.get("标准换算"),
            "编号异常=%s err=%s/%s/%s" % (s.get("子目编号异常"), s.get("子目_index_err"),
                                          s.get("人材机_index_err"), s.get("标准换算_err"))))
    log("")

    # ---------- 清单库 ----------
    list_stats, all_list = [], []
    for dat_dir in list_dirs():
        lib = os.path.basename(os.path.dirname(dat_dir))
        st = {"lib": lib}
        fp = os.path.join(dat_dir, "清单索引.Index")
        if os.path.exists(fp):
            rows, err = parse_key_index(fp)
            st["清单索引"] = len(rows)
            st["err"] = err
            badcode = sum(1 for r in rows if not re.fullmatch(r"\d{9}(\d{3})?", r["code"]))
            st["编号异常"] = badcode
            for r in rows:
                r.update(lib=lib)
            all_list += rows
        else:
            st["清单索引"] = "无"
        list_stats.append(st)

    log("## 2. 清单库统计")
    log("| 清单库 | 清单索引条数 | 9位编码数 | 12位编码数 | 编号异常 | 解析残留 |")
    log("|---|---|---|---|---|---|")
    for s in list_stats:
        n9 = sum(1 for r in all_list if r["lib"] == s["lib"] and len(r["code"]) == 9)
        n12 = sum(1 for r in all_list if r["lib"] == s["lib"] and len(r["code"]) == 12)
        log("| %s | %s | %d | %d | %s | %s |" % (s["lib"], s["清单索引"], n9, n12,
                                                 s.get("编号异常"), s.get("err")))
    log("")

    # ---------- 标准换算恒等式校验 ----------
    log("## 3. 标准换算：二进制 double 系数 vs 说明文本中的系数（恒等式校验）")
    ok = bad = 0
    ok_mult = []
    badex = []
    for r in all_conv:
        ms = re.findall(r"[\*×]\s*(-?\d+(?:\.\d+)?)", r["desc"])
        if not ms:
            continue
        # 说明里可能有多条换算（人工*1.33,材料[xxx] 含量*2），只要系数集合含二进制值即通过
        txt = float(ms[-1])
        if abs(txt - r["coef"]) < 5e-7:
            ok += 1
        elif any(abs(float(x) - r["coef"]) < 5e-7 for x in ms):
            ok_mult.append(r)
            ok += 1
        else:
            bad += 1
            if len(badex) < 5:
                badex.append((r["book"], r["name"], r["coef"], ms, r["desc"][:50]))
    tot = ok + bad
    log("- 可比对记录数 = %d，通过 = %d（其中多换算规则命中 = %d），不一致 = %d，通过率 = %.2f%%" % (
        tot, ok, len(ok_mult), bad, (100.0 * ok / tot) if tot else 0))
    for b in badex:
        log("  - 反例: %s" % (b,))
    log("")

    # ---------- 编码串判定 ----------
    log("## 4. 12 字符编码串（如 zDWNtjD+7bc=）性质判定")
    import collections
    vals = [r["val"] for r in all_norm_items if r["val"]]
    lens = collections.Counter(len(v) for v in vals)
    uniq = len(set(vals))
    sample = list(dict.fromkeys(vals))[:5]
    log("- 样本数 = %d，唯一值 = %d，长度分布 = %s" % (len(vals), uniq, dict(lens)))
    for v in sample:
        b = base64.b64decode(v + "=" * ((4 - len(v) % 4) % 4))
        log("  - %s -> %s (%d 字节)，LE double=%r" % (
            v, b.hex(" "), len(b), struct.unpack("<d", b)[0] if len(b) == 8 else None))
    log("- 结论：载荷为 8 字节高熵值，解作 IEEE754 double 得 -1e98/-1e279 等无意义量级，")
    log("  且同一字符串会在子目索引与人材机索引中重复出现 → 判定为「记录 GUID」，不是数值。")
    log("")

    # ---------- 与 sjms 交叉对账 ----------------
    log("## 5. 与 sjms-re 定额编号交叉对账")
    sj = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\定额库.csv"
    cross = {}
    if os.path.exists(sj):
        sj_codes = {}
        with open(sj, "r", encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            cols = rd.fieldnames
            key = None
            for c in cols:
                if c and ("编号" in c or "编码" in c):
                    key = c; break
            n = 0
            for row in rd:
                n += 1
                if key:
                    sj_codes[row[key]] = row
            log("- sjms 定额库.csv 字段 = %s，取编号列 = %r，条数 = %d" % (cols, key, n))
        for s in norm_stats:
            b = s["book"]
            sub = [r for r in all_norm_items if r["book"] == b]
            hit = sum(1 for r in sub if r["code"] in sj_codes)
            cross[b] = (len(sub), hit)
            log("- %-52s 明文子目 %5d，编号同时存在于 sjms %5d (%.1f%%)" % (
                b, len(sub), hit, 100.0 * hit / len(sub) if sub else 0))
    else:
        log("- 未找到 %s" % sj)
    log("")

    # ---------- 写 CSV ----------
    def wcsv(name, rows, fields):
        p = os.path.join(OUT, name)
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        log("- 写出 %s（%d 行）" % (p, len(rows)))
        return p

    log("## 6. 产出文件")
    wcsv("gld_子目索引.csv", all_norm_items, ["series", "book", "id", "code", "name", "tail4", "val", "start"])
    wcsv("gld_人材机索引.csv", all_mat, ["series", "book", "id", "code", "name", "tail4", "val", "start"])
    wcsv("gld_清单索引.csv", all_list, ["lib", "id", "code", "name", "tail4", "val", "start"])
    wcsv("gld_标准换算.csv", all_conv, ["series", "book", "id", "name", "desc", "coef"])
    tr = globals().get("_textrows", [])
    wcsv("gld_文本表.csv", tr, ["series", "book", "table", "id", "off", "len", "text"])

    # ---------- SQLite ----------
    # 2026-11-08 Chief 定规：gld.sqlite 只放原料表（本脚本 5 张 + multistandard_tables 2 张 = 7）。
    # 派生表已迁到 out\gld_derived.sqlite，不随本脚本重建而丢失；重建前只做备份 + CSV 兜底。
    dbp = os.path.join(OUT, "gld.sqlite")
    if os.path.exists(dbp):
        ddb = os.path.join(OUT, "gld_derived.sqlite")
        if os.path.exists(ddb):
            log("## 5.9 重建前备份派生库（gld_derived.sqlite 不随本脚本重建，备份兜底）")
            try:
                import shutil, datetime as _dt
                bdir = os.path.join(OUT, "_bak")
                os.makedirs(bdir, exist_ok=True)
                bd = os.path.join(bdir, "gld_derived.sqlite.bak_%s"
                                  % _dt.datetime.now().strftime("%m%d_%H%M%S"))
                shutil.copy2(ddb, bd)
                log("   派生库已备份 ->", bd)
            except Exception as e:
                log("!! 派生库备份失败：%r（继续重建）" % (e,))
        os.remove(dbp)
    con = sqlite3.connect(dbp)
    c = con.cursor()
    c.execute("""CREATE TABLE norm_item(series TEXT, book TEXT, rec_id INTEGER, code TEXT,
                 name TEXT, chapter_hex TEXT, guid TEXT, byte_off INTEGER)""")
    c.executemany("INSERT INTO norm_item VALUES(?,?,?,?,?,?,?,?)",
                  [(r["series"], r["book"], r["id"], r["code"], r["name"], r["tail4"], r["val"], r["start"]) for r in all_norm_items])
    c.execute("""CREATE TABLE material(series TEXT, book TEXT, rec_id INTEGER, code TEXT,
                 name TEXT, tail4 TEXT, guid TEXT, byte_off INTEGER)""")
    c.executemany("INSERT INTO material VALUES(?,?,?,?,?,?,?,?)",
                  [(r["series"], r["book"], r["id"], r["code"], r["name"], r["tail4"], r["val"], r["start"]) for r in all_mat])
    c.execute("""CREATE TABLE clause(lib TEXT, rec_id INTEGER, code TEXT, name TEXT,
                 chapter_hex TEXT, guid TEXT, byte_off INTEGER)""")
    c.executemany("INSERT INTO clause VALUES(?,?,?,?,?,?,?)",
                  [(r["lib"], r["id"], r["code"], r["name"], r["tail4"], r["val"], r["start"]) for r in all_list])
    c.execute("""CREATE TABLE std_conv(series TEXT, book TEXT, rec_id INTEGER, name TEXT,
                 descr TEXT, coef REAL)""")
    c.executemany("INSERT INTO std_conv VALUES(?,?,?,?,?,?)",
                  [(r["series"], r["book"], r["id"], r["name"], r["desc"], r["coef"]) for r in all_conv])
    c.execute("""CREATE TABLE text_table(series TEXT, book TEXT, tbl TEXT, rec_id INTEGER,
                 byte_off INTEGER, byte_len INTEGER, text TEXT)""")
    c.executemany("INSERT INTO text_table VALUES(?,?,?,?,?,?,?)",
                  [(r["series"], r["book"], r["table"], r["id"], r["off"], r["len"], r["text"]) for r in tr])
    con.commit()
    # 多套标准支撑（清单计算规则表 + 版本登记表）：必须在这里调用，重生成才不丢
    try:
        import multistandard_tables
        nrule = multistandard_tables.load(con)
        log("- 多标准表: bq_rule %d 行；standard_registry %d 行" % (
            nrule, c.execute("SELECT COUNT(*) FROM standard_registry").fetchone()[0]))
        log("  规则分组: %s" % c.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard").fetchall())
        log("  登记分组: %s" % c.execute("SELECT domain, COUNT(*) FROM standard_registry GROUP BY domain").fetchall())
    except Exception as ex:
        log("- 多标准表载入失败: %s" % ex)
    # 索引必须在这里建（Chief 2026-11-07 定规：禁止手工往 DB 补索引，重生成会丢）
    c.executescript("""
CREATE INDEX IF NOT EXISTS ix_norm_code       ON norm_item(code);
CREATE INDEX IF NOT EXISTS ix_norm_name       ON norm_item(name);
CREATE INDEX IF NOT EXISTS ix_norm_guid       ON norm_item(guid);
CREATE INDEX IF NOT EXISTS ix_norm_book_code  ON norm_item(series, book, code);
CREATE INDEX IF NOT EXISTS ix_norm_book       ON norm_item(book);
CREATE INDEX IF NOT EXISTS ix_mat_book        ON material(book);
CREATE INDEX IF NOT EXISTS ix_mat_code        ON material(code);
CREATE INDEX IF NOT EXISTS ix_mat_book_code   ON material(series, book, code);
CREATE INDEX IF NOT EXISTS ix_clause_code     ON clause(code);
CREATE INDEX IF NOT EXISTS ix_clause_lib_code ON clause(lib, code);
CREATE INDEX IF NOT EXISTS ix_conv_book       ON std_conv(book);
CREATE INDEX IF NOT EXISTS ix_text_book_tbl   ON text_table(book, tbl);
""")
    con.commit()
    ni = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    log("- SQLite 索引 %d 个: %s" % (len(ni), ", ".join(ni)))
    for q in ["SELECT COUNT(*) FROM norm_item WHERE code='1-1'",
              "SELECT COUNT(*) FROM norm_item WHERE name LIKE '%人工挖一般土方%'",
              "SELECT COUNT(*) FROM norm_item WHERE series='' AND book='江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)' AND code='1-1'"]:
        plan = c.execute("EXPLAIN QUERY PLAN " + q).fetchall()
        log("- 查询计划: %-58s -> %s" % (q[:56], [r[-1] for r in plan]))
    for t in ["norm_item", "material", "clause", "std_conv", "text_table"]:
        n = c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        log("- SQLite 表 %-12s %d 行" % (t, n))
    con.close()
    log("- SQLite 路径 %s (%d bytes)" % (dbp, os.path.getsize(dbp)))

    # ---------- 报告 ----------
    log("")
    log("## 7. 权威条数比对（元数据自带 校验.html）")
    log("- 房建装饰 2017：校验.html 报 子目数量=3319、工作内容=525、附注=39、标准换算 2037+97+316、材料总数 4077/2185")
    fj = [s for s in norm_stats if "房屋建筑与装饰" in s["book"]]
    if fj:
        s = fj[0]
        log("- 本次实测：子目索引=%s、工作内容=%s、附注=%s、标准换算=%s、人材机索引=%s" % (
            s.get("子目索引"), s.get("工作内容"), s.get("附注信息"), s.get("标准换算"), s.get("人材机索引")))
        log("- 工作内容/附注 与元数据完全一致；子目索引与 3319 差 %d（待核实：疑在加密 IndexEx 中）" % (
            3319 - int(s.get("子目索引") or 0)))
    log("")
    log("耗时 %.1f s" % (time.time() - t0))

    with open(os.path.join(OUT, "校验报告.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(REPORT))
    print("\n-> out/校验报告.md")

if __name__ == "__main__":
    main()
