import sys, os, re, csv, sqlite3
from html.parser import HTMLParser

sys.stdout.reconfigure(encoding="utf-8")

CHM = r"D:\dsh\计价软件\out\chm"
OUT_CSV = r"D:\dsh\计价软件\out\定额取费费率_2017.csv"
OUT_DB = r"D:\dsh\计价软件\out\gbq4_fee_rates.sqlite"

MAJORS = [
    "建筑工程", "装饰工程", "安装工程", "市政建筑工程", "市政安装工程",
    "金属构件制安工程", "桩基工程",
    "建筑工程大型机械土石方及单独土石方工程",
    "市政工程大型机械土石方及单独土石方工程",
]


class TP(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.tables, self.cell = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            t = {"rows": [], "row": None, "depth": len(self.stack), "nchild": 0}
            if self.stack:
                self.stack[-1]["nchild"] += 1
            self.stack.append(t)
            self.cell = None
        elif tag == "tr" and self.stack:
            self.stack[-1]["row"] = []
        elif tag in ("td", "th") and self.stack:
            try:
                rs = max(1, int(a.get("rowspan") or 1))
            except Exception:
                rs = 1
            try:
                cs = max(1, int(a.get("colspan") or 1))
            except Exception:
                cs = 1
            self.cell = {"rs": rs, "cs": cs, "t": []}
            if self.stack[-1].get("row") is None:
                self.stack[-1]["row"] = []
            self.stack[-1]["row"].append(self.cell)
        elif tag in ("p", "br", "div") and self.cell is not None:
            self.cell["t"].append(" ")

    def handle_endtag(self, tag):
        if tag == "table" and self.stack:
            t = self.stack.pop()
            if t.get("row"):
                t["rows"].append(t["row"])
            self.tables.append(t)
            self.cell = None
        elif tag == "tr" and self.stack:
            t = self.stack[-1]
            if t.get("row"):
                t["rows"].append(t["row"])
            t["row"] = None
        elif tag in ("td", "th"):
            self.cell = None

    def handle_data(self, d):
        if self.cell is not None:
            self.cell["t"].append(d)


def norm(s):
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def grid(t):
    occ = {}
    for ri, row in enumerate(t["rows"]):
        ci = 0
        for c in row:
            while (ri, ci) in occ:
                ci += 1
            txt = norm("".join(c["t"]))
            for dr in range(c["rs"]):
                for dc in range(c["cs"]):
                    occ[(ri + dr, ci + dc)] = txt
            ci += c["cs"]
    if not occ:
        return []
    maxr = max(r for r, _ in occ)
    maxc = max(c for _, c in occ)
    return [[occ.get((r, c), "") for c in range(maxc + 1)] for r in range(maxr + 1)]


def parse(path):
    h = TP()
    h.feed(open(path, "rb").read().decode("utf-8-sig"))
    return [grid(t) for t in h.tables]


rows_out = []


def add(major, cat, item, base, tier, rate, src, tidx):
    rows_out.append({
        "专业工程": major, "费用类别": cat, "费用项目": item,
        "计费基础": base, "分档": tier, "费率": rate,
        "版本": "2017", "来源": src, "表序": tidx,
    })


SRC2017 = os.path.join(CHM, "09_江西17序列定额章节说明及文件汇编",
                       "2017年版江西省建筑与装饰、通用安装、市政工程 费用定额（试行）", "文件", "第二章费用标准.html")
gs = parse(SRC2017)
print("tables:", len(gs))

# T2 安全文明施工措施费  列: 专业|基础|安全文明环保费|临时设施费
for r in gs[2][:]:
    if r[0] in MAJORS and len(r) >= 4:
        add(r[0], "总价措施费", "安全文明环保费", r[1], "", r[2], "第二章费用标准", 2)
        add(r[0], "总价措施费", "临时设施费", r[1], "", r[3], "第二章费用标准", 2)

# T3 其他总价措施费
for r in gs[3][:]:
    if r[0] in MAJORS and len(r) >= 3:
        add(r[0], "总价措施费", "其他总价措施费", r[1], "", r[2], "第二章费用标准", 3)

# T4 企业管理费 / 附加税 / 利润
for r in gs[4][:]:
    if r[0] in MAJORS and len(r) >= 7:
        add(r[0], "企业管理费", "企业管理费", r[1], "", r[2], "第二章费用标准", 4)
        add(r[0], "附加税", "附加税", r[1], "在市区", r[3], "第二章费用标准", 4)
        add(r[0], "附加税", "附加税", r[1], "在县城、镇", r[4], "第二章费用标准", 4)
        add(r[0], "附加税", "附加税", r[1], "不在市区、县城、镇", r[5], "第二章费用标准", 4)
        add(r[0], "利润", "利润", r[1], "", r[6], "第二章费用标准", 4)

# T5 规费
for r in gs[5][:]:
    if r[0] in MAJORS and len(r) >= 5:
        add(r[0], "规费", "社会保险费", r[1], "", r[2], "第二章费用标准", 5)
        add(r[0], "规费", "住房公积金", r[1], "", r[3], "第二章费用标准", 5)
        add(r[0], "规费", "工程排污费", r[1], "", r[4], "第二章费用标准", 5)

# T6 税金 一般计税
for r in gs[6][:]:
    if r[0] and r[0] not in ("税金名称",) and len(r) >= 3:
        add("全部专业", "税金", "增值税(一般计税)", r[1], "", r[2], "第二章费用标准", 6)

# T7 税金 简易计税
for r in gs[7][:]:
    if r[0] and r[0] not in ("税金名称",) and len(r) >= 6:
        add("全部专业", "税金", "增值税(简易计税)", r[1], "", r[2], "第二章费用标准", 7)
        add("全部专业", "税金", "附加税(简易计税)", r[1], "在市区", r[3], "第二章费用标准", 7)
        add("全部专业", "税金", "附加税(简易计税)", r[1], "在县城、镇", r[4], "第二章费用标准", 7)
        add("全部专业", "税金", "附加税(简易计税)", r[1], "不在市区、县城、镇", r[5], "第二章费用标准", 7)

print("rows:", len(rows_out))

# 校验：每个专业项数
from collections import Counter
c = Counter(r["专业工程"] for r in rows_out)
print("\n=== 按专业 ===")
for m, n in c.most_common():
    print("  %-46s %3d 项" % (m, n))
c2 = Counter(r["费用类别"] for r in rows_out)
print("\n=== 按费用类别 ===")
for m, n in c2.most_common():
    print("  %-12s %3d 项" % (m, n))

with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["专业工程", "费用类别", "费用项目", "计费基础", "分档", "费率", "版本", "来源", "表序"])
    w.writeheader()
    w.writerows(rows_out)

