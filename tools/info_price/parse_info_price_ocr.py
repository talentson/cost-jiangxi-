# -*- coding: utf-8 -*-
"""解析 2016—2022 期《江西省材料价格参考信息》——带坐标 OCR 版（.ocr.jsonl）。

背景：2016—2022 期 PDF 文本层是自定义字库编码（抽出即乱码），必须 OCR；
ocr_rapid.py 的纯文本输出丢坐标，无法定位行与列。本脚本消费 ocr_blocks.py 产出的
.ocr.jsonl（每块 page/x0/y0/x1/y1/text/score）。

解析策略（v2，行语义优先，不依赖表头列边界）：
  1) 用「材料名称」锚块确定表头底边 hy1；有表头的页 = 表格页；其后紧邻、行数够的页按续页处理。
  2) 表头下方按 y 聚类成行（行内块 y 抖动 ±4px，行距 ~45px）。
  3) 每行按语义取列：税率=唯一「N%」块；价格=税率左侧最右的小数块；单位=价格左侧最近的
     短文本块；序号=最左侧整数块；名称/规格=单位左侧非数字块按 x 排序。
  4) 无「价格+税率」的行按分节标题或换行续行处理。

表格口径：2021 期只有一列「信息参考价（元）」+「增值税税率」，无设区市分列 → 城市记「全省」。

用法：
  <py> parse_info_price_ocr.py --jsonl <file.ocr.jsonl> [--issue 2021-06] [--out-dir DIR] [--out CSV]
"""
import argparse
import csv
import glob
import json
import os
import re
import sys
from collections import defaultdict

CITY_DEFAULT = ["南昌", "九江", "上饶", "抚州", "宜春", "吉安", "赣州", "景德镇", "萍乡", "新余", "鹰潭"]
FIELDS = ["期号", "年", "月", "页码", "序号", "材料名称", "规格型号", "单位", "城市", "城市上级",
          "价格", "税率", "分节", "备注", "来源PDF", "单位状态"]

SEC_RE = re.compile(r"^[一二三四五六七八九十]+、")
NUM_RE = re.compile(r"^\d{1,4}$")
PRICE_RE = re.compile(r"^\d+(?:\.\d{1,3})?$")
DEC_RE = re.compile(r"^\d+\.\d{1,3}$")
# 多档价单元格：5200/6040/6867（同规格按等级分档，档位标签在备注列）
MULTI_RE = re.compile(r"^\d+(?:\.\d{1,3})?(?:/\d+(?:\.\d{1,3})?)+$")
TAX_RE = re.compile(r"^\d{1,2}%$")
# 多档价：一格写多个价，如 609/718/845、5200/6040/6867（按档位分档，档位标签在备注列）
MULTI_RE = re.compile(r"^\d+(?:\.\d{1,3})?(?:/\d+(?:\.\d{1,3})?)+$")
HEADER_WORDS = {"序号", "材料名称", "规格及型号", "规格型号", "型号、规格", "单位", "备注",
                "信息参考价", "增值税税率", "增值税", "税率", "(元)", "（元）", "价格信息"}


def load_blocks(path):
    per_page = defaultdict(list)
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            b = json.loads(line)
            per_page[b["page"]].append(b)
    return per_page


def yc(b):
    return (b["y0"] + b["y1"]) / 2


def xc(b):
    return (b["x0"] + b["x1"]) / 2


def header_bottom(blocks):
    """表头：含「材料名称」的锚块所在水平带（±40px）的最大 y1。"""
    anchor = None
    for b in blocks:
        if "材料名称" in b["text"]:
            anchor = b
            break
    if anchor is None:
        return None
    ay = yc(anchor)
    band = [b for b in blocks if abs(yc(b) - ay) <= 40]
    if not band:
        return None
    txt = "".join(b["text"] for b in band)
    if "单位" not in txt or ("规格" not in txt and "型号" not in txt):
        return None
    return max(b["y1"] for b in band)


def cluster_rows(blocks, gap=22.0):
    """按 y 中心聚类成行；返回每行的块列表（按 x 排序）。"""
    if not blocks:
        return []
    bs = sorted(blocks, key=yc)
    groups = [[bs[0]]]
    for b in bs[1:]:
        if yc(b) - yc(groups[-1][-1]) <= gap:
            groups[-1].append(b)
        else:
            groups.append([b])
    out = []
    for g in groups:
        g.sort(key=lambda b: b["x0"])
        out.append(g)
    return out


