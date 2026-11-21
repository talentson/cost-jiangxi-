# -*- coding: utf-8 -*-
"""全专业对账：2004 程序（.DJ 烘死费率） vs 序列级费率字典（三维）。

产物：out\\real\\2004费率对账_程序vs序列级.md / .json
用法：python tools\\real\\crosscheck_2004_fee_rates.py
退出码：0 = 无一类工程不符；1 = 有一类工程不符（真差异，须人看）
"""
import json
import os
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP  # noqa: E402

OUT = os.path.join(WS, "out", "real")


def professions_of(tax: str = "一般计税") -> list[str]:
    """从**费用文件自身**取专业名，而不是只取 PROFESSION_LIB 那 6 个。

    2026-11-18：计价测试的独立复核覆盖了整个 `定额计价工料法__费用文件__` 家族（含轨交族），
    而我原来只跑 PROFESSION_LIB 的 6 个 → 两个数不可比（同「7 处 / 50 处」那类范围问题）。
    现在两边口径一致：家族里每一个专业都跑。
    """
    prefix = "定额计价工料法__费用文件__%s__13清单04定额__" % tax
    names = {FP._clean(r["__file"]).rsplit("__", 1)[-1].rsplit(".", 1)[0]
             for r in FP._rows_2004()
             if FP._clean(r["__file"]).startswith(prefix)}
    # 「多专业汇总」是未知专业时的兜底**文件**，不是专业名；拿它当专业查必然取不到。
    names.discard("多专业汇总")
    return sorted(names)


def one(prof, tax, site, cls):
    try:
        return FP.crosscheck_2004_rates(prof, tax_method=tax, site=site,
                                        project_class=cls), None
    except Exception as e:                                  # noqa: BLE001
        return None, "%s: %s" % (type(e).__name__, e)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows, details, errs, ambig, holdrows = [], [], [], [], []
    for tax in ("一般计税", "简易计税"):
        for prof in professions_of(tax):
            for cls in ("一类工程", "二类工程"):
                res, err = one(prof, tax, "市区", cls)
                if err:
                    errs.append({"profession": prof, "tax": tax, "class": cls, "err": err})
                    continue
                rows.append({
                    "专业": prof, "计税": tax, "类别": cls,
                    "程序带费率行": res["rate_rows"], "已比": res["compared"],
                    "不符": len(res["mismatches"]), "未映射": len(res["unmapped"]),
                    "多档": len(res["ambiguous"]), "待核实": len(res["holds"]),
                })
                for m in res["mismatches"]:
                    details.append({"专业": prof, "计税": tax, "类别": cls, **m})
                for a in res["ambiguous"]:
                    ambig.append({"专业": prof, "计税": tax, "类别": cls, **a})
                for h in res["holds"]:
                    holdrows.append({"专业": prof, "计税": tax, "类别": cls, **h})

    # 汇总：同一专业/计税下，一类工程的差异才是真差异（程序烘死值应对应实际类别）
    bad = [r for r in rows if r["类别"] == "一类工程" and r["不符"]]
    md = ["# 江西2004 取费费率对账（程序 vs 序列级字典）", "",
          "程序侧：`out\\取费程序_江西2004.csv`（每个费用文件烘死的费率）。",
          "字典侧：`out\\gld_derived.sqlite.fee_rate_2004`（专业 × 工程所在地 × 工程类别），",
          "由 `tools\\engine\\load_fee_rate_2004.py` 从数据侧 `out\\fee_2004_gsp\\` 装载。", "",
          "## 逐组合", "",
          "| 专业 | 计税 | 类别 | 程序带费率行 | 已比 | 不符 | 未映射 | 多档 | 待核实 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %s | %s | %d | %d | %d | %d | %d | %d |"
                  % (r["专业"], r["计税"], r["类别"], r["程序带费率行"],
                     r["已比"], r["不符"], r["未映射"], r["多档"], r["待核实"]))
    md += ["", "> 「多档」= 字典同费率名按**政策档**（如扬尘费 计取/不计取/高值）分档，",
           "> 程序只烘死其中一档。不挑一个、也不算通过，需按实际口径选。",
           "> 「待核实」= 该档**已列明但解析不通**（费率留空、带原因与旁证）——",
           "> 与「未映射」（字典确无此名）**不是一回事**，两者不得混成一桶。", ""]
    md += ["", "## 一类工程不符明细（真差异，须人看）", ""]
    if not bad:
        md.append("无。")
    for m in details:
        if m["类别"] != "一类工程":
            continue
        md.append("- %s/%s `%s %s`：程序 %s vs 字典 %s（%s）"
                  % (m["专业"], m["计税"], m["code"], m["name"],
                     m["program_rate"], m["dict_rate"], m["reason"]))
    md += ["", "## 二类工程不符（预期：程序烘死一类，换类即不同）", "",
           "共 %d 处 —— 这条是**判据灵敏度**的证明：若一类二类都一致，说明对账没在读字典。"
           % len([d for d in details if d["类别"] == "二类工程"])]
    md += ["", "## 多档（需按实际口径选，不算通过）", ""]
    seen = set()
    for a in ambig:
        k = (a["专业"], a["计税"], a["name"], tuple(sorted(a["dict_rate"])))
        if k in seen:
            continue
        seen.add(k)
        md.append("- %s/%s `%s %s`：程序 %s ｜ 字典档 %s（%s）"
                  % (a["专业"], a["计税"], a["code"], a["name"], a["program_rate"],
                     a["dict_rate"], a["reason"]))
    if not seen:
        md.append("无。")

    md += ["", "## 待核实（已列明、不编值）", ""]
    seen_h = set()
    for h in holdrows:
        k = (h["专业"], h["计税"], h["name"])
        if k in seen_h:
            continue
        seen_h.add(k)
        md.append("- %s/%s `%s %s`：程序 %s ｜ 状态 %s ｜ 原因 %s ｜ 旁证 %s"
                  % (h["专业"], h["计税"], h["code"], h["name"], h["program_rate"],
                     h["status"], h.get("reason") or "—", h.get("evidence") or "—"))
    if not seen_h:
        md.append("无。")

    if errs:
        md += ["", "## 取不到的组合", ""]
        for e in errs:
            md.append("- %s/%s/%s：%s" % (e["profession"], e["tax"], e["class"], e["err"]))

    open(os.path.join(OUT, "2004费率对账_程序vs序列级.md"), "w",
         encoding="utf-8").write("\n".join(md) + "\n")
    json.dump({"rows": rows, "details": details, "ambiguous": ambig,
               "holds": holdrows, "errors": errs},
              open(os.path.join(OUT, "2004费率对账_程序vs序列级.json"), "w",
                   encoding="utf-8"), ensure_ascii=False, indent=1)

    print("=" * 78)
    for r in rows:
        print("  %-10s %-6s %-5s 行=%-3d 已比=%-3d 不符=%-2d 未映射=%-2d 多档=%-2d 待核实=%-2d"
              % (r["专业"], r["计税"], r["类别"], r["程序带费率行"],
                 r["已比"], r["不符"], r["未映射"], r["多档"], r["待核实"]))
    if errs:
        print("取不到的组合 %d：%s" % (len(errs), errs[0]))
    print("一类工程不符 %d 处" % len(bad))
    print("CROSSCHECK_2004=%s" % ("PASS" if not bad else "FAIL"))
    print("=" * 78)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
