import os, sys, re, sqlite3, html, glob, json
sys.stdout.reconfigure(encoding="utf-8")

CHM_DIR = r"D:\dsh\计价软件\out\chm"
DB = r"D:\dsh\计价软件\out\gbq4_docs.sqlite"

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"[ \t\r\f\v]+")
NL = re.compile(r"\n{3,}")


def decode(b):
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return b.decode(enc)
        except Exception:
            pass
    return b.decode("gb18030", "replace")


def clean(h):
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>", "\n", h)
    h = re.sub(r"(?i)</(p|div|tr|li|h1|h2|h3|table)>", "\n", h)
    h = TAG.sub("", h)
    h = html.unescape(h)
    h = h.replace("\xa0", " ")
    h = WS.sub(" ", h)
    lines = [ln.strip() for ln in h.split("\n")]
    out = "\n".join(ln for ln in lines if ln)
    return NL.sub("\n\n", out).strip()


def title_of(h, fallback):
    m = re.search(r"(?is)<title>(.*?)</title>", h)
    if m:
        t = clean(m.group(1))
        if t:
            return t
    return fallback


if os.path.exists(DB):
    os.remove(DB)

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=MEMORY")
con.execute("PRAGMA synchronous=OFF")
con.execute("""CREATE TABLE chm_doc(
    id INTEGER PRIMARY KEY,
    book TEXT, subdir TEXT, fname TEXT, title TEXT,
    chars INTEGER, text TEXT)""")
con.execute("""CREATE TABLE chm_toc(
    id INTEGER PRIMARY KEY, book TEXT, level INTEGER, name TEXT, local TEXT)""")

rows = []
tocs = []
books = sorted(d for d in os.listdir(CHM_DIR) if os.path.isdir(os.path.join(CHM_DIR, d)))
for book in books:
    bpath = os.path.join(CHM_DIR, book)
    for root, ds, fs in os.walk(bpath):
        for f in fs:
            low = f.lower()
            p = os.path.join(root, f)
            rel = os.path.relpath(p, bpath)
            if low.endswith((".htm", ".html")):
                raw = open(p, "rb").read()
                h = decode(raw)
                body = clean(h)
                if len(body) < 5:
                    continue
                sub = os.path.dirname(rel)
                rows.append((book, sub, f, title_of(h, os.path.splitext(f)[0]), len(body), body))
            elif low.endswith(".hhc"):
                h = decode(open(p, "rb").read())
                # <UL><LI><OBJECT ...><param name="Name" value="xxx"><param name="Local" value="yyy">
                items = re.findall(r'(?is)<object[^>]*>(.*?)</object>', h)
                depth = 0
                for seg in items:
                    nm = re.search(r'name="Name"\s+value="([^"]*)"', seg, re.I)
                    lc = re.search(r'name="Local"\s+value="([^"]*)"', seg, re.I)
                    if nm:
                        tocs.append((book, 0, html.unescape(nm.group(1)), lc.group(1) if lc else ""))

con.executemany("INSERT INTO chm_doc(book,subdir,fname,title,chars,text) VALUES(?,?,?,?,?,?)", rows)
if tocs:
    con.executemany("INSERT INTO chm_toc(book,level,name,local) VALUES(?,?,?,?)", tocs)
con.execute("CREATE INDEX ix_doc_book ON chm_doc(book)")
con.execute("CREATE INDEX ix_doc_title ON chm_doc(title)")
con.commit()

print("books:", len(books))
print("docs :", len(rows), " total chars:", sum(r[4] for r in rows))
print("toc  :", len(tocs))
print("\n=== 按册 ===")
for b, c, ch in con.execute("SELECT book,COUNT(*),SUM(chars) FROM chm_doc GROUP BY book ORDER BY book"):
    print("  %-46s %4d 篇  %8d 字" % (b, c, ch))
print("\n=== 最大的 12 篇 ===")
for t, b, c in con.execute("SELECT title,book,chars FROM chm_doc ORDER BY chars DESC LIMIT 12"):
    print("  %7d  %-30s %s" % (c, t[:30], b[:34]))
con.close()
print("\nDB:", DB, os.path.getsize(DB) / 1048576, "MB")