def row_of(cluster):
    """把一行块解析成 (seq,name,spec,unit,price,tax,remark) 或 None。"""
    texts = [b["text"].strip() for b in cluster]
    if not any(TAX_RE.match(t) for t in texts):
        return None
    # 税率列（最右一个 %）
    tax_blocks = [b for b in cluster if TAX_RE.match(b["text"].strip())]
    tax_b = max(tax_blocks, key=lambda b: b["x1"])
    left = [b for b in cluster if b["x1"] <= tax_b["x0"] + 2]
    # 价格：税率左侧最右的小数块或多档价块；退化为最右整数块
    price_b = None
    decs = [b for b in left if DEC_RE.match(b["text"].strip()) or MULTI_RE.match(b["text"].strip())]
    if decs:
        price_b = max(decs, key=lambda b: b["x1"])
    else:
        nums = [b for b in left if PRICE_RE.match(b["text"].strip())]
        if not nums:
            return None
        price_b = max(nums, key=lambda b: b["x1"])
    # 单位：价格左侧 220px 内、非数字、短文本
    unit_b = None
    for b in sorted([b for b in left if b["x1"] <= price_b["x0"] + 2], key=lambda b: -b["x1"]):
        t = b["text"].strip()
        if PRICE_RE.match(t) or NUM_RE.match(t) or MULTI_RE.match(t):
            continue
        if len(t) > 8:
            break
        if price_b["x0"] - b["x1"] > 240:
            break
        unit_b = b
        break
    # 名称/规格：单位左侧（无单位则价格左侧）非数字块按 x 排序
    right_bound = unit_b["x0"] if unit_b else price_b["x0"]
    name_parts = []
    for b in left:
        if b["x1"] > right_bound + 2:
            continue
        t = b["text"].strip()
        if not t or PRICE_RE.match(t) or NUM_RE.match(t) or TAX_RE.match(t) or MULTI_RE.match(t):
            continue
        if t in HEADER_WORDS:
            continue
        name_parts.append((b["x0"], t))
    name_parts.sort()
    if not name_parts:
        return None
    name = name_parts[0][1]
    spec = " ".join(t for _x, t in name_parts[1:])
    # 序号：最左整数块（在名称左侧）
    seq = ""
    for b in left:
        t = b["text"].strip()
        if b["x0"] >= name_parts[0][0] - 2:
            break
        if NUM_RE.match(t):
            seq = t
            break
    # 档位标签（多档价）：税率右侧、含 '/' 的块
    tiers = ""
    for b in cluster:
        if b["x0"] < tax_b["x1"]:
            continue
        t = b["text"].strip()
        if "/" in t and not PRICE_RE.match(t) and not MULTI_RE.match(t):
            tiers = t
            break
    return (seq, name, spec, (unit_b["text"].strip() if unit_b else ""),
            price_b["text"].strip(), tax_b["text"].strip(), tiers)


def rotate_blocks(blocks):
    """把竖向排版（90°旋转）的页块转正：块高 >> 块宽 视为旋转页。

    旋转页上「表列」沿 y 分布、「表行」沿 x 分布，故用转置 (x,y) → (y,x) 还原：
    同一行的单元格共享原 x → 转置后共享 y。
    转置后仍是**镜像**的（序号在右、税率在左），因此再做一次 x 镜像 `x' = Xspan - x`，
    使列序恢复为「序号 | 材料名称 | 规格 | 单位 | 各市 | 税率」。
    返回 (blocks, rotated)；rotated=True 时坐标已转正+镜像。
    """
    tall = sum(1 for b in blocks if (b["y1"] - b["y0"]) > 1.6 * max(1.0, b["x1"] - b["x0"]))
    if tall < 0.3 * max(1, len(blocks)):
        return blocks, False
    tmp = []
    for b in blocks:
        tmp.append({"page": b["page"], "x0": b["y0"], "x1": b["y1"],
                    "y0": b["x0"], "y1": b["x1"],
                    "text": b["text"], "score": b["score"]})
    xspan = max(b["x1"] for b in tmp)
    out = []
    for b in tmp:
        out.append({"page": b["page"], "x0": xspan - b["x1"], "x1": xspan - b["x0"],
                    "y0": b["y0"], "y1": b["y1"], "text": b["text"], "score": b["score"]})
    return out, True


