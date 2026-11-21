# -*- coding: utf-8 -*-
"""纯标准库读取广联达 GBQ4 导出的 .xls（BIFF8）。

不依赖 xlrd/openpyxl/LibreOffice：
  1) 自解析 OLE2 容器，取 Workbook 流
  2) 解析 SST（含 CONTINUE 分段）
  3) 解析 LABELSST / LABEL / RK / MULRK / NUMBER 单元格，按行列还原成表
GBQ4 导出件不合规（尾部未按 512 对齐、缺 DIMENSIONS），xlrd 会读成 0 行，
本模块不依赖这些记录，直接按记录链还原。
"""
import struct
import sys

SECT = 512
FREESECT = 0xFFFFFFFF
ENDOFCHAIN = 0xFFFFFFFE


# ---------------------------------------------------------------- OLE2
def ole_streams(data):
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("不是 OLE2 文件")
    sshift = struct.unpack_from("<H", data, 30)[0]
    n_fat = struct.unpack_from("<I", data, 44)[0]
    dir_start = struct.unpack_from("<I", data, 48)[0]
    difat_start = struct.unpack_from("<I", data, 68)[0]
    n_difat = struct.unpack_from("<I", data, 72)[0]
    ss = 1 << sshift

    difat = list(struct.unpack_from("<109I", data, 76))
    sec = difat_start
    guard = 0
    while sec not in (FREESECT, ENDOFCHAIN) and guard < n_difat + 1:
        off = SECT + sec * ss
        if off + ss > len(data):
            break
        vals = struct.unpack_from("<%dI" % (ss // 4), data, off)
        difat.extend(vals[:-1])
        sec = vals[-1]
        guard += 1

    fat = []
    for s in difat[:n_fat]:
        if s in (FREESECT, ENDOFCHAIN):
            continue
        off = SECT + s * ss
        if off + ss > len(data):
            continue
        fat.extend(struct.unpack_from("<%dI" % (ss // 4), data, off))

    def chain(start):
        out, cur, g = [], start, 0
        while cur not in (FREESECT, ENDOFCHAIN) and cur < len(fat) and g < 200000:
            out.append(cur)
            cur = fat[cur]
            g += 1
        return out

    def read(start, size=None):
        buf = b"".join(data[SECT + s * ss: SECT + (s + 1) * ss] for s in chain(start))
        return buf[:size] if size is not None else buf

    dirdata = read(dir_start)
    out = {}
    for i in range(0, len(dirdata) - 127, 128):
        e = dirdata[i:i + 128]
        nlen = struct.unpack_from("<H", e, 64)[0]
        name = e[:max(0, nlen - 2)].decode("utf-16-le", "replace")
        etype = e[66]
        start, size = struct.unpack_from("<II", e, 116)
        if etype == 2 and name:
            out[name] = read(start, size)
    return out


# ---------------------------------------------------------------- BIFF8
def records(stream):
    pos, n = 0, len(stream)
    while pos + 4 <= n:
        rid, rlen = struct.unpack_from("<HH", stream, pos)
        body = stream[pos + 4: pos + 4 + rlen]
        yield rid, body
        pos += 4 + rlen


def iter_records(stream):
    """同 records，但带流内绝对偏移（BOUNDSHEET 的 lbPlyPos 是绝对偏移，切表要用）。"""
    pos, n = 0, len(stream)
    while pos + 4 <= n:
        rid, rlen = struct.unpack_from("<HH", stream, pos)
        yield pos, rid, stream[pos + 4: pos + 4 + rlen]
        pos += 4 + rlen


def boundsheets(stream):
    """BOUNDSHEET（0x0085）：lbPlyPos(4) + grbit(2) + cch(1) + grbitChr(1) + 名称。

    GBQ4 的导出件只有一张「表-08 …」；多表文件必须按这个偏移切开，
    否则每张表的行都从 (0,0) 开始，会叠在同一张网格上，把 表-11/表-04 的格子混进清单表。
    """
    out = []
    for _pos, rid, body in iter_records(stream):
        if rid != 0x0085 or len(body) < 8:
            continue
        start = struct.unpack_from("<I", body, 0)[0]
        cch, flags = body[6], body[7]
        if flags & 0x01:
            nm = body[8:8 + cch * 2].decode("utf-16-le", "replace")
        else:
            nm = body[8:8 + cch].decode("latin-1", "replace")
        out.append({"name": nm, "pos": start})
    return out


def _sst_from(recs, cut):
    """SST 在 globals 里（第一张表 BOF 之前）。返回字符串表；失败退化为空表。"""
    for i, (pos, rid, body) in enumerate(recs):
        if pos >= cut:
            break
        if rid != 0x00FC:
            continue
        bodies = [body]
        for _p, rid2, body2 in recs[i + 1:]:
            if rid2 != 0x003C:
                break
            bodies.append(body2)
        try:
            return parse_sst(bodies)
        except Exception as e:      # 解析失败不致命，退回内联字符串
            print("SST 解析告警:", e, file=sys.stderr)
            return []
    return []


def _cells_from(recs, sst):
    """把一段记录（一张表）读成 {(row, col): value}。"""
    cells = {}
    for _pos, rid, body in recs:
        if rid == 0x00FD and len(body) >= 10:
            r, c, _xf, isst = struct.unpack_from("<HHHI", body, 0)
            cells[(r, c)] = sst[isst] if isst < len(sst) else ""
        elif rid == 0x0204 and len(body) >= 9:
            r, c, _xh, cch = struct.unpack_from("<HHHH", body, 0)
            grbit = body[8]
            if grbit & 0x01:
                cells[(r, c)] = body[9: 9 + cch * 2].decode("utf-16-le", "replace")
            else:
                cells[(r, c)] = body[9: 9 + cch].decode("latin-1", "replace")
        elif rid == 0x027E and len(body) >= 10:
            r, c, _xf, rk = struct.unpack_from("<HHHI", body, 0)
            cells[(r, c)] = rk_value(rk)
        elif rid == 0x00BD and len(body) >= 6:
            r, c1, _xf = struct.unpack_from("<HHH", body, 0)
            n = (len(body) - 6) // 6
            for k in range(n):
                rk = struct.unpack_from("<I", body, 4 + k * 6 + 2)[0]
                cells[(r, c1 + k)] = rk_value(rk)
        elif rid == 0x0203 and len(body) >= 14:
            r, c, _xf = struct.unpack_from("<HHH", body, 0)
            cells[(r, c)] = struct.unpack_from("<d", body, 6)[0]
    return cells


def read_workbook(path):
    """按表返回 cells：[{"name", "cells"}]。表名取自 BOUNDSHEET，切点取 lbPlyPos。

    单表文件与 read_xls 的 cells 完全一致（两本真实件实测 352 / 385 单元格）。
    """
    st = ole_streams(open(path, "rb").read())
    wb = st.get("Workbook") or st.get("Book")
    if not wb:
        raise ValueError("无 Workbook 流")
    recs = list(iter_records(wb))
    sheets = boundsheets(wb)
    if not sheets:
        sheets = [{"name": "", "pos": 0}]
    sst = _sst_from(recs, min(s["pos"] for s in sheets))
    out = []
    for i, s in enumerate(sheets):
        lo = s["pos"]
        hi = sheets[i + 1]["pos"] if i + 1 < len(sheets) else len(wb) + 1
        seg = [r for r in recs if lo <= r[0] < hi]
        out.append({"name": s["name"] or "Sheet%d" % (i + 1), "cells": _cells_from(seg, sst),
                    "n_records": len(seg)})
    return {"file": path, "sheets": out,
            "n_cells": sum(len(s["cells"]) for s in out)}


def parse_sst(bodies):
    """bodies: SST 主体 + 后续 CONTINUE 主体列表。返回字符串列表。"""
    segs = bodies
    si = 0
    cur = segs[0]
    p = 8                      # 跳过 total/unique
    total = struct.unpack_from("<I", cur, 4)[0] if len(cur) >= 8 else 0
    out = []

    def next_seg():
        nonlocal si, cur, p
        si += 1
        if si >= len(segs):
            return False
        cur = segs[si]
        p = 0
        return True

    while len(out) < total:
        # 需要 3 字节头
        if p + 3 > len(cur):
            if not next_seg():
                break
            continue
        cch = struct.unpack_from("<H", cur, p)[0]
        grbit = cur[p + 2]
        p += 3
        high = grbit & 0x01
        rich = (grbit >> 3) & 0x01
        ext = (grbit >> 2) & 0x01
        crun = 0
        cbext = 0
        if rich:
            if p + 2 > len(cur):
                if not next_seg():
                    break
            crun = struct.unpack_from("<H", cur, p)[0]
            p += 2
        if ext:
            if p + 4 > len(cur):
                if not next_seg():
                    break
            cbext = struct.unpack_from("<I", cur, p)[0]
            p += 4
        need = cch * (2 if high else 1)
        buf = bytearray()
        while need > 0:
            avail = len(cur) - p
            if avail <= 0:
                if not next_seg():
                    break
                # 续段首字节是新的 grbit（只对剩余字符有效）
                if p >= len(cur):
                    continue
                high = cur[p] & 0x01
                p += 1
                need = (cch - len(buf) // (2 if high else 1)) * (2 if high else 1)
                continue
            take = min(avail, need)
            if high and take % 2:
                take -= 1
                if take == 0:
                    if not next_seg():
                        break
                    high = cur[p] & 0x01
                    p += 1
                    continue
            buf += cur[p: p + take]
            p += take
            need -= take
        if high:
            s = buf.decode("utf-16-le", "replace")
        else:
            s = buf.decode("latin-1", "replace")
        out.append(s)
        if rich:
            p += crun * 4
        if ext:
            p += cbext
    return out


def rk_value(rk):
    if rk & 0x02:
        num = rk >> 2
        if num & 0x20000000:
            num -= 0x40000000
        num = float(num)
    else:
        num = struct.unpack("<d", b"\x00\x00\x00\x00" + struct.pack("<I", rk & 0xFFFFFFFC))[0]
    if rk & 0x01:
        num /= 100.0
    return num


BILL_SHEET_PREFIX = "表-08"


def read_xls(path, sheet=None):
    """单张表的 cells（兼容接口）：默认取「表-08 分部分项…清单与计价表」那一页。

    为什么不再合并：GBQ4 每张报表的行都从 (0,0) 起，多页件合并会把表-11/表-13/表-21
    的格子盖到表-08 的同一坐标上。2026-11-17 批量导出开了 5 张报表之后，
    `19#楼室外钢梯.xls` 从 1 页变 5 页，合并结果里表头三行被别页清空，
    `gccp_xlsx._header_map_rows` 直接抛「表-08 未找到表头」——就是这条路。
    合并结果从来不是任何消费者想要的（它们要的都是清单页），所以这里改成选页：
      1) 指定 sheet —— 精确名优先，其次前缀匹配；
      2) 未指定 —— 取名字以「表-08」开头的页；
      3) 都没有 —— 取第一张表（单表件的等价行为）。
    要多页请显式用 read_workbook。
    """
    sheets = read_workbook(path)["sheets"]
    if not sheets:
        return {}
    if sheet:
        for s in sheets:
            if s["name"] == sheet:
                return s["cells"]
        for s in sheets:
            if str(s["name"]).startswith(sheet):
                return s["cells"]
        raise KeyError("工作簿里没有表「%s」：%s" % (sheet, path))
    for s in sheets:
        if str(s["name"]).startswith(BILL_SHEET_PREFIX):
            return s["cells"]
    return sheets[0]["cells"]


def to_rows(cells):
    if not cells:
        return [], 0, 0
    maxr = max(r for r, _ in cells)
    maxc = max(c for _, c in cells)
    rows = [["" for _ in range(maxc + 1)] for _ in range(maxr + 1)]
    for (r, c), v in cells.items():
        if isinstance(v, float) and v == int(v):
            v = int(v)
        rows[r][c] = v
    return rows, maxr + 1, maxc + 1


def main(path, nrows=20):
    cells = read_xls(path)
    rows, nr, nc = to_rows(cells)
    print("单元格 %d ｜ %d 行 × %d 列" % (len(cells), nr, nc))
    for r in range(min(nrows, nr)):
        vals = []
        for c in range(nc):
            s = str(rows[r][c]).strip()
            if s:
                vals.append("%s:%s" % (chr(65 + c) if c < 26 else "C%d" % c, s[:16]))
        if vals:
            print("  r%-2d %s" % (r, " | ".join(vals)))


if __name__ == "__main__":
    main(sys.argv[1])
