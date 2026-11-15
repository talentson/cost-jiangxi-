# -*- coding: utf-8 -*-
"""换算选择器：选中定额 → 列出可用标准换算（基于 conv_norm_link_v2 直连）。

链条（2026-11-09 引擎侧独立复核通过，见 out\\换算与组价\\抽验20对_换算关联v2.md）：
  定额编号 code ──子目索引(series,book,code)──> 内部ID id
  内部ID id = conv_norm_link_v2.sub_id（= 标准换算数据.dat 的「索引ID」）
  → 该子目全部标准换算规则（基础名/说明/作用对象/系数/回原文偏移）

用法（CLI）：
  python conv_selector.py --code 9-14 --book 房屋修缮
  python conv_selector.py --stats
  python conv_selector.py --unlinked
  python conv_selector.py --code C6-2698 --json

只读：不写 gld.sqlite（数据侧独占写）。
"""
import argparse
import csv
import json
import os
import re
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GLD = os.path.join(WS, "out", "gld.sqlite")
IDX_CSV = os.path.join(WS, "out", "gld_子目索引.csv")


def _norm(s):
    return re.sub(r"\s+", "", (s or ""))


class ConvSelector(object):
    """一次性载入子目索引 + v2 关联，供引擎/界面反复查询。"""

    def __init__(self, db_path=GLD, idx_csv=IDX_CSV):
        self.db_path = db_path
        self.n_idx_rows = 0     # 子目索引 CSV 原始行数
        self.by_code = {}       # (series, book, code) -> internal id
        self.by_id = {}         # (series, book, id) -> (code, name)
        self.books = {}         # series -> set(book)
        self.rules = {}         # (series, book, sub_id) -> [rule dict]
        self.unlinked = []      # 未关联规则（人工确认候选）
        self._load_index(idx_csv)
        self._load_links(db_path)

    # ---------- 载入 ----------
    def _load_index(self, path):
        with open(path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                self.n_idx_rows += 1
                k = (row["series"], row["book"], row["code"])
                self.by_code[k] = int(row["id"])
                self.by_id[(row["series"], row["book"], int(row["id"]))] = (row["code"], row["name"])
                self.books.setdefault(row["series"], set()).add(row["book"])

    def _load_links(self, db_path):
        if not os.path.exists(db_path):
            raise SystemExit("找不到 %s（gld.sqlite 只读，需数据侧提供）" % db_path)
        con = sqlite3.connect("file:%s?mode=ro" % db_path.replace("\\", "/"), uri=True)
        cur = con.execute(
            "select series,book,sub_id,conv_off,norm_code,norm_name,conv_base,conv_desc,target,coef,"
            "conv_idx_id,linked from conv_norm_link_v2")
        for (series, book, sub_id, off, code, name, base, desc, target, coef, idx_id, linked) in cur:
            rule = {
                "rule_uid": "%s|%s|%s" % (series, book, off),   # 回原文键：series/book/byte_off
                "byte_off": off,
                "base": base,
                "desc": desc,
                "target": target,
                "coef": coef,
                "actions": parse_actions(desc, target, coef),
                "norm_code": code,
                "norm_name": name,
            }
            if linked == "Y":
                self.rules.setdefault((series, book, int(sub_id)), []).append(rule)
            else:
                self.unlinked.append(dict(rule, series=series, book=book, sub_id=int(sub_id)))
        con.close()

    # ---------- 查询 ----------
    def _pick_book(self, series, book):
        if not book:
            books = sorted(self.books.get(series, []))
            return books[0] if len(books) == 1 else None
        hit = [b for b in self.books.get(series, []) if _norm(book) in _norm(b)]
        return hit[0] if hit else None

    def resolve(self, series, book, code):
        """定额编号 → 子目内部ID（三件套：序列+册+编号唯一）。"""
        b = self._pick_book(series, book)
        if b is None:
            return None, None, "册名无法唯一确定：%s / %s（候选：%s）" % (
                series, book, "、".join(sorted(self.books.get(series, []))))
        sid = self.by_code.get((series, b, code))
        if sid is None:
            return b, None, "该册子目索引中无此定额编号：%s" % code
        return b, sid, None

    def list_available(self, series, book, code):
        """返回 {found, series, book, code, name, sub_id, count, rules, note}。"""
        b, sid, err = self.resolve(series, book, code)
        out = {"series": series, "book": b or book, "code": code, "sub_id": sid,
               "rules": [], "count": 0, "found": False}
        if err:
            out["note"] = err
            return out
        code2, name = self.by_id[(series, b, sid)]
        out["name"] = name
        rs = self.rules.get((series, b, sid), [])
        out["rules"] = rs
        out["count"] = len(rs)
        out["found"] = bool(rs)
        if not rs:
            out["note"] = "NO_STD_CONV：该子目无直连标准换算（可用手工换算）"
        return out

    def stats(self):
        n_linked = sum(len(v) for v in self.rules.values())
        n_sub = len(self.rules)
        books_all = sum(1 for s in self.books.values() for _ in s)
        return {"rules_linked": n_linked, "rules_unlinked": len(self.unlinked),
                "rules_total": n_linked + len(self.unlinked),
                "subitems_with_conv": n_sub, "index_rows": self.n_idx_rows,
                "index_unique_keys": len(self.by_code),
                "books": books_all,
                "rate_pct": round(100.0 * n_linked / max(1, n_linked + len(self.unlinked)), 2)}


def parse_actions(desc, target, coef):
    """把换算说明拆成动作列表：[{object, op, value, target_code}]，解析不了标 need_manual。"""
    acts = []
    text = desc or ""
    # 形如：人工*1.2 / 材料[C00241] 含量*0.93 / 机械[J00112]换为[J00053] 含量*1.02 / 含量为0
    for m in re.finditer(r"(人工|材料(?:\s*\[[^\]]+\])?|机械(?:\s*\[[^\]]+\])?|含量|除[^，,]*?外的?材料)\s*"
                         r"(\*|×|换为|含量为0|为0)\s*([0-9.]+|\[[^\]]+\])?", text):
        obj, op, val = m.group(1), m.group(2), m.group(3)
        if op in ("*", "×"):
            acts.append({"object": obj.strip(), "op": "COEF", "value": val})
        elif op == "换为":
            acts.append({"object": obj.strip(), "op": "REPLACE", "value": val})
        elif op in ("含量为0", "为0"):
            acts.append({"object": obj.strip(), "op": "ZERO", "value": "0"})
    if not acts:
        # 纯系数规则（target 已给出作用对象）
        try:
            acts.append({"object": target or "人工", "op": "COEF", "value": str(coef)})
        except Exception:
            return [{"object": target or "?", "op": "NEED_MANUAL", "value": desc}]
    return acts


# ---------------- CLI ----------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="选中定额 → 列出可用标准换算（conv_norm_link_v2 直连）")
    ap.add_argument("--code", help="定额编号，如 9-14 / C6-2698 / 1-21")
    ap.add_argument("--series", default="江西2017序列定额", help="序列（默认 2017）")
    ap.add_argument("--book", default="", help="册名关键字，如 房屋修缮 / 安装 / 市政")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--stats", action="store_true", help="关联统计")
    ap.add_argument("--unlinked", action="store_true", help="列出未关联的 17 条规则")
    a = ap.parse_args(argv)

    sel = ConvSelector()
    if a.stats:
        s = sel.stats()
        if a.json:
            print(json.dumps(s, ensure_ascii=False, indent=1))
        else:
            print("规则：已关联 %d / 未关联 %d / 合计 %d（%.2f%%）" % (
                s["rules_linked"], s["rules_unlinked"], s["rules_total"], s["rate_pct"]))
            print("有直连换算的子目 %d 个（按 序列+册+索引ID 计）；子目索引 %d 行（唯一键 %d）；%d 册" % (
                s["subitems_with_conv"], s["index_rows"], s["index_unique_keys"], s["books"]))
            print("注：报比例须同句注明「语义抽验 20 对通过、17 条未关联」")
        return 0

    if a.unlinked:
        if a.json:
            print(json.dumps(sel.unlinked, ensure_ascii=False, indent=1))
        else:
            print("未关联规则 %d 条（章节说明级，走人工确认候选）：" % len(sel.unlinked))
            for r in sel.unlinked:
                print("  %-14s %-40s 索引ID=%-6d %s" % (
                    r["series"][:14], r["book"][:40], r["sub_id"], r["desc"]))
        return 0

    if not a.code:
        ap.error("需要 --code 或 --stats / --unlinked")
    res = sel.list_available(a.series, a.book, a.code)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print("定额 %s %s（子目内部ID=%s）" % (res["code"], res.get("name", ""), res["sub_id"]))
        if not res["count"]:
            print("  %s" % res.get("note", "NO_STD_CONV"))
        for i, r in enumerate(res["rules"], 1):
            print("  %d) %s" % (i, r["desc"]))
            print("     作用对象=%s  系数=%s  回原文=%s" % (r["target"], r["coef"], r["rule_uid"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