# ---------------------------------------------------------------- 竖向分市价表（rotate 页专用）
CITY_TOKENS = CITY_DEFAULT + ["抚州", "景德镇"]
CITY_RE = re.compile(r".+(?:市|县|区)$")
HEADER_TOKENS = ["序号", "材料名称", "产品名称", "产品名称及规格", "规格及型号", "规格型号",
                 "型号、规格", "型号规格", "单位", "增值税税率", "税率", "信息参考价",
                 "价格信息", "备注"]
_CITY_SORTED = sorted(set(CITY_TOKENS), key=len, reverse=True)
_HDR_SORTED = sorted(HEADER_TOKENS, key=len, reverse=True)


def is_city_token(t):
    t = str(t).strip()
    if not t or t in HEADER_TOKENS:
        return False
    return t in CITY_TOKENS or bool(CITY_RE.match(t)) or t in ("庐山", "共青城", "柴桑")


def page_title_city(blocks):
    """从页标题（含「…各…价格…表」）里取所属设区市，如「九江市各（县、市、山）…」→ 九江市。"""
    for b in sorted(blocks, key=lambda b: b["y0"]):
        t = b["text"].strip()
        if len(t) >= 8 and ("各" in t and "价格" in t):
            for c in CITY_DEFAULT:
                if c in t:
                    return c + "市"
    return ""


def split_header_text(text):
    """把 OCR 合并的表头块切成列标签：如「抚州景德镇增值税税率」→['抚州','景德镇','增值税税率']；
    「单位南昌」→['单位','南昌']；「共青城市修水县」→['共青城市','修水县']。
    按已知词表贪婪最长匹配，未识别字符并入上一标签。"""
    t = str(text).replace(" ", "").replace("　", "")
    toks, i = [], 0
    while i < len(t):
        hit = None
        for w in _CITY_SORTED + _HDR_SORTED:
            if t.startswith(w, i):
                hit = w
                break
        if hit is None:
            # 城市/县区名通配：取到下一个 市/县/区 为止（限 2~5 字）
            m = re.match(r"([\u4e00-\u9fa5]{1,4}(?:市|县|区))", t[i:])
            if m:
                hit = m.group(1)
        if hit:
            toks.append(hit)
            i += len(hit)
        else:
            if toks:
                toks[-1] += t[i]
            else:
                toks.append(t[i])
            i += 1
    return toks


def build_columns(rot):
    """从表头带（含「材料名称」或「规格」或城市名）构建列映射：{token: (cx0,cx1,center)}。
    合并块按字符数在块内**从左到右**均分（镜像后阅读顺序即左→右）。"""
    # 表头带：同一 y 带内出现 ≥3 个城市名或含「材料名称」
    rows = cluster_rows(rot, gap=24.0)
    best = None
    for g in rows:
        txt = "".join(b["text"] for b in g)
        ncity = sum(1 for c in CITY_TOKENS if c in txt)
        if ("材料名称" in txt or "规格" in txt) and ncity >= 2:
            best = g
            break
    if best is None:
        return {}, None
    cols = {}
    hy = max(b["y1"] for b in best)
    for b in sorted(best, key=lambda b: b["x0"]):
        toks = split_header_text(b["text"])
        if not toks:
            continue
        total = sum(max(1, len(x)) for x in toks)
        x = b["x0"]
        span = max(1.0, b["x1"] - b["x0"])
        for tk in toks:
            w = span * max(1, len(tk)) / total
            key = ("税率" if "税率" in tk else
                   "单位" if tk == "单位" else
                   "名称" if "材料名称" in tk else
                   "规格" if "规格" in tk or "型号" in tk else
                   "序号" if tk == "序号" else tk)
            if key in cols:            # 同名列取第一个（表头偶有重复打印）
                x += w
                continue
            cols[key] = (x, x + w, x + w / 2.0)
            x += w
    return cols, hy


UNIT_TOKENS = {"t", "T", "m", "m2", "m3", "kg", "吨", "米", "只", "个", "套", "根", "块", "张",
               "台班", "组", "桶", "卷", "千块", "m2/m3", "t/d", "套.天", "吨.天"}


