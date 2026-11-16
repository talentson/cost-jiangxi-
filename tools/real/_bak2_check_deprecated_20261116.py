# -*- coding: utf-8 -*-
"""作废值残留门禁：已撤回的口径数字不得再出现在任何对外件里。

为什么要单独做这个：我们反复踩「同一个数在四处、改了三处」——
表-05 的 13/74 = 17.6% 与 全省 124,785.20 已按用户拍板撤回（改为 9/74 = 12.162%、PROVINCE 0.00），
但发布包模板示例、已知限制说明、预案生成器里仍留着旧值。人记不住，机检能记住。

判据：
  1. 对外件（release/、out/交付/、根目录文档、tools/reports 模板）**零残留**；
  2. 归档与历史件（目录名含 `_pre_`、`归档`、`archive`、`待批`、`收口`）**允许保留**，但必须计入报告；
  3. 保护性引用（明确写「已撤回」「作废」「错归因」「历史」的同一行）视为合规，不判失败——
     否则连「此值已作废」的声明都会被打成残留。

用法：
    python tools\\real\\check_deprecated_values.py            # 默认词表
    python tools\\real\\check_deprecated_values.py --json out\\real\\作废值扫描.json
退出码：0 = 对外件零残留；1 = 有残留；2 = 用法/路径错误。
"""
import argparse
import json
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 作废值表：pattern → (说明, 替代值正则, 上下文正则)
# 替代值正则：同一行出现它 → 新旧并列，合规。
# 上下文正则：非 None 时，该行必须同时满足它才判命中——用于值本身合法、只在特定语境作废的 token。
#   17.6% 就是这种：它是 13/74 的派生值，只有跟 74 同现才是旧口径；
#   滨江西路本表命中率恰好也是 9/51 = 17.6%，数值巧合、与 13/74 无关，不能判残留。
# 2026-11-16 权威值变更（GUI 复核触发）：这批不是"算错"，是"修对了"，但读者看到的同样是数变了。
#   命中 9/74=12.162% → 11/74=14.86%（市本级 10 + 全省 1）
#   价差 893,181.55 → 895,312.83 ；PROVINCE 0.00 → 125,747.05
# 连锁：13/74 那档的"合规替代值"原写 9/74 / 12.16，而这两个现在也作废了，
# 所以替代值必须一并前移到 11/74 / 14.86，否则旧规则会把二级旧值当成"新旧并列"洗白。
DEPRECATED = {
    r"(?<![\d.])13\s*/\s*74(?!\d)": ("表-05 命中率旧口径（一版），已撤回 → 11/74 = 14.86%",
                       r"(11\s*/\s*74|14\.8[0-9]?)", None),
    r"17\.(?:6|56)\d*%(?!\d)": ("表-05 命中率旧值（13/74 派生），已撤回 → 14.86%",
                       r"(14\.8[0-9]?|11\s*/\s*74)", r"74"),
    r"(?<![\d.])124,?785\.20(?!\d)": ("PROVINCE_全省 旧价差（一版），已撤回 → 125,747.05",
                       r"(125,?747\.05|PROVINCE.{0,12}125)", None),
    # ── 2026-11-16 新增三项 ──────────────────────────────────────
    r"(?<![\d.])9\s*/\s*74(?!\d)": ("表-05 命中率旧口径（二版），已撤回 → 11/74 = 14.86%",
                       r"(11\s*/\s*74|14\.8[0-9]?)", None),
    r"(?<![\d.])12\.162%?(?!\d)": ("表-05 命中率旧值，已撤回 → 14.86%",
                       r"(14\.8[0-9]?|11\s*/\s*74)", None),
    r"(?<![\d.])893,?181\.55(?!\d)": ("CITY_市本级 旧价差，已撤回 → 895,312.83",
                       r"(895,?312\.83)", None),
}

# 保护性上下文：同一行出现这些词，说明是在声明作废而不是在引用旧值
GUARD_WORDS = re.compile(
    r"(已撤回|作废|错归因|旧口径|历史|曾写|原值核对|改为|撤回|撤前|待批|预案|对照|"
    r"必须为 ?\*?\*?0|不得再|不得出现|不写死|not\s+in|扫描|残留|门禁|判据|词表|会命中|漏判|误报|误伤|数值巧合)")

# 词表定义行：门禁/打包脚本用来"声明作废值"的字面量表，本身不是引用
# 判据是「赋值给一个名字里带 token/词表 的变量」，不是「一行里出现多个旧值」——
# 后者会把「影响面：13/74 = 17.6%、893,181.55、124,785.20」这种真残留洗白。
DEF_WORDS = re.compile(r"(bad_tokens|deprecated_tokens|作废值表|DEPRECATED\s*=\s*\{)")

