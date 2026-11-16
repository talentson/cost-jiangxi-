# -*- coding: utf-8 -*-
"""作废值残留门禁：已撤回的口径数字不得再出现在任何对外件里。

为什么要单独做这个：我们反复踩「同一个数在四处、改了三处」——
表-05 的 13/74 = 17.6% 与 全省 124,785.20 已按用户拍板撤回，
但发布包模板示例、已知限制说明、预案生成器里仍留着旧值。人记不住，机检能记住。

判据：
  1. 对外件（release/、out/交付/、根目录文档、tools/reports 模板）**零残留**；
  2. 归档与历史件（目录名含 `_pre_`、`归档`、`archive`、`_变体`、`待批`、`收口`）**允许保留**，但必须计入报告；
  3. 保护性引用（明确写「已撤回」「作废」「过期」「历史」的同一行）视为合规，不判失败——
     否则连「此值已作废」的声明都会被打成残留。

2026-11-16 两条硬规矩落到本文件里：

  ① **替代值不抄写，要引用。** 上一版的「合规替代值」写字面量 `9/74 | 12.16`，
     而这两个值后来也作废了 —— 一条 `13/74 = 9/74 = 12.162%` 会被判成「新旧并列·合规」而洗白。
     现在替代值一律从权威源 `00-协作协议与口径事实表.md` §2.4 解析（CURRENT_ANCHORS），
     文件里不再存第二份副本。**解析不到 = INCOMPLETE，不判 PASS**（缺文件/缺键时默认通过是假绿）。
  ② **带 skip 的检查终态不许是 PASS。** 权威值解析失败时输出 `DEPRECATED_VALUE_RESULT=INCOMPLETE`、
     退出码 3；只有「零残留 且 权威值解析成功」才是 PASS。

扫描器自身两处缺陷（2026-11-16 修）：
  - `_变体/` 曾不在 ARCHIVE_DIRS 里，历史变体件被当作对外件残留；
  - 扫描根 `release, out\交付, tools\reports, .` 互相嵌套，同一行被数两遍（114 vs 91，虚高约 25%）——
    改为「子根被父根覆盖则丢弃」，并按 normcase 去重文件。

用法：
    python tools\\real\\check_deprecated_values.py                     # 全库
    python tools\\real\\check_deprecated_values.py --json out\\qa\\作废值扫描.json
    python tools\\real\\check_deprecated_values.py --selftest          # 正反例自测
退出码：0 = 对外件零残留；1 = 有残留；2 = 用法/路径错误；3 = 权威值解析失败（INCOMPLETE）。
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 权威源：现行值只在这里存一份，本文件解析它，不抄字面量。
CURRENT_DOC = "00-协作协议与口径事实表.md"

# 锚点：(正则, 取值函数或 None 表示取 group(1))
CURRENT_ANCHORS = {
    "hit":       (r"匹配率：[^\n]*?合计\s*(\d+)\s*/\s*(\d+)",
                  lambda m: "%s/%s" % (m.group(1), m.group(2))),
    "pct":       (r"匹配率：[^\n]*?合计\s*\d+\s*/\s*\d+\s*=\s*([\d.]+)\s*%", None),
    "city":      (r"分口径价差：市本级\s*([\d,]+\.\d+)", None),
    "prov":      (r"分口径价差：市本级\s*[\d,]+\.\d+\s*｜\s*全省\s*([\d,]+\.\d+)", None),
    "pool":      (r"池级：[^\n]*?(\d+)\s*行\s*/\s*可用\s*(\d+)\s*/\s*不可用\s*(\d+)",
                  lambda m: "%s/%s/%s" % (m.group(1), m.group(2), m.group(3))),
    "five":      (r"需计价\s*\d+\s*=\s*可算\s*\d+\s*\+\s*五档\s*(\d+)", None),
    "unmatched": (r"未匹配\s*(\d+)\s*=", None),
}

# 作废值表：pattern → (说明, 替代值所用现行值键, 上下文正则)
#   替代值键指向 CURRENT_ANCHORS 解析结果，运行时生成「新旧并列」正则。
#   上下文正则：非 None 时该行必须同时满足它才判命中——用于值本身合法、只在特定语境作废的 token。
#     17.6% 是 13/74 的派生值，只有跟 74 同现才是旧口径；滨江西路本表命中率恰好也是 9/51 = 17.6%，
#     数值巧合、与 13/74 无关，不能判残留。
#     61 与 176/166/10 同理：单个数字满世界都是，必须带口径上下文才判。
DEPRECATED = [
    # 命中率（一版 13/74 → 二版 9/74 → 现行 11/74）
    (r"(?<![\d.])13\s*/\s*74(?!\d)", "表-05 命中率旧口径（一版，13/74）", ("hit", "pct"), None),
    (r"(?<![\d.])9\s*/\s*74(?!\d)", "表-05 命中率旧口径（二版，9/74）", ("hit", "pct"), None),
    (r"17\.(?:6|56)\d*%(?!\d)", "表-05 命中率旧值（13/74 派生）", ("pct",), r"74"),
    (r"(?<![\d.])12\.162%?(?!\d)", "表-05 命中率旧值（9/74 派生）", ("pct",), None),
    # 价差（一版 → 现行）
    (r"(?<![\d.])124,?785\.20(?!\d)", "PROVINCE_全省 旧价差（一版）", ("prov",), None),
    (r"(?<![\d.])893,?181\.55(?!\d)", "CITY_市本级 旧价差", ("city",), None),
    # 池级三元组（归属落地前 11-12 时点）
    (r"(?<![\d.])(?:176\s*/\s*166\s*/\s*10|176\s*行\s*/\s*可用\s*166)(?!\d)",
     "池级旧三元组 176/166/10（归属落地前）", ("pool",), None),
    # 未覆盖旧值 61（本轮五档 63 之前的一版）
    (r"(?:未覆盖|未匹配|五档)[^\n]{0,10}?(?<![\d.])61(?!\d)",
     "表-05 未覆盖旧值 61", ("five", "unmatched"), None),
    (r"(?<![\d.])61(?!\d)\s*行[^\n]{0,8}(?:未覆盖|未匹配|五档)",
     "表-05 未覆盖旧值 61（后置写法）", ("five", "unmatched"), None),
    # ── 2026-11-16 编造值（PoC 常量派生的 total，无替代值：任何出现即污染）──────
    # demo/送审 140,092.10 与 2024 招标控制价 140,054.42 由 OTHER_ITEMS 40,000 +
    # MEASURE_2013 2,000 及其派生取费构成；工程无 project_summary 支撑。
    # 没有「替代值」——正确做法是重算后由 rows 复算，而不是换成另一个字面量。
    (r"(?<![\d.])140,?092\.1(?:0)?(?!\d)", "编造 total（demo/送审），无源，已作废", (), None),
    (r"(?<![\d.])140,?054\.4(?:2)?(?!\d)", "编造 total（2024 招标控制价），无源，已作废", (), None),
]

# 保护性上下文：同一行出现这些词，说明是在声明作废而不是在引用旧值
GUARD_WORDS = re.compile(
    r"(已撤回|作废|错归因|旧口径|历史|曾写|原值核对|改为|撤回|撤前|待批|预案|对照|过期|落地前|（旧）|\(旧\)|旧值|"
    r"不退回|不展示|不采用|不得采用|不再|旧写法|旧断言|勿混算|两版分解|"
    r"必须为 ?\*?\*?0|不得再|不得出现|不得引用|不写死|not\s+in|扫描|残留|门禁|判据|词表|会命中|漏判|误报|误伤|数值巧合)")

# 词表定义行：门禁/打包脚本用来"声明作废值"的字面量表，本身不是引用
# 判据是「赋值给一个名字里带 token/词表 的变量」，不是「一行里出现多个旧值」——
# 后者会把「影响面：13/74 = 17.6%、893,181.55、124,785.20」这种真残留洗白。
DEF_WORDS = re.compile(r"(bad_tokens|deprecated_tokens|作废值表|DEPRECATED\s*=\s*\[|DEPRECATED\s*=\s*\{)")

# 归档/历史目录：允许保留（_变体 是历史变体件，2026-11-16 补入，之前漏了）
# 被 _archive_guard 拦住、或带 ARCHIVED 声明的脚本：正文里的旧值本身就是"决策前对照"这份证据，
# 改数值等于毁证据。判据用文件头 800 字符，机器可检，不靠人工记清单。
GUARDED_SCRIPT = re.compile(r"(_archive_guard|ARCHIVED：|ARCHIVED:)")
# 历史快照件（产物自报值的时点记录）：文件头 800 字符里有 "快照时间" 字段即认定。
# 这类文件的数不是论断而是记录，改数等于毁证据；它自己写明「引用须带 sha256_8 + mtime」。
SNAPSHOT_FILE = re.compile(r'"(快照时间|snapshot_at)"\s*:')

ARCHIVE_DIRS = re.compile(r"(_pre_|归档|archive|_bak|待批|收口|_gate|ui_review|qa[/\\]|_变体|__pycache__|_tmp)")

# 测试夹具：自测里必须写旧值才测得到「该红的时候红」，这不算引用。
# 但单独一档记账（不并入归档），因为"夹具里有旧值"与"文档里引用旧值"是两件事。
TEST_FIXTURE = re.compile(r"(selftest_\w+\.py$|_selftest\.py$|/test_\w+\.py$|/tests?/)")

# 带日期历史件：文件名带 _YYYYMMDD 的是一次性报告/快照，写的是当时的口径。
# 这类**不算对外件残留，也不算合规**，单列一档——因为它们仍在对外可读路径上，
# 处置动作是「移入 _变体 或文首标已废」，不是删旧值（那会销毁证据）。
DATED_FILE = re.compile(r"_20\d{6}")

# 一次性修复脚本：**结构性白名单**，与「保护性表述」分开。
# 差别在于放行理由：靠 `ARCHIVED：` 文件头放行是"谁写了说明谁就过"（表述层）；
# 而 `fix_*.py` / `_fix_*.py` 是**文件的固有性质**——它正文里的旧值就是"当时替换掉了什么"的证据，
# 删掉说明也不该让它变红，反之删掉正文就等于销毁证据。
FIX_SCRIPT = re.compile(r"(^|/)(fix_|_fix_)[\w\-]*\.py$")

# 一次性运行目录：`out\demo_run_*\` 这类每次跑新建、内容属当时口径的历史样板。
# 处置 = 归档/标已废，**不重写**（重写等于用今天的口径篡改历史快照）。
HISTORIC_DIR = re.compile(r"(^|/)(demo_run_[\d_]+|_taxgate_test)(/|$)")

# 扫描范围与文件类型
SCAN_ROOTS = ["release", "out\\交付", "tools\\reports", "."]
EXTS = (".md", ".py", ".json", ".csv", ".txt", ".html", ".fodt", ".bat", ".xml")
# 硬跳过（不是"归档放行"）：自测夹具根与依赖目录直接不进扫描。
# 不能用归档规则放行夹具根——那样扫夹具目录时自测自己就失效（踩过一次，7/11 假通过）。
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "_scanfixture", "_selftest_ws")
MAX_BYTES = 4 * 1024 * 1024


# ── 现行值：解析权威源，不抄字面量 ──────────────────────────────
def load_current(doc=None):
    """从权威源解析现行值。返回 (values, missing_keys, source_path)。"""
    path = doc or os.path.join(WS, CURRENT_DOC)
    if not os.path.isfile(path):
        return {}, list(CURRENT_ANCHORS), path
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    vals, missing = {}, []
    for key, (rx, conv) in CURRENT_ANCHORS.items():
        m = re.search(rx, text)
        if not m:
            missing.append(key)
            continue
        vals[key] = conv(m) if conv else m.group(1)
    return vals, missing, path


def _loose(v):
    """把一个现行值写成「宽形态」正则：11/74 → 11\\s*/\\s*74；14.865 → 14\\.86\\d?|14\\.9。"""
    v = str(v).strip()
    if "/" in v:
        return r"\s*/\s*".join(re.escape(p.strip()) for p in v.split("/"))
    m = re.fullmatch(r"([\d,]+)\.(\d+)", v)
    if m:
        ip, fp = m.group(1), m.group(2)
        branches = [re.escape(ip) + r"\." + re.escape(fp[:2]) + r"\d?"]
        if len(fp) >= 2:                       # 允许少一位小数（14.865 → 14.9）
            branches.append(re.escape(ip) + r"\." + re.escape(fp[0]))
        return "(?:" + "|".join(branches) + ")"
    return re.escape(v)


def build_table(cur):
    """按解析出的现行值生成「新旧并列」判据。缺键或无替代值的条目 alt=None。

    ⚠ 无替代值（refs 为空）必须给 None，不能 `re.compile("")` —— 空正则匹配任何字符串，
    会把每一行都判成「新旧并列」从而放行所有残留（编造值那两条就是无替代值的）。
    """
    table = []
    for rx, why, refs, ctx in DEPRECATED:
        if refs and all(k in cur for k in refs):
            alt = re.compile("|".join(_loose(cur[k]) for k in refs))
        else:
            alt = None
        table.append((re.compile(rx), alt, re.compile(ctx) if ctx else None, why,
                      tuple(refs), rx))
    return table


def _iter_files(root):
    if os.path.isfile(root):
        yield root
        return
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.lower().endswith(EXTS):
                yield os.path.join(base, f)


def _dedup_roots(roots):
    """子根被父根覆盖则丢弃——否则同一行被数两遍（114 vs 91 那次）。"""
    items = []
    for r in roots:
        ap = os.path.abspath(r if os.path.isabs(r) else os.path.join(WS, r))
        items.append((os.path.normcase(ap), ap, r))
    items.sort(key=lambda t: len(t[0]))
    kept, dropped = [], []
    for nc, ap, orig in items:
        if any(nc == k[0] or nc.startswith(k[0] + os.sep) for k in kept):
            dropped.append(orig)
            continue
        kept.append((nc, ap, orig))
    return [ap for _, ap, _ in kept], dropped


# 判据载体：这些脚本必须把旧值/编造值写成字面量才判得出来，属「词表定义」而非引用。
# 排除自身（check_deprecated_values.py）之外，同门禁性质的扫描器一并排除，
# 否则门禁一建好就把自己判红，永远红不了别人。
EXEMPT_FILES = ("check_deprecated_values.py", "scan_fab_totals.py")


def scan(paths, cur, ws=None):
    ws = ws or WS
    self_names = {n.lower() for n in EXEMPT_FILES}
    table = build_table(cur)
    roots, dropped = _dedup_roots([p if os.path.isabs(p) else os.path.join(ws, p) for p in paths])
    hits, archived, dated = [], [], []
    seen = set()
    for root in roots:
        for fp in _iter_files(root):
            key = os.path.normcase(os.path.abspath(fp))
            if key in seen or not os.path.isfile(fp):
                continue
            # 排除本门禁自己的产物与自身脚本：前者逐行抄了命中原文（自引用、计数翻倍），
            # 后者必须写着旧值才判得了旧值（规则串、注释、自测用例共 14 处，靠 GUARD 词放行太脆）。
            if (os.path.basename(fp).startswith("作废值扫描")
                    or os.path.basename(fp).lower() in self_names):
                continue
            seen.add(key)
            try:
                if os.path.getsize(fp) > MAX_BYTES:
                    continue
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    lines = fh.readlines()
            except OSError:
                continue
            rp = os.path.relpath(fp, ws).replace("\\", "/")
            is_fix = bool(FIX_SCRIPT.search(rp))
            is_arch = bool(ARCHIVE_DIRS.search(rp))
            if not is_arch:
                try:
                    head800 = open(fp, encoding="utf-8", errors="replace").read(800)
                except OSError:
                    head800 = ""
                is_arch = bool(GUARDED_SCRIPT.search(head800))
                if not is_arch:
                    # 历史快照件：正文是「某时点产物自报值」，且自己写明引用须带 sha+mtime。
                    # 判据是文件里存在 快照时间 字段——删掉这个字段，豁免自动失效，
                    # 所以不靠人工记名单。合盛路 11-13 的 893181.55 属数值巧合
                    # （它是该本自报价差，不是当时 CITY 口径合计）。
                    is_arch = bool(SNAPSHOT_FILE.search(head800))
            is_fixture = bool(TEST_FIXTURE.search(rp))
            is_dated = bool(DATED_FILE.search(os.path.basename(rp)))
            is_hist = bool(HISTORIC_DIR.search(rp))
            for i, line in enumerate(lines, 1):
                for rx, alt, rx_ctx, why, refs, pat in table:
                    if not rx.search(line):
                        continue
                    if rx_ctx is not None and not rx_ctx.search(line):
                        continue          # 值本身合法、语境不符 → 不是旧口径
                    is_compare = bool(alt.search(line)) if alt is not None else False
                    is_def = bool(DEF_WORDS.search(line))
                    rec = {"文件": rp, "行": i, "值": pat, "说明": why, "替代值键": list(refs),
                           "原文": line.strip()[:160],
                           "保护性引用": bool(GUARD_WORDS.search(line)) or is_compare or is_def,
                           "新旧并列": is_compare, "词表定义": is_def,
                           "测试夹具": is_fixture, "修复脚本": is_fix,
                           "带日期历史件": is_dated,
                           "历史运行目录": is_hist}
                    if is_fix:
                        # 结构性白名单：文件本身是一次性修复脚本，正文含旧值是「替换掉了什么」的证据。
                        # 与 GUARD_WORDS 那种「表述层放行」分开记，免得删掉 ARCHIVED 头就判红/改掉正文就销毁证据。
                        archived.append(dict(rec, 修复脚本=True))
                    elif is_arch or is_fixture or rec["保护性引用"]:
                        archived.append(rec)
                    elif is_dated or is_hist:
                        dated.append(rec)          # 历史留痕：不算残留，但仍在对外路径上，须移入归档或标已废
                    else:
                        hits.append(rec)
    return hits, archived, dated, dropped


# ── 自测：正反例矩阵（合成夹具，不碰真库）────────────────────────
SELFTEST_CASES = [
    # (文件名, 内容行, 期望分类, 说明)
    ("doc_old.md", "命中 9/74 = 12.162%，未匹配 65", "hit", "二级旧值，无并列"),
    ("doc_combo.md", "命中 11/74 = 14.865%", "clean", "现行值，不该命中"),
    ("doc_any.md", "另说 13/74 与 11/74 并列", "arch", "新旧并列放行"),
    ("doc_gone.md", "本值已作废：13/74", "arch", "保护性引用放行"),
    ("doc_pool.md", "池级 176 行 / 可用 166 / 不可用 10", "hit", "池级旧三元组"),
    ("doc_pool2.md", "池级 176/166/10（归属落地前）", "arch", "带过期说明放行"),
    ("doc_61.md", "未覆盖 61 行", "hit", "未覆盖旧值 61"),
    ("doc_61b.md", "61 行未覆盖（旧）", "arch", "带旧字放行"),
    ("doc_61c.md", "共 61 项清单编码", "clean", "无口径上下文，不该命中"),
    ("doc_pct.md", "命中率 17.6%（口径 74 行）", "hit", "13/74 派生值"),
    ("doc_coincide.md", "滨江西路 9/51 = 17.6%", "clean", "数值巧合，未与 74 同现"),
    ("doc_prov.md", "全省价差 124,785.20", "hit", "PROVINCE 一版旧值"),
    ("doc_city.md", "市本级价差 893,181.55", "hit", "CITY 旧值"),
]


def selftest():
    tmp = tempfile.mkdtemp(prefix="qa_depscan_probe_")
    try:
        for name, line, _exp, _why in SELFTEST_CASES:
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(line + "\n")
        cur, missing, _ = load_current()
        if missing:
            print("SELFTEST=FAIL 权威源缺键：%s" % ",".join(missing))
            return 1
        hits, arch, _dated, _ = scan([tmp], cur, ws=tmp)
        got = {}
        for r in hits:
            got.setdefault(os.path.basename(r["文件"]), "hit")
        for r in arch:
            got.setdefault(os.path.basename(r["文件"]), "arch")
        bad = []
        for name, _line, exp, why in SELFTEST_CASES:
            actual = got.get(name, "clean")
            if actual != exp:
                bad.append("%s 期望 %s 实得 %s（%s）" % (name, exp, actual, why))
        print("SELFTEST=%s 项=%d 失败=%d" % ("PASS" if not bad else "FAIL",
                                           len(SELFTEST_CASES), len(bad)))
        for b in bad:
            print("  !! %s" % b)
        return 0 if not bad else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="作废值残留门禁")
    ap.add_argument("--json", default=None, help="把结果写到指定 JSON")
    ap.add_argument("--selftest", action="store_true", help="跑正反例自测")
    ap.add_argument("--current", default=None, help="指定权威源文件（默认 00-协作协议与口径事实表.md）")
    ap.add_argument("paths", nargs="*", help="覆盖默认扫描根")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    cur, missing, doc = load_current(a.current)
    print("== 作废值残留门禁 ==")
    print("  权威源：%s" % os.path.relpath(doc, WS))
    if missing:
        print("  现行值缺键：%s" % ", ".join(missing))
        print("  → 替代值判不了「新旧并列」，本次不判 PASS")
        print("DEPRECATED_VALUE_RESULT=INCOMPLETE 缺键=%d" % len(missing))
        return 3
    print("  现行值：" + "｜".join("%s=%s" % (k, cur[k]) for k in CURRENT_ANCHORS))

    roots = a.paths or SCAN_ROOTS
    hits, archived, dated, dropped = scan(roots, cur)
    n_fix = sum(1 for x in archived if x.get("测试夹具"))
    n_hit_lines = len({(h["文件"], h["行"]) for h in hits})
    n_arch_lines = len({(h["文件"], h["行"]) for h in archived})
    n_dated_lines = len({(h["文件"], h["行"]) for h in dated})
    print("  扫描根：%s%s" % (", ".join(os.path.relpath(r, WS) if os.path.isabs(r) else r for r in roots),
                          ("（子根被覆盖已丢弃：%s）" % ", ".join(dropped)) if dropped else ""))
    print("  合规（归档/保护性引用）：%d 行 / %d 处，其中测试夹具 %d 处"
          % (n_arch_lines, len(archived), n_fix))
    print("  带日期历史件（不算残留，但须移入归档或标已废）：%d 行" % n_dated_lines)
    # 「处」按 (文件,行) 数：一行同时写 9/74 与 12.162% 是同一处要改的地方，
    # 按规则命中数报会虚高（138 vs 100 那次），读者会以为要改 138 个地方。
    print("  **对外件残留：%d 行 / %d 处（一行可命中多条规则）**" % (n_hit_lines, len(hits)))
    for h in hits[:20]:
        print("   !! %s:%s  %s" % (h["文件"], h["行"], h["原文"][:110]))
    if len(hits) > 20:
        print("   …… 另有 %d 处，见 --json 落盘" % (len(hits) - 20))

    by_file = {}
    for h in hits:
        by_file.setdefault(h["文件"], set()).add(h["行"])
    if by_file:
        print("  按文件（行数）：")
        for f, ln in sorted(by_file.items(), key=lambda kv: -len(kv[1])):
            print("    %3d  %s" % (len(ln), f))

    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"对外件残留": hits, "残留行数": n_hit_lines, "合规": archived,
                       "合规行数": n_arch_lines,
                       "带日期历史件": dated, "带日期历史件行数": n_dated_lines,
                       "现行值": cur, "权威源": os.path.relpath(doc, WS),
                       "丢弃的子扫描根": dropped,
                       "词表": [{"pattern": p, "说明": w, "替代值键": list(r)} for p, w, r, _ in DEPRECATED]},
                      fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)

    print("DEPRECATED_VALUE_RESULT=%s 残留=%d 行 / %d 处"
          % ("FAIL" if hits else "PASS", n_hit_lines, len(hits)))
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