def infer_unit_column(rot, cols):
    """表头缺「单位」列时，用数据块里单位类短文本的 x 众数定位单位列（数据驱动，不猜值）。
    仅在该 x 落在「规格列右侧 ~ 第一个城市列左侧」之间时才采纳，避免抢规格列。"""
    if "单位" in cols or not cols:
        return cols
    from collections import Counter
    left_bound = cols.get("规格", cols.get("名称", (0, 0, 0)))[1]
    city_lefts = [v[0] for k, v in cols.items() if is_city_token(k)]
    right_bound = min(city_lefts) if city_lefts else 10 ** 6
    xs = Counter()
    for b in rot:
        t = b["text"].strip()
        if t in UNIT_TOKENS:
            c = xc(b)
            if left_bound - 10 <= c <= right_bound + 10:
                xs[int(round(c / 20.0)) * 20] += 1
    if not xs:
        return cols
    cx, n = xs.most_common(1)[0]
    if n < 3:
        return cols
    cols = dict(cols)
    cols["单位"] = (cx - 28.0, cx + 28.0, float(cx))
    return cols


def _nearest_col(cols, xc_, tol=1.0):
    best, bd = None, 1e9
    for k, (c0, c1, cc) in cols.items():
        d = abs(xc_ - cc)
        if d < bd:
            best, bd = k, d
    if best is None:
        return None
    c0, c1, cc = cols[best]
    width = max(30.0, c1 - c0)
    return best if bd <= width * tol else None


def header_bands(rot):
    """找页内所有表头带（可按 y 排序），用于「同页多表」分段。
    表头带判据：同一 y 带内出现「名称/规格」且出现「序号/单位/税率」任一。"""
    bands = []
    rows = cluster_rows(rot, gap=24.0)
    for g in rows:
        txt = "".join(b["text"] for b in g)
        if ("名称" in txt or "规格" in txt) and any(k in txt for k in ("序号", "单位", "税率")):
            bands.append((min(b["y0"] for b in g), max(b["y1"] for b in g), g))
    return bands


def parse_page_columns(blocks_rot, issue, pno, src, out_rows, state):
    """竖向/分市价表：一数据行 → 每市（或每县区）一行；**同页多表**按表头带分段，各段用各段列。
    城市只取本段表头城市列；落不进任列写「分市·待核实」并记 x，不猜、不继承上页。"""
    bands = header_bands(blocks_rot)
    if bands:
        total = 0
        for i, (y0, y1, g) in enumerate(bands):
            nxt = bands[i + 1][0] if i + 1 < len(bands) else None
            seg = [b for b in blocks_rot
                   if b["y0"] >= y1 - 2 and (nxt is None or b["y0"] < nxt - 2)]
            cols, hy = build_columns_from_band(g)
            if not cols:
                continue
            total += _emit_segment(seg, cols, hy, blocks_rot, issue, pno, src, out_rows, state)
        if total:
            state["seg_pages"] = state.get("seg_pages", 0) + 1
            return total
    cols, hy = build_columns(blocks_rot)
    cols = infer_unit_column(blocks_rot, cols)
    # 表头继承**仅当**本页既无城市/县区标签、也无任何表头标签时才允许；
    # 县区页常把表头写作「产品名称」，认不出时宁可不解析，也不许沿用上页的设区市列（会污染 A10）。
    if not cols and state.get("cols"):
        has_city_hint = any(is_city_token(b["text"].strip()) for b in blocks_rot)
        has_hdr_hint = any(any(t in b["text"] for t in ("序号", "名称", "规格", "单位", "税率"))
                           for b in blocks_rot)
        if not has_city_hint and not has_hdr_hint:
            cols, hy = state["cols"], state.get("hy")
            state["cols_inherited"] = state.get("cols_inherited", 0) + 1
    if not cols:
        return 0
    state["cols"], state["hy"] = cols, hy
    body = [b for b in blocks_rot if hy is None or yc(b) > hy + 2]
    return _emit_segment(body, cols, hy, blocks_rot, issue, pno, src, out_rows, state)


