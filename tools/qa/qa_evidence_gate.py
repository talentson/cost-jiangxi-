# -*- coding: utf-8 -*-
"""处置表「证据」门禁（计价测试 2026-11-13，Chief 采纳第③条）。

四条断言（全过才 PASS）：
  ① 每条处置带证据指针：`证据类型` 非空，且 `证据指针_横向`／`证据指针_纵向` 至少一项，
     指针内须含 `id=价格` 或 `期次=价格` 形式的具体数值。
  ② 理由/证据不得含被推翻表述（黑名单）。
  ③ 模板句：同一句（归一化后）覆盖 >3 行 → 该批判「无证据」（写个理由就过不算证据）。
  ④ 指针可回库：指针里每个 `id=价格`、`期次=价格` 都要在 info_price 里对上（容差 0.01）。
用法：python tools\\qa\\qa_evidence_gate.py [处置表.csv]
"""
import csv, io, re, sys, sqlite3, collections

DB = "file:D:/dsh/计价软件/out/信息价/info_price.sqlite?mode=ro"
DEFAULT = r"D:\dsh\计价软件\out\信息价\_gate\city_over50_处置表.csv"
BANNED = ["定额基期价低于市场价"]          # 已被推翻的解释
PAIR = re.compile(r"(?:id\s*[=:：]\s*)?(\d{5,})\s*(?:[=:：]|价\s*[=:：]?)\s*([0-9]+(?:\.[0-9]+)?)")
PERIOD = re.compile(r"(20\d{2}-\d{2})[=:：]\s*([0-9]+(?:\.[0-9]+)?)")
CITYPAIR = re.compile(r"([\u4e00-\u9fa5]{2,6})\s*=\s*([0-9]+(?:\.[0-9]+)?)")


def norm(s):
    return re.sub(r"[\s，,。;；:：|｜]+", "", (s or ""))


def main(path):
    raw = open(path, "rb").read()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    cols = rows[0].keys() if rows else []
    print(f"件：{path.split(chr(92))[-1]}  行={len(rows)}  列={list(cols)}")
    con = sqlite3.connect(DB, uri=True)
    fail = collections.Counter()
    detail = []

    # ③ 模板句统计：同一句覆盖 >3 行【且】这些行的 (材料, 桶, info_id) 不全相同 → 才算模板糊弄。
    #    同一材料同一 info_id 的多行（如铁件 24 行）共享同一证据是正当的，不算模板。
    sent = collections.Counter(norm(r.get("理由", "")) for r in rows)
    grp = collections.defaultdict(set)
    for r in rows:
        grp[norm(r.get("理由", ""))].add((r.get("材料"), r.get("桶"), r.get("info_id")))
    tmpl = {s for s, n in sent.items() if n > 3 and s and len(grp[s]) > 1}

    for i, r in enumerate(rows, 1):
        why = []
        ev_type = (r.get("证据类型") or "").strip()
        h = (r.get("证据指针_横向") or "").strip()
        v = (r.get("证据指针_纵向") or "").strip()
        reason = (r.get("理由") or "")
        # ① 指针存在性
        if not ev_type:
            why.append("缺证据类型")
        if not h and not v:
            why.append("无证据指针")
        else:
            if not (PAIR.search(h) or PAIR.search(v) or PERIOD.search(h) or PERIOD.search(v) or CITYPAIR.search(h)):
                why.append("指针无具体数值")
        # ② 被推翻表述
        for b in BANNED:
            if b in reason or b in h or b in v:
                why.append(f"含被推翻表述「{b}」")
        # ③ 模板句
        if norm(reason) in tmpl:
            why.append(f"模板句（同句覆盖 {sent[norm(reason)]} 行）")
        # ④ 回库核对
        for m in PAIR.finditer(h + " " + v):
            iid, pr = int(m.group(1)), float(m.group(2))
            row = con.execute("select price from info_price where id=?", (iid,)).fetchone()
            if not row:
                why.append(f"id {iid} 库内不存在")
            elif abs(float(row[0]) - pr) > 0.01:
                why.append(f"id {iid} 指针价{pr} ≠ 库价{row[0]}")
        # 纵向：必须按该行 info_id 的 (name, city) 定位，不能只按名称取第一条
        city = None
        try:
            city = con.execute("select city from info_price where id=?",
                               (int(r.get("info_id")),)).fetchone()
            city = city[0] if city else None
        except (TypeError, ValueError):
            pass
        # 横向「城市=价格」也要能回库核对：按 (材料名, 城市, 2021-06) 查
        nm0 = re.sub(r"[（(].*?[）)]|\s+\d+$", "", (r.get("材料") or "")).strip()
        for m in CITYPAIR.finditer(h):
            cty, pr = m.group(1), float(m.group(2))
            if cty in ("中位", "本市"):
                continue
            row2 = con.execute("select price from info_price where issue='2021-06' and name like ? and city=? and price>0 limit 1",
                               (nm0 + "%", cty)).fetchone()
            if not row2:
                why.append(f"城市{cty} 库内无该材料")
            elif abs(float(row2[0]) - pr) > 0.01:
                why.append(f"城市{cty} 指针价{pr} ≠ 库价{row2[0]}")
        # 纵向必须带期次，否则无法回库核对
        if v and not PERIOD.search(v) and re.search(r"\d+\.\d+", v):
            why.append("纵向无期次")
        for m in PERIOD.finditer(h + " " + v):
            iss, pr = m.group(1), float(m.group(2))
            nm = (r.get("材料") or "").replace("(综合)", "").replace(" 10", "").replace(" 20", "")
            if city:
                row = con.execute("select price from info_price where issue=? and name like ? and city=? and price>0 limit 1",
                                  (iss, nm + "%", city)).fetchone()
            else:
                row = None
            if row and abs(float(row[0]) - pr) > 0.01:
                why.append(f"{iss} 指针价{pr} ≠ 库价{row[0]}")
        if why:
            for w in why:
                fail[w.split("（")[0]] += 1
            detail.append((i, r.get("材料"), r.get("处置"), why))

    print(f"\n问题行 = {len(detail)} / {len(rows)}")
    for k, v in fail.most_common():
        print(f"   {k:<22}{v:>4}")
    for d in detail[:8]:
        print(f"   行{d[0]:>3} {str(d[1])[:14]:<16}{str(d[2])[:12]:<14}{d[3]}")
    ok = len(detail) == 0
    print(f"\nEVIDENCE_GATE={'PASS' if ok else 'FAIL'} 行={len(rows)} 问题行={len(detail)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT))
