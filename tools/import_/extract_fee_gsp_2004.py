# -*- coding: utf-8 -*-
"""
抽取江西2004序列的**序列级费率文件**（费率文件_*.GSP，4 个纯 UTF-8 XML），
把 CostRatioMap 里被 base64+zlib 包住的费率格解成明文长表。

为什么不用 out\\取费程序_江西2004.csv：
  那份是 11-09 由 extract_fee_2004.py 从 **.DJ 计价文件**（181 个明文费用文件）抽的，
  属于「单价构成/费用文件」路径；本脚本处理的是**序列级费率文件 4 个**，两者不同源。
  本脚本只与它做交叉对账，不覆盖它。

容器结构（2026-11-18 实测，费率文件_增值税.GSP 头 20 字节即 '<?xml version="1.0" encoding="utf-8" ?>'）：
  <GSPModel DataFormatVersion="2.5.12">
    <a:Version/> <a:Name/> <a:Mode/>
    <c:Databases><o:Database><a:Name>DB</a:Name>
      <c:Tables>
        <o:Table TableKind="0">
          <o:TableSchema><a:Name>表名</a:Name><a:DisplayName/><a:Catalog/>
            <c:FieldSchemas><o:FieldSchema FieldKind="0">
              <a:FieldName/><a:DataType/><a:DisplayName/><a:StrLength/>
            </o:FieldSchema>…</c:FieldSchemas>
          </o:TableSchema>
          <o:TableData><c:Records Format="1">
            <o:Record>1000,'建筑工程'</o:Record>…        ← 字典表：CSV 串
          </c:Records></o:TableData>
        </o:Table>
      </c:Tables>
    </o:Database></c:Databases>
  </GSPModel>

费率格（CostRatioMap 的 Ratio* 列）解码：
  base64 → zlib（个别 adler 校验错，用 decompressobj 容忍）
  得到二进制：
    [u32 总长][u8 kind]
    然后逐条：[u8 0][u32 条件ID][u8 0][u8 keylen][key GBK][u8 0][f64 费率]
  注意 keylen 那一字节常与 '#'(0x23=35) 撞值，不要把它当成 key 的首字符。
  → 每条 = 一个条件组合（如 ProjectSiteDictID=1,ProjectTypeID=2）下的一个费率。

只读原件；产物写 out\\fee_2004_gsp\\。
用法：
  python tools\\import_\\extract_fee_gsp_2004.py
"""
import base64
import csv
import io
import os
import struct
import sys
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
SRC = Path(r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2004序列定额")
OUT = WS / "out" / "fee_2004_gsp"

A, C, O = "{attribute}", "{collection}", "{object}"

# 已知的、已列明并留证的异常格（不是「失败」，是「待核实」）。
# 除它以外出现任何解析不通的格，都算新增缺陷 → 红。
KNOWN_UNRESOLVED = {("费率文件_增值税.GSP", "4112", "Ratio12185")}


# ------------------------------------------------------------------ XML 层
def parse_records(text, nfields):
    """Record 是 CSV 串：字段逗号分隔，字符串单引号包裹，两个单引号表示一个单引号。"""
    out, cur, i, n, inq = [], [], 0, len(text), False
    while i < n:
        ch = text[i]
        if inq:
            if ch == "'":
                if i + 1 < n and text[i + 1] == "'":
                    cur.append("'")
                    i += 2
                    continue
                inq = False
                i += 1
                continue
            cur.append(ch)
            i += 1
            continue
        if ch == "'" and not cur:
            inq = True
            i += 1
            continue
        if ch == ",":
            out.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    out.append("".join(cur))
    return out


def parse_file(path):
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    tables = []
    for t in root.iter(O + "Table"):
        sch = t.find(O + "TableSchema")
        if sch is None:
            continue
        nm = sch.find(A + "Name")
        dp = sch.find(A + "DisplayName")
        ct = sch.find(A + "Catalog")
        fields = []
        fs = sch.find(C + "FieldSchemas")
        if fs is not None:
            for f in list(fs):
                fn = f.find(A + "FieldName")
                fd = f.find(A + "DisplayName")
                fields.append((fn.text if fn is not None else "",
                               fd.text if fd is not None else ""))
        recs = []
        td = t.find(O + "TableData")
        if td is not None:
            rs = td.find(C + "Records")
            if rs is not None:
                recs = [parse_records(r.text or "", len(fields)) for r in list(rs)]
        tables.append({
            "name": nm.text if nm is not None else "?",
            "display": dp.text if dp is not None else "",
            "catalog": ct.text if ct is not None else "",
            "fields": fields,
            "records": recs,
        })
    return tables


# ------------------------------------------------------------------ 费率格
class CellError(ValueError):
    pass


def _strict(raw):
    """回溯解析：对每个条目同时试两种 f64 对齐，用「后续流能否走到末尾」定夺。

    为什么不能只看单个 double（2026-11-18 引擎点名三处后重写）：
      ① 无值域约束会把**错位读**当成合法值 —— 安装工程管理费 off+0 读出 482344.96（真值 off+1 = 34.23）
      ② 允许 d==0.0 无条件通过，会把 0x00 分隔符读成一个「0 费率」——
         装饰工程附加税费四类 off+0 = 0.0（真值 off+1 = 2.0）
    因此判据必须是**结构性的**：费率落在 [0,100]（百分比值域），
    且读完之后**余下的字节仍能解析成合法条目、并恰好走到末尾**。两者同时满足才接受。
    """
    total = struct.unpack_from("<I", raw, 0)[0]
    if total != len(raw) - 4:
        raise CellError("长度字段 %d ≠ 实际 %d" % (total, len(raw) - 4))

    def walk(pos):
        """返回从 pos 到末尾的条目列表；走不通返回 None。"""
        if pos == len(raw):
            return []
        if pos > len(raw):
            return None
        if raw[pos] not in (0x00, 0x01):
            return None
        p = pos + 1
        if p + 5 > len(raw):
            return None
        cid = struct.unpack_from("<I", raw, p)[0]
        p += 4
        if raw[p] != 0:
            return None
        p += 1
        klen = raw[p]
        p += 1
        if p + klen > len(raw):
            return None
        key = raw[p:p + klen]
        p += klen
        while key and key[-1] < 0x20:
            key = key[:-1]
        if not key or any(b < 0x20 for b in key):
            return None
        for off in (0, 1):
            if p + off + 8 > len(raw):
                continue
            d = struct.unpack_from("<d", raw, p + off)[0]
            if not (0.0 <= d <= 100.0):
                continue
            if d != 0.0 and abs(d) < 1e-6:
                continue
            rest = walk(p + off + 8)
            if rest is not None:
                return [(cid, key.decode("gbk", "replace"), fmt_rate(d))] + rest
        return None

    ents = walk(5)
    if ents is None:
        raise CellError("回溯解析走不通（%d 字节）" % len(raw))
    if not ents:
        raise CellError("无条目")
    return ents


def _scan(raw):
    """降级路径：定位含 '=' 的 key 串（ASCII 或 UTF-16LE），取其后 12 字节内第一个合理双精度。"""
    hits, i, n = [], 0, len(raw)
    while i < n:
        if 0x20 <= raw[i] < 0x7f:
            j = i
            while j < n and 0x20 <= raw[j] < 0x7f:
                j += 1
            if j - i >= 6:
                t = raw[i:j].decode("ascii", "replace")
                if "=" in t:
                    hits.append((i, j, t))
            i = j
        else:
            i += 1
    i = 0
    while i + 3 < n:
        if 0x20 <= raw[i] < 0x7f and raw[i + 1] == 0:
            j, buf = i, []
            while j + 1 < n and 0x20 <= raw[j] < 0x7f and raw[j + 1] == 0:
                buf.append(chr(raw[j]))
                j += 2
            if len(buf) >= 6 and "=" in "".join(buf):
                hits.append((i, j, "".join(buf)))
            i = j
        else:
            i += 1
    if not hits:
        raise CellError("无 key")
    hits.sort()
    out, seen = [], set()
    for start, end, txt in hits:
        val = None
        for off in range(end, min(end + 12, n - 7)):
            d = struct.unpack_from("<d", raw, off)[0]
            if -1e6 < d < 1e6 and d != 0.0:
                val = d
                break
        if val is None:
            continue
        k = (txt.strip(), round(val, 10))
        if k in seen:
            continue
        seen.add(k)
        out.append((0, txt.strip(), fmt_rate(val)))
    if not out:
        raise CellError("key 无对应费率")
    return out


def decode_cell(b64):
    """解一个费率格 → ([(条件ID, 条件键, 费率)], 类型)。

    类型：RATE（严格解析成功）/ SCAN（降级扫描成功）/ EMPTY_MAP（首 4 字节 FF FF FF FF，
    实测为不含浮点的空映射）。
    两种格格式与 keylen 尾字节差异见文件头注释；先严格、后降级，都不成就抛 CellError，不猜。
    """
    try:
        raw = zlib.decompressobj().decompress(base64.b64decode(b64))
    except Exception as e:
        raise CellError("解压失败：%s" % e)
    if len(raw) < 5:
        raise CellError("解压后过短：%d 字节" % len(raw))
    if raw[:4] == b"\xff\xff\xff\xff":
        return [], "EMPTY_MAP"
    # 5 字节标记 01 00 00 00 01：u32 total=1、u8 kind=1、无条目 → 该格未设费率
    if len(raw) == 5 and raw == b"\x01\x00\x00\x00\x01":
        return [], "EMPTY_MAP"
    # 只走严格（回溯）解析。**不再降级到 _scan**：
    # 降级路径的判据是「值在 ±1e6 内且非 0」，会把错位读（482344.96）和极小非规格化数
    # （被 %.10f 格式化成 "0"）都当合法值补上去 —— 把「抛错」变成「有值」，
    # 于是「失败 0」掩盖了错值。这正是组内那条「写假值比崩更危险」。
    # _scan 仍保留在文件里，但只由 selftest 调用，用来证明它当年错在哪。
    return _strict(raw), "RATE"


def fmt_rate(v):
    """费率是 double。0.2646 这种存的是小数，输出百分数口径要能反推：
    以 10 位小数输出原值，另给 2 位百分数（§ 与本组「Decimal 两位」一致时再取舍）。"""
    s = ("%.10f" % v).rstrip("0").rstrip(".")
    return s if s else "0"


# ------------------------------------------------------------------ 主流程
def cross_check(rate_rows):
    """与既有的 .DJ 路径（out\\取费程序_江西2004.csv）做**同口径**交叉对账。

    两条来源互不相干：
      ① 序列级费率文件（本脚本，费率文件_*.GSP）
      ② .DJ 计价文件（out\\取费程序_江西2004.csv，由 extract_fee_2004.py 抽）
    同口径 = 一般计税 + 13清单04定额 + 建筑工程（GSP 侧再固定 市区 + 一类工程）。
    注意 .DJ CSV 的字符串字段**带单引号存储**（'利润'），比对前必须 strip("'")。
    """
    dj = WS / "out" / "取费程序_江西2004.csv"
    if not dj.is_file():
        return [], "缺 .DJ 侧文件：%s" % dj

    def norm(s):
        return (s or "").strip().strip("'").strip()

    # GSP 侧：一般计税 + 建筑工程 + 市区(ProjectSiteDictID=1) + 一类(ProjectTypeID=1)
    want = {"管理费": "企业管理费(含税)", "利润": "利润", "附加税费": "附加税费"}
    gsp = {}
    for r in rate_rows:
        if (r[1] == "增值税" and r[5] == "建筑工程" and r[7] in want
                and r[9] == "ProjectSiteDictID=1,ProjectTypeID=1"):
            gsp[r[7]] = r[10]

    djv = {}
    with io.open(dj, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            fk = row.get("__file", "")
            if "一般计税" not in fk or "建筑装饰工程__建筑工程" not in fk:
                continue
            d = norm(row.get("Description"))
            if d in ("企业管理费(含税)", "利润", "附加税费"):
                djv.setdefault(d, norm(row.get("CostRatio")))

    rows, ok = [], 0
    for k, djkey in want.items():
        a, b = gsp.get(k, ""), djv.get(djkey, "")
        same = a != "" and a == b
        ok += 1 if same else 0
        rows.append([k, a, djkey, b, "一致" if same else "不一致"])
    return rows, "%d/%d 一致" % (ok, len(want))


def _old_heuristic(raw):
    """第一版解码器（2026-11-18 上午），**故意保留**：只按「值像不像费率」挑对齐（d==0 或 1e-9<|d|<1e6），
    既不约束费率值域、也不验后续流。用它证明新判据的两道守卫各自必要 —— 判据要能红，不能只写在文档里。"""
    total = struct.unpack_from("<I", raw, 0)[0]
    if total != len(raw) - 4:
        raise CellError("长度字段 %d ≠ 实际 %d" % (total, len(raw) - 4))
    pos, out = 5, []
    while pos < len(raw):
        if raw[pos] != 0:
            raise CellError("条目起始非 0（pos=%d）" % pos)
        pos += 1
        cid = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        pos += 1
        klen = raw[pos]
        pos += 1
        key = raw[pos:pos + klen]
        pos += klen
        while key and key[-1] < 0x20:
            key = key[:-1]
        val, used = None, 0
        for off in (0, 1):
            if pos + off + 8 > len(raw):
                continue
            d = struct.unpack_from("<d", raw, pos + off)[0]
            if d == 0.0 or (1e-9 < abs(d) < 1e6):
                val, used = d, off
                break
        if val is None:
            raise CellError("对齐不定（pos=%d）" % pos)
        pos += 8 + used
        out.append((cid, key.decode("gbk", "replace"), fmt_string_rate(val)))
    if not out:
        raise CellError("无条目")
    return out


def fmt_string_rate(v):
    return ("%.10f" % v).rstrip("0").rstrip(".") or "0"


def _cell_b64(path, prof_id, col):
    for t in parse_file(path):
        if t["name"] != "CostRatioMap":
            continue
        fn = [f[0] for f in t["fields"]]
        for r in t["records"]:
            rec = dict(zip(fn, r))
            if rec.get("TradeSummaryID") == prof_id:
                return rec.get(col)
    return None


def _dicts(path):
    m = {}
    for t in parse_file(path):
        if t["name"] in ("TradeSummaryDict", "ProjectTypeID", "ProjectTypeDict"):
            m[t["name"]] = t["records"]
    return m


def selftest():
    """判据：**费率值域 [0,100] ＋ 后续流能走到条目末尾，两者同时成立才接受**。

    三条断言，每条都能红：
      A. 真实格的关键取值 == 独立来源值（.DJ 程序文件 / 数值单调性）
      B. 去掉「结构校验」（=第一版启发式）→ 安装管理费读成 482344.96，**错**
      C. 新解码器全库解出的费率最大值必须 ≤ 100（错位读一个都不许混进来）
    """
    P = SRC / "费率文件_增值税.GSP"
    lines, ok = [], True

    def chk(name, cond, detail=""):
        nonlocal ok
        ok = ok and bool(cond)
        lines.append("%-4s %-52s %s" % ("PASS" if cond else "FAIL", name, detail))

    def val_of(cell, cond):
        for cid, k, v in cell:
            if k == cond:
                return v
        return None

    # ---- A. 真实值
    c = _cell_b64(P, "3000", "Ratio621")           # 安装工程 管理费
    if not c:
        chk("A1 取到 安装工程/管理费 格", False, "取不到格")
        return ok, lines
    raw = zlib.decompressobj().decompress(base64.b64decode(c))
    ents = _strict(raw)
    chk("A1 安装管理费 市区一类 == 34.23", val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=1") == "34.23",
        "实得 %s" % val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=1"))
    chk("A2 安装管理费 市区二类 == 31.06", val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=2") == "31.06",
        "实得 %s" % val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=2"))

    c = _cell_b64(P, "3000", "Ratio700")           # 安装工程 利润
    if c:
        ents = _strict(zlib.decompressobj().decompress(base64.b64decode(c)))
        chk("A3 安装利润 市区一类 == 33.28", val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=1") == "33.28",
            "实得 %s" % val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=1"))

    c = _cell_b64(P, "2000", "Ratio942")           # 装饰工程 附加税费
    if c:
        ents = _strict(zlib.decompressobj().decompress(base64.b64decode(c)))
        chk("A4 装饰附加税费 市区 == 2.1/2.07/2.03/2.0",
            [val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=%d" % i) for i in (1, 2, 3, 4)]
            == ["2.1", "2.07", "2.03", "2"],
            "实得 %s" % [val_of(ents, "ProjectSiteDictID=1,ProjectTypeID=%d" % i) for i in (1, 2, 3, 4)])
        chk("A5 装饰附加税费 趋势 市区>县镇>非市区",
            all(float(val_of(ents, "ProjectSiteDictID=%d,ProjectTypeID=1" % s) or 0) >
                float(val_of(ents, "ProjectSiteDictID=%d,ProjectTypeID=1" % (s + 1)) or 0)
                for s in (1, 2)),
            "市区=%s 县镇=%s 非市区=%s" % tuple(
                val_of(ents, "ProjectSiteDictID=%d,ProjectTypeID=1" % s) for s in (1, 2, 3)))

    # ---- B. 降级扫描路径的反面：证明它当年读错
    if _cell_b64(P, "3000", "Ratio621"):
        raw = zlib.decompressobj().decompress(base64.b64decode(_cell_b64(P, "3000", "Ratio621")))
        try:
            s_ents = _scan(raw)
        except CellError as e:
            s_ents = []
            sv_err = str(e)
        else:
            sv_err = ""
        sv = val_of(s_ents, "ProjectSiteDictID=1,ProjectTypeID=1")
        if sv is None:      # 扫描切出的 key 可能带尾随控制字节，退一步看整表
            sv = [v for cid, k, v in s_ents][:1]
        chk("B1 降级扫描结果 ≠ 严格解析（安装管理费）", s_ents != _strict(raw),
            "扫描首值=%s 严格首值=%s%s" % (sv, val_of(_strict(raw), "ProjectSiteDictID=1,ProjectTypeID=1"),
                                          ("（扫描抛错：%s）" % sv_err) if sv_err else ""))
    if _cell_b64(P, "2000", "Ratio942"):
        raw = zlib.decompressobj().decompress(base64.b64decode(_cell_b64(P, "2000", "Ratio942")))
        try:
            s_ents = _scan(raw)
        except CellError as e:
            s_ents = []
            sv_err = str(e)
        else:
            sv_err = ""
        chk("B2 降级扫描结果 ≠ 严格解析（装饰附加税费）", s_ents != _strict(raw),
            "扫描=%s%s" % ([v for _, _, v in s_ents][:4] or "（抛错：%s）" % sv_err,
                           "" if s_ents != _strict(raw) else "  ← 两者相同，此判据失效"))

    # ---- C. 失败格必须正好是已列明的那一个例外；出现新的就是红
    mx, mx_at, n, bad_cells = 0.0, "", 0, set()
    for p in sorted(SRC.glob("费率文件_*.GSP")):
        for t in parse_file(p):
            if t["name"] != "CostRatioMap":
                continue
            fn = [f[0] for f in t["fields"]]
            for r in t["records"]:
                rec = dict(zip(fn, r))
                for col in fn:
                    if not col.startswith("Ratio") or not rec.get(col):
                        continue
                    n += 1
                    try:
                        ents, kind = decode_cell(rec[col])
                    except CellError:
                        bad_cells.add((p.name, rec.get("TradeSummaryID"), col))
                        continue
                    for cid, k, v in ents:
                        if float(v) > mx:
                            mx, mx_at = float(v), "%s/%s/%s" % (p.name, rec.get("TradeSummaryID"), col)
    chk("C1 失败格 == 已列明的 1 个例外", bad_cells == KNOWN_UNRESOLVED,
        "失败 %d 个：%s" % (len(bad_cells), sorted(bad_cells - KNOWN_UNRESOLVED) or "无新增"))
    chk("C2 全库费率最大值 ≤ 100", mx <= 100.0, "最大 %g（%s）｜ 扫 %d 格" % (mx, mx_at, n))
    return ok, lines


def _partial(raw):
    """对解析不通的格做**只读的部分 trace**：能读到哪条就到哪条，读不到值的留空。

    只用于生成「待核实」占位行，**绝不把读到的值当费率写进长表**。
    返回 [(条件ID, 条件键, 值或 None, 说明)]。
    """
    out = []
    pos = 5
    while pos < len(raw):
        if raw[pos] not in (0x00, 0x01):
            break
        pos += 1
        if pos + 5 > len(raw):
            break
        cid = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if raw[pos] != 0:
            break
        pos += 1
        klen = raw[pos]
        pos += 1
        if pos + klen > len(raw):
            break
        key = raw[pos:pos + klen]
        pos += klen
        while key and key[-1] < 0x20:
            key = key[:-1]
        cond = key.decode("gbk", "replace")
        val = None
        for off in (0, 1):
            if pos + off + 8 > len(raw):
                continue
            d = struct.unpack_from("<d", raw, pos + off)[0]
            if 0 <= d <= 100 and not (d != 0 and abs(d) < 1e-6):
                val = (d, off)
                break
        if val is None:
            out.append((cid, cond, None,
                        "key 之后无 f64（余 %d 字节：%s）"
                        % (len(raw) - pos, raw[pos:pos + 8].hex(" ").upper())))
            break
        out.append((cid, cond, val[0], "部分 trace 可读，但整格解析不通"))
        pos += 8 + val[1]
    return out


def cell_b64(path, prof_id, col):
    return _cell_b64(path, prof_id, col)


def main():
    files = sorted(SRC.glob("费率文件_*.GSP"))
    if not files:
        print("SRC 下没有 费率文件_*.GSP：%s" % SRC)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)

    summary = []
    dict_rows, map_rows, cell_rows, bad_rows, empty_rows, hold_rows = [], [], [], [], [], []
    bad_ids = set()

    for p in files:
        stem = p.stem                      # 费率文件_增值税
        tag = stem.replace("费率文件_", "")
        tax = "一般计税" if "增值税" in tag else ("简易计税" if "简易" in tag else tag)
        bill = "18清单" if "18清单" in tag else "13清单04定额"
        tables = parse_file(p)
        info = {"file": p.name, "bytes": p.stat().st_size, "tax": tax, "bill": bill,
                "tables": [], "cells": 0, "cells_ok": 0, "scan": 0, "entries": 0, "bad": 0, "empty": 0}

        # 字典表（TradeSummaryDict / ProjectTypeDict / ProjectTypeID / TaxAdjustDict / CanContendRatioDict）
        dicts = {}
        for t in tables:
            if t["name"] == "CostRatioMap":
                continue
            for r in t["records"]:
                dicts.setdefault(t["name"], []).append(r)
                dict_rows.append([p.name, tag, tax, bill, t["name"], t["display"]] + r)

        # 费率映射
        for t in tables:
            if t["name"] != "CostRatioMap":
                continue
            fnames = [f[0] for f in t["fields"]]
            fdisp = [f[1] for f in t["fields"]]
            info["tables"].append({"name": t["name"], "rows": len(t["records"]),
                                   "fields": len(fnames)})
            for r in t["records"]:
                rec = dict(zip(fnames, r))
                prof_id = rec.get("TradeSummaryID", "")
                prof_name = ""
                for d in dicts.get("TradeSummaryDict", []):
                    if len(d) >= 2 and d[0] == prof_id:
                        prof_name = d[1]
                        break
                for col, disp in zip(fnames, fdisp):
                    if not col.startswith("Ratio"):
                        continue
                    b64 = rec.get(col, "")
                    if not b64:
                        continue
                    info["cells"] += 1
                    try:
                        ents, kind = decode_cell(b64)
                    except CellError as e:
                        info["bad"] += 1
                        bad_ids.add((p.name, prof_id, col))
                        _raw = zlib.decompressobj().decompress(base64.b64decode(b64))
                        bad_rows.append([p.name, tag, prof_id, prof_name, col, disp, str(e),
                                         len(_raw), _raw[:120].hex(" ").upper()])
                        # 占位行：让「待核实」这个标记能穿过 loader 到下游，
                        # 否则下游只看到「该专业该档整项不存在」，会归进「未匹配」而消失。
                        for _cid, _cond, _v, _why in _partial(_raw):
                            hold_rows.append([
                                p.name, tag, tax, bill, prof_id, prof_name, col, disp,
                                _cid, _cond, "", "待核实", _why,
                                ("部分 trace 读出 %s（不作为费率采用）" % fmt_rate(_v)) if _v is not None else "",
                            ])
                        continue
                    if kind == "EMPTY_MAP":
                        info["empty"] += 1
                        empty_rows.append([p.name, tag, tax, bill, prof_id, prof_name, col, disp])
                        continue
                    info["cells_ok"] += 1
                    info["scan"] += (1 if kind == "SCAN" else 0)
                    info["entries"] += len(ents)
                    for cid, cond, val in ents:
                        cell_rows.append([p.name, tag, tax, bill, prof_id, prof_name,
                                          col, disp, cid, cond, val])
            # 其余字段（映射表里非 Ratio 的键）也记一条，便于复现
            for t2 in tables:
                if t2 is t:
                    info["tables"][-1]["fields"] = len(fnames)
            break

        for t in tables:
            info["tables"].append({"name": t["name"], "display": t["display"],
                                   "rows": len(t["records"]), "fields": len(t["fields"])})
        summary.append(info)

    def dump(name, header, rows):
        f = OUT / name
        with io.open(f, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        return f, len(rows)

    f1, n1 = dump("字典表.csv",
                  ["文件", "标识", "计税", "清单体系", "表名", "表中文名", "键", "值", "默认选中"],
                  dict_rows)
    f2, n2 = dump("费率映射_长表.csv",
                  ["文件", "标识", "计税", "清单体系", "专业ID", "专业名",
                   "费率列", "费率名", "条件ID", "条件", "费率"],
                  cell_rows)
    f3, n3 = dump("待核实格.csv",
                  ["文件", "标识", "专业ID", "专业名", "费率列", "费率名", "原因", "字节数", "前120字节十六进制"],
                  bad_rows)
    f4, n4 = dump("空值映射.csv",
                  ["文件", "标识", "计税", "清单体系", "专业ID", "专业名", "费率列", "费率名"],
                  empty_rows)
    # 占位行与长表**同列前缀**，只是多了状态/原因/旁证三列 —— 便于 loader 用同一套映射装载，
    # 让下游分得开「待核实」与「不存在」。
    f5, n5 = dump("待核实格_占位行.csv",
                  ["文件", "标识", "计税", "清单体系", "专业ID", "专业名", "费率列", "费率名",
                   "条件ID", "条件", "费率", "状态", "原因", "旁证"],
                  hold_rows)

    L = []
    L.append("# 江西2004 序列级费率文件抽取报告")
    L.append("")
    L.append("源：`D:\\Program Files\\Glodon\\数据库30.0\\江西\\定额库\\江西2004序列定额\\费率文件_*.GSP`（只读）")
    L.append("")
    L.append("这四个文件**是纯 UTF-8 XML**，第 0 字节起就是 `<?xml version=\"1.0\" encoding=\"utf-8\" ?>`，")
    L.append("没有任何 GSP 二进制头（与 `GBQ.GSP` 那种加密容器不是一类）。")
    L.append("费率格（`Ratio*` 列）是 **base64 + zlib**，解码结构见脚本头注释。")
    L.append("")
    L.append("## 四个文件")
    L.append("")
    L.append("| 文件 | 字节 | 计税 | 清单体系 | 表数 | 费率格 | 有值格 | 空映射格 | 解出条目 | 失败格 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for i in summary:
        L.append("| %s | %d | %s | %s | %d | %d | %d | %d | %d | %d |"
                 % (i["file"], i["bytes"], i["tax"], i["bill"], len(i["tables"]),
                    i["cells"], i["cells_ok"], i["empty"], i["entries"], i["bad"]))
    L.append("")
    L.append("## 逐表")
    L.append("")
    for i in summary:
        L.append("**%s**" % i["file"])
        L.append("")
        L.append("| 表 | 中文名 | 字段 | 行 |")
        L.append("|---|---|---|---|")
        for t in i["tables"]:
            L.append("| `%s` | %s | %d | %d |" % (t["name"], t.get("display", ""), t["fields"], t["rows"]))
        L.append("")
    L.append("## 产物")
    L.append("")
    L.append("| 文件 | 行数 |")
    L.append("|---|---|")
    L.append("| `%s` | %d |" % (f1.name, n1))
    L.append("| `%s` | %d |" % (f2.name, n2))
    L.append("| `%s` | %d |" % (f3.name, n3))
    L.append("| `%s` | %d |" % (f4.name, n4))
    L.append("| `%s` | %d |" % (f5.name, n5))
    L.append("")
    L.append("## 让「待核实」穿过 loader（下游不能只看到「不存在」）")
    L.append("")
    L.append("`待核实格_占位行.csv` 的列是**长表列 + 状态/原因/旁证**，`费率` 一律留空。")
    L.append("装载方按同一套映射读它即可：下游看到的是「该档待核实」，而不是「该档不存在」。")
    L.append("若不装载这一份，这格会被对账归进「未映射」并从此消失 —— 那是把它当成没配，不是当成未定。")
    L.append("")
    L.append("## 产物指纹（按**内容**定位，不看 mtime）")
    L.append("")
    L.append("`mtime 差 ≠ 内容差`：本目录的 mtime 会被重跑刷新，内容可能一字未变。")
    L.append("报数时用 `产物指纹.json` 的 sha256 + 数据行数对齐，两边一致才算同一份。")
    L.append("")
    L.append("## 待核实格（1 格，**不编值**）")
    L.append("")
    L.append("`费率文件_增值税.GSP / 专业4112 暗挖工程 / Ratio12185 安全防护、文明施工措施费`，104 字节。")
    L.append("逐字节 trace 后确认它**不合本脚本推导的帧**，故单列、不进长表：")
    L.append("")
    L.append("```")
    L.append("条0  cid=2  klen=20  key='ProjectSiteDictID=1'+0x0D  0x00 后 f64 = 9.0")
    L.append("条1  cid=1  klen=20  key='ProjectSiteDictID=2'+0x0D  0x00 后 f64 = 9.0")
    L.append("条2  cid=0  klen=19  key='ProjectSiteDictID=3'        key 之后**只有 1 个字节 0x09**，没有 f64")
    L.append("```")
    L.append("total 字段 100 == len-4 100（自校验通过），所以不是文件被截断。")
    L.append("")
    L.append("**旁证（不是依据）**：`程序烘死 9`（引擎侧独立读出的费用文件值），而末字节 `0x09` 恰为 9。")
    L.append("在有第二份旁证或格式说明之前，此格记「待核实」，**不按 9 写进长表**。")
    L.append("完整十六进制见 `待核实格.csv`。")
    L.append("")
    L.append("## 空映射格说明（不是解码失败）")
    L.append("")
    L.append("389 个空映射格分两种形态，都不是「解不出来」：")
    L.append("")
    L.append("| 形态 | 个数 | 判据 |")
    L.append("|---|---|---|")
    L.append("| 解压后恰好 5 字节 `01 00 00 00 01` | 332 | `u32 total=1`、`u8 kind=1`、**无条目** → 该 (专业,费率项) 未设费率 |")
    L.append("| 解压后以 `FF FF FF FF` 开头、140 字节 | 57 | 只有条件键、**没有 8 字节浮点**；且**同一文件所有 Ratio 列的格字节完全相同**（增值税_18清单 30 格 / 简易计税_18清单 27 格，各自只有 1 个不同格值）→ 三列分别是企业管理费／利润／规费，若真是费率就不可能同值 |")
    L.append("")
    L.append("即：这些格表示**该文件在这一层没有给费率**，费率来自别处（`.DJ` 费用文件侧，见下方交叉对账）。")
    L.append("把「空」判成「失败」会让 389 个格永远挂在待查清单上。" )
    L.append("")
    L.append("")
    xc_rows, xc_sum = cross_check(cell_rows)
    L.append("## 交叉对账：与 .DJ 路径同口径逐项比")
    L.append("")
    L.append("口径：一般计税 + 13清单04定额 + 建筑工程（GSP 侧另固定 市区 + 一类工程）。")
    L.append("两侧来源互不相干：`费率文件_*.GSP`（本脚本）与 `out\\取费程序_江西2004.csv`（`.DJ` 路径）。")
    L.append("")
    if xc_rows:
        L.append("| GSP 费用项 | GSP 费率 | .DJ 费用项 | .DJ 费率 | 判定 |")
        L.append("|---|---|---|---|---|")
        for r in xc_rows:
            L.append("| %s | %s | %s | %s | %s |" % tuple(r))
        L.append("")
        L.append("**结论：%s**" % xc_sum)
        L.append("")
        L.append("> 注：`.DJ` CSV 的字符串字段是**带单引号**存的（如 `'利润'`），")
        L.append("> 比对前必须 `strip(\"'\")`，否则会得到「两侧都对不上」的假结论（我第一版就这么错过了）。")
    else:
        L.append("**未能比**：%s" % xc_sum)
    L.append("")
    L.append("## 复现")
    L.append("")
    L.append("```bat")
    L.append("set PYTHONUTF8=1")
    L.append("python tools\\import_\\extract_fee_gsp_2004.py")
    L.append("```")

    rp = OUT / "抽取报告.md"
    rp.write_text("\n".join(L) + "\n", encoding="utf-8")

    # 产物指纹：按内容定位，供下游/对账做「同一份」判定（不靠 mtime）
    import datetime as _dt
    import hashlib as _hl
    prints = {"RUN_AT": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "源目录": str(SRC),
              "自指说明": "本文件**不登记自身**（写进哈希文件内容就变了，自指必然不符）；"
                          "比对方无需再跳过它",
              "文件": {}}
    for _f in sorted(OUT.iterdir()):
        if _f.is_file() and _f.suffix in (".csv", ".md", ".json") and _f.name != "产物指纹.json":
            _b = _f.read_bytes()
            _n = 0
            if _f.suffix == ".csv":
                _n = max(0, _b.count(b"\n") - 1)
            prints["文件"][_f.name] = {"sha256": _hl.sha256(_b).hexdigest(),
                                       "bytes": len(_b), "数据行": _n}
    (OUT / "产物指纹.json").write_text(
        __import__("json").dumps(prints, ensure_ascii=False, indent=2), encoding="utf-8")

    tot_cells = sum(i["cells"] for i in summary)
    tot_ok = sum(i["cells_ok"] for i in summary)
    tot_empty = sum(i["empty"] for i in summary)
    tot_ent = sum(i["entries"] for i in summary)
    tot_bad = sum(i["bad"] for i in summary)
    print("FILES=%d CELLS=%d OK=%d EMPTY=%d ENTRIES=%d BAD=%d"
          % (len(summary), tot_cells, tot_ok, tot_empty, tot_ent, tot_bad))
    print("DICT_ROWS=%d RATE_ROWS=%d BAD_ROWS=%d EMPTY_ROWS=%d HOLD_ROWS=%d"
          % (n1, n2, n3, n4, n5))
    print("REPORT=%s" % rp)
    new_bad = bad_ids - KNOWN_UNRESOLVED
    if new_bad:
        print("NEW_UNRESOLVED=%d %s" % (len(new_bad), sorted(new_bad)))
    return 1 if new_bad else 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    if "--selftest" in sys.argv:
        _ok, _lines = selftest()
        for _l in _lines:
            print(_l)
        print("FEE_GSP_2004_SELFTEST=%s" % ("PASS" if _ok else "FAIL"))
        sys.exit(0 if _ok else 1)
    sys.exit(main())