def build_columns_from_band(band):
    """用给定表头带构建列映射（同 build_columns 的解析，只是表头带由调用方指定）。"""
    cols = {}
    hy = max(b["y1"] for b in band)
    for b in sorted(band, key=lambda b: b["x0"]):
        toks = split_header_text(b["text"])
        if not toks:
            continue
        total = sum(max(1, len(x)) for x in toks)
        x = b["x0"]
        span = max(1.0, b["x1"] - b["x0"])
        for tk in toks:
            w = span * max(1, len(tk)) / total
            key = ("税率" if "税率" in tk else
                   "单位" if tk == "单位" else
                   "名称" if ("材料名称" in tk or "产品名称" in tk) else
                   "规格" if "规格" in tk or "型号" in tk else
                   "序号" if tk == "序号" else tk)
            if key in cols:
                x += w
                continue
            cols[key] = (x, x + w, x + w / 2.0)
            x += w
    return cols, hy


def _emit_segment(body, cols, hy, blocks_all, issue, pno, src, out_rows, state):
    """一段（一个表头带之下）的行解析：列由本段表头决定，城市只取本段城市列。"""
    owner_city = page_title_city(blocks_all) or state.get("owner_city", "")
    if owner_city:
        state["owner_city"] = owner_city
    county_mode = any(is_city_token(k) and not k.endswith("市") for k in cols) and owner_city
    if not county_mode and any(is_city_token(k) and k in CITY_DEFAULT for k in cols):
        county_mode = False
    n = 0
    for g in cluster_rows(body, gap=22.0):
        texts = [b["text"].strip() for b in g]
        if not any(TAX_RE.match(t) for t in texts):
            joined = "".join(texts)
            if SEC_RE.match(joined) and len(joined) <= 24:
                state["section"] = joined
            continue
        name = spec = unit = ""
        for b in sorted(g, key=lambda b: b["x0"]):
            key = _nearest_col(cols, xc(b)) if cols else None
            t = b["text"].strip()
            if not t or TAX_RE.match(t) or DEC_RE.match(t) or NUM_RE.match(t):
                continue
            if key == "名称":
                name = name or t
            elif key == "规格":
                spec = (spec + " " + t).strip()
            elif key == "单位":
                unit = unit or t
        if not name:
            cand = [b["text"].strip() for b in g
                    if any("\u4e00" <= c <= "\u9fff" for c in b["text"])
                    and 2 <= len(b["text"].strip()) <= 20 and not is_city_token(b["text"].strip())]
            name = cand[-1] if cand else ""
        if not unit:
            u = [b["text"].strip() for b in g if b["text"].strip() in UNIT_TOKENS]
            if u:
                unit = u[-1]
        if not name:
            continue
        seq = ""
        for b in sorted(g, key=lambda b: b["x0"]):
            if NUM_RE.match(b["text"].strip()):
                seq = b["text"].strip()
                break
        tax = ""
        for b in g:
            if TAX_RE.match(b["text"].strip()):
                tax = b["text"].strip()
                break
        tier_txt = ""
        for b in sorted(g, key=lambda b: b["x0"]):
            t = b["text"].strip()
            if "/" in t and not MULTI_RE.match(t) and not PRICE_RE.match(t) and any(c.isalpha() for c in t):
                tier_txt = t
                break
        tiers = [x.strip() for x in tier_txt.split("/") if x.strip()] if tier_txt else []
        prices = []
        for b in sorted(g, key=lambda b: b["x0"]):
            t = b["text"].strip()
            if not (DEC_RE.match(t) or MULTI_RE.match(t) or (PRICE_RE.match(t) and len(t) >= 3)):
                continue
            key = _nearest_col(cols, xc(b)) if cols else None
            city = key if (key and is_city_token(key)) else "分市·待核实"
            if MULTI_RE.match(t):
                parts = [p for p in t.split("/") if p]
                for i, pv in enumerate(parts):
                    tier = tiers[i] if i < len(tiers) else ""
                    prices.append((city, pv, round(xc(b)), tier))
            else:
                prices.append((city, t, round(xc(b)), ""))
        for city, price, xc_, tier in prices:
            if city == "分市·待核实":
                note = "分市表·列位未解 x=%d" % xc_
            elif county_mode:
                note = "县级分市表·所属%s·表头列位" % owner_city
            else:
                note = "分市表·表头列位"
            if tier:
                note += "·多档价按档位拆分"
            spec2 = (spec + " " + tier).strip() if tier else spec
            out_rows.append({"期号": issue, "年": issue[:4], "月": issue[5:7], "页码": pno,
                             "序号": seq, "材料名称": name, "规格型号": spec2, "单位": unit,
                             "城市": city, "价格": price, "税率": tax,
                             "分节": state.get("section", ""), "备注": note, "来源PDF": src,
                             "城市上级": owner_city if county_mode else ""})
            n += 1
    return n