# 归档/历史目录：允许保留
ARCHIVE_DIRS = re.compile(r"(_pre_|归档|archive|_bak|待批|收口|_gate|ui_review|qa[/\\]|__pycache__|_tmp)")

# 测试夹具：自测里必须写旧值才测得到「该红的时候红」，这不算引用。
# 但单独一档记账（不并入归档），因为"夹具里有旧值"与"文档里引用旧值"是两件事。
TEST_FIXTURE = re.compile(r"(selftest_\w+\.py$|_selftest\.py$|/test_\w+\.py$|/tests?/)")

# 扫描范围与文件类型
SCAN_ROOTS = ["release", "out\\交付", "tools\\reports", "."]
EXTS = (".md", ".py", ".json", ".csv", ".txt", ".html", ".fodt", ".bat", ".xml")
# 硬跳过（不是"归档放行"）：自测夹具根与依赖目录直接不进扫描。
# 不能用归档规则放行夹具根——那样扫夹具目录时自测自己就失效（踩过一次，7/11 假通过）。
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "_scanfixture", "_selftest_ws")
MAX_BYTES = 4 * 1024 * 1024


def _iter_files(root):
    if os.path.isfile(root):
        yield root
        return
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.lower().endswith(EXTS):
                yield os.path.join(base, f)


def scan(paths, only_external=True):
    pats = [(re.compile(p), re.compile(rx2), re.compile(ctx) if ctx else None, why)
            for p, (why, rx2, ctx) in DEPRECATED.items()]
    hits, archived = [], []
    seen = set()
    for root in paths:
        for fp in _iter_files(os.path.join(WS, root) if not os.path.isabs(root) else root):
            rp = os.path.relpath(fp, WS).replace("\\", "/")
            if fp in seen or not os.path.isfile(fp):
                continue
            # 排除本门禁自己的产物：它逐行抄了命中原文，扫进去会自引用、计数翻倍
            if os.path.basename(fp).startswith("作废值扫描"):
                continue
            seen.add(fp)
            try:
                if os.path.getsize(fp) > MAX_BYTES:
                    continue
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    lines = fh.readlines()
            except OSError:
                continue
            is_arch = bool(ARCHIVE_DIRS.search(rp))
            is_fixture = bool(TEST_FIXTURE.search(rp))
            for i, line in enumerate(lines, 1):
                for rx, rx_new, rx_ctx, why in pats:
                    if not rx.search(line):
                        continue
                    if rx_ctx is not None and not rx_ctx.search(line):
                        continue          # 值本身合法、语境不符 → 不是旧口径
                    is_compare = bool(rx_new.search(line))
                    is_def = bool(DEF_WORDS.search(line))
                    rec = {"文件": rp, "行": i, "值": rx.pattern, "说明": why,
                           "原文": line.strip()[:160],
                           "保护性引用": bool(GUARD_WORDS.search(line)) or is_compare or is_def,
                           "新旧并列": is_compare, "词表定义": is_def,
                           "测试夹具": is_fixture}
                    if is_arch or is_fixture:
                        archived.append(rec)
                    elif rec["保护性引用"]:
                        archived.append(rec)      # 声明作废也算合规
                    else:
                        hits.append(rec)
    return hits, archived


def main(argv=None):
    ap = argparse.ArgumentParser(description="作废值残留门禁")
    ap.add_argument("--json", default=None, help="把结果写到指定 JSON")
    ap.add_argument("paths", nargs="*", help="覆盖默认扫描根")
    a = ap.parse_args(argv)

    roots = a.paths or SCAN_ROOTS
    hits, archived = scan(roots)

    print("== 作废值残留门禁 ==")
    print("  词表：%s" % "；".join("%s → %s" % (p, w) for p, (w, _, _) in DEPRECATED.items()))
    print("  扫描根：%s" % ", ".join(roots))
    n_fix = sum(1 for x in archived if x.get("测试夹具"))
    print("  合规（归档/保护性引用）：%d 处，其中测试夹具 %d 处" % (len(archived), n_fix))
    print("  **对外件残留：%d 处**" % len(hits))
    for h in hits[:20]:
        print("   !! %s:%s  %s" % (h["文件"], h["行"], h["原文"]))
    if len(hits) > 20:
        print("   …… 另有 %d 处，见 --json 落盘" % (len(hits) - 20))

    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"对外件残留": hits, "合规": archived,
                       "词表": {p: w for p, (w, _, _) in DEPRECATED.items()}},
                      fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)

    print("DEPRECATED_VALUE_RESULT=%s 残留=%d" % ("FAIL" if hits else "PASS", len(hits)))
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
