# -*- coding: utf-8 -*-
"""解析 GBQ4(GrandSoft) 版 2017 江西定额库 -> 「子目 -> 人材机 + 用量」CSV（源只读）。"""
from __future__ import annotations

import csv
import io
import os
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = r"D:\Program Files (x86)\GrandSoft\数据库\江西\定额库"
OUTDIR = r"D:\dsh\计价软件\out"
RECON = r"D:\dsh\计价软件\_recon"


def ok_text(s: str) -> bool:
    return bool(s) and all(c.isprintable() for c in s)


def parse_rencai_index(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 13 <= n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        ln = d[i]; i += 1
        if not (1 <= ln <= 40) or i + ln + 8 > n:
            break
        code = d[i:i + ln]; i += ln
        i += 4                                   # flag
        off = struct.unpack_from("<i", d, i)[0]; i += 4
        try:
            rows.append((rid, code.decode("ascii"), off))
        except Exception:
            break
    return rows


def parse_res_rec(seg: bytes):
    """1B len + 名称GBK + 00 + 1B len + 单位 + ... + 单价(double)"""
    if not seg:
        return None
    ln = seg[0]
    if not (1 <= ln <= 60) or 1 + ln > len(seg):
        return None
    try:
        name = seg[1:1 + ln].decode("gbk")
    except Exception:
        return None
    if not ok_text(name) or not any("\u4e00" <= c <= "\u9fff" for c in name):
        return None
    k = 1 + ln
    if k < len(seg) and seg[k] == 0:
        k += 1
    unit = ""
    if k < len(seg) and 1 <= seg[k] <= 20 and k + 1 + seg[k] <= len(seg):
        try:
            u = seg[k + 1:k + 1 + seg[k]].decode("gbk")
            if ok_text(u) and len(u) <= 10:
                unit = u
                k = k + 1 + seg[k]
        except Exception:
            pass
    # 单价在记录内被写成两次，间距 8 或 9 字节；系数位(1.0/2.0)在前，单价在后，取最后一对。
    pairs = []
    for off in range(k, min(k + 96, len(seg) - 17)):
        v = struct.unpack_from("<d", seg, off)[0]
        if not (0.01 <= v <= 1e6):
            continue
        for gap in (8, 9):
            w = struct.unpack_from("<d", seg, off + gap)[0]
            if abs(v - w) <= 1e-6 * max(1.0, abs(v)):
                pairs.append((off, round(v, 4)))
                break
    price = None
    if pairs:
        price = next((v for _, v in pairs if v > 3.0), pairs[0][1])
    if price is None:
        for off in range(k, min(k + 96, len(seg) - 7)):
            v = struct.unpack_from("<d", seg, off)[0]
            if 1.0 < v < 1e6:
                price = round(v, 4)
                break
    return name, unit, price


def parse_item_index(fn):
    d = open(fn, "rb").read()
    rows, i, n = [], 0, len(d)
    while i + 13 <= n:
        rid = struct.unpack_from("<i", d, i)[0]; i += 4
        ln = d[i]; i += 1
        if not (1 <= ln <= 40) or i + ln + 8 > n:
            break
        code = d[i:i + ln]; i += ln
        i += 4
        off = struct.unpack_from("<i", d, i)[0]; i += 4
        try:
            rows.append((rid, code.decode("ascii"), off))
        except Exception:
            break
    return rows


def extract_consum(seg: bytes, idset: set, base=None, with_cat=False):
    """在记录内找 (i32 人材机id, f64 用量) 对。

    真实布局（2001/2004/2017 一致，25 字节/条）：
        i32 id | f64 用量 | 0x01 | 1B 类别(01人工 02材料 03机械) | 3B 00 | f64 用量(复核)
    早期版本用宽松扫描，会把 `01 02 00 00 00` 里的 `02 00 00 00` 当成 id=2，
    在 2001/2004（id 空间仅 0~3117）上产生大量伪项，故改为按 25 字节签名校验。
    """
    n = len(seg)
    out = []
    big = bool(idset) and max(idset) >= 100000
    for i in range(0, n - 24):
        rid = struct.unpack_from("<i", seg, i)[0]
        if rid not in idset:
            continue
        v = struct.unpack_from("<d", seg, i + 4)[0]
        if not (0 < v < 1e5):
            continue
        if big:
            # 2017：id 84 万级，误报风险低；排除「01 0X 00 00 00」标记的中间位置
            if i >= 1 and seg[i - 1] == 0x01 and seg[i + 1:i + 4] == b"\x00\x00\x00":
                continue
        if not big:
            # 2001/2004：id 空间小（0~3 千），靠「01 | 类别 | 000」结构确认
            if seg[i + 12] != 0x01:
                continue
            if seg[i + 13] not in (1, 2, 3, 4):
                continue
            if seg[i + 14:i + 17] != b"\x00\x00\x00":
                continue
        cat = seg[i + 13]
        out.append((rid, round(v, 6), cat) if with_cat else (rid, round(v, 6)))
    seen, uniq = set(), []
    for t in out:
        if t in seen:
            continue
        seen.add(t)
        uniq.append(t)
    return uniq


def _unit_after(seg, k):
    """k 之后若紧跟 1B len + 单位，返回 (unit, 结束位置)。"""
    for off in range(k, min(k + 4, len(seg) - 1)):
        ln = seg[off]
        if not (1 <= ln <= 20) or off + 1 + ln > len(seg):
            continue
        try:
            u = seg[off + 1:off + 1 + ln].decode("gbk")
        except Exception:
            continue
        if ok_text(u) and len(u) <= 8 and all(
                c.isalnum() or c in "./^·²³%()" or "\u4e00" <= c <= "\u9fff" for c in u):
            return u, off + 1 + ln
    return None, None


def find_name_unit(seg: bytes):
    """优先取「长度前缀 + 中文名 + 紧跟单位」的最靠前配对；否则退化取最长中文串。"""
    best_long, bestpos = "", -1
    for i in range(0, len(seg) - 2):
        ln = seg[i]
        if not (4 <= ln <= 120) or i + 1 + ln > len(seg):
            continue
        try:
            s = seg[i + 1:i + 1 + ln].decode("gbk")
        except Exception:
            continue
        if not (ok_text(s) and any("\u4e00" <= c <= "\u9fff" for c in s)):
            continue
        if len(s) > len(best_long):
            best_long, bestpos = s, i
        u, _ = _unit_after(seg, i + 1 + ln)
        if u:
            return s, u
    unit = ""
    if bestpos >= 0:
        u, _ = _unit_after(seg, bestpos + 1 + len(best_long.encode("gbk")))
        unit = u or ""
    return best_long, unit


def find_base_price(seg: bytes, name: str):
    """基价 = 名称之后第一个落在 (0.01, 1e7) 的 double（兼容 2017 的 ff×4 分隔与 2001 的整数前缀）。"""
    pos = seg.find(name.encode("gbk"))
    if pos < 0:
        return None
    start = pos + len(name.encode("gbk"))
    # 首选：单位后紧跟的 ff ff ff ff 分隔符之后的 double（2017 格式）
    mk = seg.find(b"\xff\xff\xff\xff", start)
    if 0 <= mk <= start + 40 and mk + 12 <= len(seg):
        v = struct.unpack_from("<d", seg, mk + 4)[0]
        if 0.01 < v < 1e7:
            return round(v, 4)
        # 修缮等册的「ff 多组 + 编号」变体经实测净效果为负，已回滚，交由下方通用规则
    # 回退：第一个落在 (0.01, 1e7) 的 double（2001/2004 格式）
    for off in range(start, min(start + 160, len(seg) - 7)):
        v = struct.unpack_from("<d", seg, off)[0]
        if 0.01 < v < 1e7:
            return round(v, 4)
    return None


def parse_three_fees(seg: bytes, name: str, base):
    """读出子目的「人工费 / 材料费 / 机械费」分解。

    布局：ff×4 | 1B len + 编号 | 00 | f64 人工费 | f64 材料费 | f64 机械费
    同一条记录里常有多个 ff×4 标记（基价前后各一），逐个尝试，
    取「三费之和≈基价」的那组，保证取到的是费用分解而不是别的数。
    """
    pos = seg.find(name.encode("gbk"))
    if pos < 0:
        return None
    start = pos + len(name.encode("gbk"))
    limit = min(start + 90, len(seg))
    best = None
    i = start
    while True:
        mk = seg.find(b"\xff\xff\xff\xff", i, limit)
        if mk < 0:
            break
        p = mk
        while p + 4 <= len(seg) and seg[p:p + 4] == b"\xff\xff\xff\xff":
            p += 4
        if p < len(seg) and 1 <= seg[p] <= 8:
            q = p + 1 + seg[p]
            if q < len(seg) and seg[q] == 0:
                q += 1
            if q + 24 <= len(seg):
                a, b, c = struct.unpack_from("<3d", seg, q)
                if all(-1e5 < x < 1e7 for x in (a, b, c)):
                    err = abs((a + b + c) - base) if base else 0
                    if best is None or err < best[0]:
                        best = (err, (round(a, 4), round(b, 4), round(c, 4)))
        i = mk + 4
    return best[1] if best else None


def main() -> int:
    buf = io.StringIO()

    def p(*a):
        s = " ".join(str(x) for x in a)
        buf.write(s + "\n")
        print(s)

    total_rows, total_items = 0, 0
    all_rows = []
    chk_ok, chk_bad, chk_skip = 0, 0, 0
    bad_samples = []
    dirs = []
    for y in sorted(os.listdir(BASE)):
        yd = os.path.join(BASE, y)
        if not os.path.isdir(yd):
            continue
        for cat in sorted(os.listdir(yd)):
            cd = os.path.join(yd, cat)
            if not os.path.isdir(cd):
                continue
            for bk in sorted(os.listdir(cd)):
                sub = os.path.join(cd, bk, "数据")
                if os.path.exists(os.path.join(sub, "子目索引1.Index")):
                    dirs.append((y + " / " + bk, sub))
    p("发现 GBQ4 明文定额库册数：%d" % len(dirs))
    for d0, _ in dirs:
        p("   " + d0)

    import collections
    # 第一遍：收集子目，并用「单材料子目 基价/用量」反推权威单价（同一 id 全库唯一）
    items = []
    vote = collections.defaultdict(collections.Counter)
    id2res_map = {}
    for d0, sub in dirs:
        ri = parse_rencai_index(os.path.join(sub, "人材机索引1.Index"))
        rdat = open(os.path.join(sub, "人材机数据1.dat"), "rb").read()
        id2res = {}
        for k, (rid, code, off) in enumerate(ri):
            end = ri[k + 1][2] if k + 1 < len(ri) else len(rdat)
            rec = parse_res_rec(rdat[off:end])
            if rec:
                id2res[rid] = (code,) + rec
                id2res_map[(d0, rid)] = id2res[rid]
        ii = parse_item_index(os.path.join(sub, "子目索引1.Index"))
        data = open(os.path.join(sub, "子目数据1.dat"), "rb").read()
        idset = set(id2res)
        got = 0
        for k, (rid, code, off) in enumerate(ii):
            end = ii[k + 1][2] if k + 1 < len(ii) else len(data)
            if not (0 <= off < end <= len(data)):
                continue
            seg = data[off:end]
            name, unit = find_name_unit(seg)
            bp = find_base_price(seg, name) if name else None
            cr = extract_consum(seg, idset, bp, with_cat=True)
            if cr:
                got += 1
            fees = parse_three_fees(seg, name, bp) if (name and bp and bp > 0) else None
            items.append((d0, code, name, unit, bp, cr, fees))
            if len(cr) == 1 and bp and bp > 0 and cr[0][1] > 0:
                vote[cr[0][0]][round(bp / cr[0][1], 4)] += 1
        p("[%s] 子目 %d 条，有消耗量 %d 条，人材机 %d(id对齐 %d)"
          % (d0, len(ii), got, len(ri), len(id2res)))
        total_rows += len(ii)
        total_items += got

    auth = {rid: c.most_common(1)[0][0] for rid, c in vote.items()}
    p("\n单材料反推可定单价的人材机：%d 个" % len(auth))

    # 第二遍：装配明细行
    all_rows = []
    for d0, code, name, unit, bp, cr, fees in items:
        for resid, used, cat in cr:
            rc = id2res_map.get((d0, resid))
            if rc is None:
                continue
            # 字段单价优先（已验证与定额编制口径一致），缺失时才用单材料反推值
            price = rc[3] if rc[3] else auth.get(resid)
            all_rows.append((d0, code, name, unit, bp, resid,
                             rc[0], rc[1], rc[2], price, used, cat))

    # 基价自校验：Σ(用量×单价) 应等于子目基价
    import collections
    grp = collections.OrderedDict()
    for r in all_rows:
        grp.setdefault((r[0], r[1]), {"base": r[4], "sum": 0.0, "n": 0})
        g = grp[(r[0], r[1])]
        g["n"] += 1
        if r[9] and r[11] in (1, 2, 3):
            g["sum"] += r[10] * r[9]
    for (proj, code), g in grp.items():
        b = g["base"]
        if not b or b <= 0:
            chk_skip += 1
            continue
        if abs(g["sum"] - b) <= max(0.02, b * 0.005):
            chk_ok += 1
        else:
            chk_bad += 1
            if len(bad_samples) < 8:
                bad_samples.append((proj[:12], code, round(b, 2), round(g["sum"], 2), g["n"]))

    p("\n基价自校验：通过 %d / 偏差 %d / 无基价 %d（容差 0.5%%）"
      % (chk_ok, chk_bad, chk_skip))
    for s in bad_samples:
        p("   偏差样例 %s %s 基价=%s 累加=%s 行数=%s" % s)

    p("\n合计：子目 %d 条，其中有消耗量 %d 条；消耗量明细 %d 行"
      % (total_rows, total_items, len(all_rows)))
    p("\n样例（每个材料一行）：")
    for r in all_rows[:15]:
        p("   %-8s %-26s %-7s 基价=%-9s | %-8s %-12s %-10s %-5s 用量=%s"
          % (r[1], (r[2] or "")[:24], r[3], r[4], r[5], (r[7] or "")[:10], r[8], r[9], r[10]))

    os.makedirs(OUTDIR, exist_ok=True)
    fp = os.path.join(OUTDIR, "gbq4_quota_consum.csv")
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["册", "子目编号", "子目名称", "子目单位", "基价",
                    "人材机ID", "人材机编号", "人材机名称", "人材机单位", "单价", "消耗量", "类别"])
        w.writerows(all_rows)
    p("\n已写出 %s（%d 行）" % (fp, len(all_rows)))

    # 三费分解（人工费 / 材料费 / 机械费），定额编制口径，直接来自记录
    fpp = os.path.join(OUTDIR, "gbq4_quota_fees.csv")
    nfee = nclose = 0
    with open(fpp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["册", "子目编号", "子目名称", "子目单位", "基价",
                    "人工费", "材料费", "机械费", "三费合计", "差额", "是否闭合"])
        for d0, code, name, unit, bp, cr, fees in items:
            if not fees or not bp or bp <= 0:
                continue
            a, b, c = fees
            s3 = a + b + c
            closed = abs(s3 - bp) <= max(0.02, bp * 0.005)
            nfee += 1
            nclose += 1 if closed else 0
            w.writerow([d0, code, name, unit, round(bp, 4),
                        a, b, c, round(s3, 4), round(s3 - bp, 4),
                        "是" if closed else "否"])
    p("已写出 %s（%d 子目，三费闭合 %d，%.1f%%）"
      % (fpp, nfee, nclose, 100.0 * nclose / nfee if nfee else 0))

    os.makedirs(RECON, exist_ok=True)
    open(os.path.join(RECON, "gbq4_parse.txt"), "w", encoding="utf-8").write(buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