def split_multi_price(price_text, tier_text):
    """处理「318/376/450」这类多档价格：价格按 '/' 拆，与档位标签一一对应。"""
    if "/" not in price_text:
        return None
    parts = [p.strip() for p in price_text.split("/") if p.strip()]
    if not parts or not all(DEC_RE.match(p) or PRICE_RE.match(p) for p in parts):
        return None
    tiers = [t.strip() for t in tier_text.split("/") if t.strip()] if tier_text else []
    return list(zip(tiers, parts))


def parse_page(blocks, issue, pno, src, out_rows, state):
    upright = any(b.get("upright") for b in blocks)
    if upright:
        # 已转正的页（ocr_rotated_pages.py 产出）：直接列解析，不做旋转/镜像
        n = parse_page_columns(blocks, issue, pno, src, out_rows, state)
        if n:
            state["upright_pages"] = state.get("upright_pages", 0) + 1
            return n
        state["upright_fail"] = state.get("upright_fail", 0) + 1
        return 0
    blocks, rotated = rotate_blocks(blocks)
    if rotated:
        # 竖向分市价表：一数据行 × 各市 → 多行，走列解析，不进行语义主路径
        n = parse_page_columns(blocks, issue, pno, src, out_rows, state)
        if n:
            state["col_pages"] = state.get("col_pages", 0) + 1
            return n
        state["col_fail"] = state.get("col_fail", 0) + 1
    hy1 = header_bottom(blocks)
    if hy1 is not None:
        state["table_page"] = pno
        band_txt = "".join(b["text"] for b in blocks if abs(yc(b) - hy1) < 90)
        state["rotated"] = rotated
    body = [b for b in blocks if hy1 is None or yc(b) > hy1 + 2]
    clusters = cluster_rows(body)
    # 分节标题先更新（无价格+税率的短中文行）
    row_recs = []
    for c in clusters:
        rec = row_of(c)
        if rec:
            row_recs.append(rec)
        else:
            joined = "".join(b["text"].strip() for b in c)
            if SEC_RE.match(joined) and len(joined) <= 24:
                state["section"] = joined
    if hy1 is None and len(row_recs) < 5:
        return 0
    n = 0
    for seq, name, spec, unit, price, tax, tiers in row_recs:
        if not name or len(name) > 60:
            continue
        combos = split_multi_price(price, tiers)
        if combos:
            for tier, pv in combos:
                spec2 = (spec + " " + tier).strip() if tier else spec
                out_rows.append({"期号": issue, "年": issue[:4], "月": issue[5:7], "页码": pno,
                                 "序号": seq, "材料名称": name, "规格型号": spec2, "单位": unit,
                                 "城市": "全省", "价格": pv, "税率": tax,
                                 "分节": state.get("section", ""), "备注": "多档价·按档位拆分",
                                 "来源PDF": src})
                n += 1
            continue
        out_rows.append({"期号": issue, "年": issue[:4], "月": issue[5:7], "页码": pno,
                         "序号": seq, "材料名称": name, "规格型号": spec, "单位": unit,
                         "城市": "全省", "价格": price, "税率": tax,
                         "分节": state.get("section", ""), "备注": "", "来源PDF": src})
        n += 1
    return n


def parse_file(jsonl_path, issue, src_name, upright_path=""):
    per_page = load_blocks(jsonl_path)
    if upright_path and os.path.exists(upright_path):
        up = load_blocks(upright_path)
        for p, bl in up.items():
            per_page[p] = bl          # 转正后的页整页替换（同页两份不混用，避免坐标空间混淆）
    out_rows = []
    state = {"section": "", "table_page": None}
    for pno in sorted(per_page):
        parse_page(per_page[pno], issue, pno, src_name, out_rows, state)
    return out_rows, state