for _p in (OUT_DB, OUT_DB + "-journal", OUT_DB + "-wal", OUT_DB + "-shm"):
    if os.path.exists(_p):
        try:
            os.remove(_p)
        except Exception as _e:
            print("clean warn:", _p, _e)
con = sqlite3.connect(OUT_DB)
con.execute("PRAGMA journal_mode=OFF")
con.execute("PRAGMA synchronous=OFF")
con.execute("PRAGMA temp_store=MEMORY")
con.execute("""CREATE TABLE IF NOT EXISTS fee_rate(
  id INTEGER PRIMARY KEY, major TEXT, category TEXT, item TEXT,
  base TEXT, tier TEXT, rate REAL, version TEXT, source TEXT, table_idx INTEGER)""")
con.commit()
print("tables in db:", [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")])
for r in rows_out:
    try:
        rate = float(r["费率"])
    except Exception:
        rate = None
    con.execute("INSERT INTO fee_rate(major,category,item,base,tier,rate,version,source,table_idx) VALUES(?,?,?,?,?,?,?,?,?)",
                (r["专业工程"], r["费用类别"], r["费用项目"], r["计费基础"], r["分档"], rate, r["版本"], r["来源"], r["表序"]))
con.commit()
con.close()

print("\nCSV:", OUT_CSV, os.path.getsize(OUT_CSV), "B")
print("DB :", OUT_DB, os.path.getsize(OUT_DB), "B")