def mark_unit_status(rows):
    """分层入库标记：单位非空=VERIFIED（可作 level1）；单位空=UNVERIFIED（level=0，另行清单）。"""
    n = 0
    for r in rows:
        if r.get("单位"):
            r["单位状态"] = "VERIFIED"
        else:
            r["单位状态"] = "UNVERIFIED"
            n += 1
    return n


def fill_missing_units(rows):
    """缺单位补全：用**同一期内**名称+规格完全相同的行里唯一出现过的单位回填。
    只在唯一时回填（出现两种以上单位则不填，留空统计），并在备注留痕，便于回原文复核。"""
    from collections import defaultdict
    seen = defaultdict(set)
    for r in rows:
        if r["单位"]:
            seen[(r["材料名称"].strip(), r["规格型号"].strip())].add(r["单位"])
    n = 0
    for r in rows:
        if r["单位"]:
            continue
        k = (r["材料名称"].strip(), r["规格型号"].strip())
        cand = seen.get(k)
        if cand and len(cand) == 1:
            r["单位"] = next(iter(cand))
            r["备注"] = (r["备注"] + "·单位继承本期同规格").strip("·")
            n += 1
    return n


def issue_from_dirname(name):
    m = re.search(r"(\d{4})-(\d{2})-\d{2}", name)
    n = re.search(r"第(\d{1,2})期", name)
    if not m:
        return ""
    year = m.group(1)
    month = n.group(1).zfill(2) if n else m.group(2)
    return f"{year}-{month}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default="")
    ap.add_argument("--issue", default="")
    ap.add_argument("--dir", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--upright-jsonl", default="", help="转正后 OCR 的 jsonl（同页整页替换）")
    ap.add_argument("--no-inherit-units", action="store_true", help="关闭本期同规格单位继承")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    tasks = []
    if args.jsonl:
        issue = args.issue or issue_from_dirname(os.path.basename(args.jsonl))
        tasks.append((args.jsonl, issue))
    if args.dir:
        for p in sorted(glob.glob(os.path.join(args.dir, "*.ocr.jsonl"))):
            tasks.append((p, issue_from_dirname(os.path.basename(p))))
    if not tasks:
        print("[ERR] 需要 --jsonl 或 --dir")
        return 2
    total = 0
    for p, issue in tasks:
        up = args.upright_jsonl
        if not up and args.dir:
            cand = os.path.join(args.dir, "upright_%s.jsonl" % issue.replace("-", "")[:6])
            up = cand if os.path.exists(cand) else ""
        rows, state = parse_file(p, issue, os.path.basename(p).replace(".ocr.jsonl", ".pdf"), up)
        filled = fill_missing_units(rows) if not args.no_inherit_units else 0
        for r in rows:                      # 补齐可选列，避免 DictWriter 缺键
            r.setdefault("城市上级", "")
            r.setdefault("单位状态", "")
        unverified = mark_unit_status(rows)
        total += len(rows)
        miss_u = sum(1 for r in rows if not r["单位"])
        miss_s = sum(1 for r in rows if not r["规格型号"])
        unk_city = sum(1 for r in rows if r["城市"] == "分市·待核实")
        pages = len({r["页码"] for r in rows})
        print(f"[OK] {issue} rows={len(rows)} pages_with_rows={pages} 缺单位={miss_u} 缺规格={miss_s} "
              f"待核实城市={unk_city} 转正页={state.get('upright_pages', 0)}/失败{state.get('upright_fail', 0)} "
              f"单位继承={filled} UNVERIFIED={unverified}")
        if args.out:
            out = args.out
        else:
            os.makedirs(args.out_dir, exist_ok=True)
            out = os.path.join(args.out_dir, issue + ".csv")
        if os.path.exists(out):
            import shutil, time as _t
            shutil.copy2(out, out + ".bak." + _t.strftime("%Y%m%d_%H%M%S"))
        with open(out, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        print("[SAVED]", out)
        # 分层入库用：UNVERIFIED 行清单（逐行可回原文）
        unv = [r for r in rows if r.get("单位状态") == "UNVERIFIED"]
        if unv:
            up = os.path.splitext(out)[0] + ".unverified.csv"
            with open(up, "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=FIELDS)
                w.writeheader()
                w.writerows(unv)
            print("[UNVERIFIED]", len(unv), "->", up)
    print("[TOTAL]", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
