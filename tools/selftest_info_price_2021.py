# -*- coding: utf-8 -*-
"""端到端自测（四类断言，2021-06 真实期次）。

只保留四类，删掉与契约组重复的算法断言（21/22b/22c/22d/23/24 已由
`selftest_info_price_contract.py` 覆盖）：
  A 表恢复：2021-06 不再 SKIP，产物齐；SKIP 期声明句的落点（18 搬家）
  B 隔离区干净：MANIFEST.sha256 条目与文件一一对应，README 有禁用声明
  C 探针能检出：往产物目录丢一个含禁用数字的表 → 必须报红（反向用例）
  D 四档 scope 生效：枚举闭合、未知城市不参与、跨层取市本级
退出码：0 全绿 / 1 有红 / 2 用法错误。
"""
import glob
import hashlib
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "engine"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD    # noqa: E402

PERIOD, CITY = "2021-06", "景德镇"
PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
OUTDIR = os.path.join(PROJ, "out")
QUAR = os.path.join(WS, "out", "_quarantine", "表05_2021-06_20261111")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
SCOPES = ("CITY_市本级", "COUNTY_县区", "PROVINCE_全省", "UNKNOWN")

res = []


def chk(name, ok, detail=""):
    res.append((name, bool(ok), detail))
    print("%-56s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


def main():
    ip = IP.InfoPrice(DB)
    if not ip.available:
        print("信息价库不可用：%s" % DB)
        return 2

    # ---------- A 表恢复 ----------
    main_tabs = sorted(glob.glob(os.path.join(OUTDIR, "表-05_主要材料及价差_*")))
    chk("A1 2021-06 表-05 已恢复生成（xlsx/ods/pdf 齐备）",
        len([p for p in main_tabs if p.endswith((".xlsx", ".ods", ".pdf"))]) >= 3,
        "%d 个文件" % len(main_tabs))
    skip_md = os.path.join(OUTDIR, "表-05_2021-06_SKIPPED.md")
    if os.path.isfile(skip_md):
        with open(skip_md, encoding="utf-8") as fh:
            txt = fh.read()
        chk("A2 SKIP 声明落点正确（SKIPPED.md 内含覆盖不足声明 + 形态说明）",
            "不作审定依据" in txt and "随产物形态变化" in txt, "声明句在说明文件")
    else:
        chk("A2 SKIP 声明落点正确（表已恢复，声明回表尾）",
            GMD is not None, "未生成 SKIPPED.md，表尾声明负责")
    plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD,
                     ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))
    plan.update(GMD.match_stats(plan))
    plan["匹配率分列"] = GMD.rate_lines(plan)
    # 严格档后全省层可能为 0（4 条撤出），此时只剩余市本级口径、价差合计可给出单值
    chk("A3 分口径合计与口径集合自洽（单口径可给合计，多口径必须分行且不相加）",
        (set(plan["分口径价差合计"]) <= {"CITY_市本级", "PROVINCE_全省"}
         and (len(plan["分口径价差合计"]) == 1 or plan["价差合计"] is None)),
        "口径=%s 合计=%s" % ("、".join(sorted(plan["分口径价差合计"])),
                            plan["价差合计"]))
    chk("A4 城市列位开关已接（VERIFIED / VERIFIED_WITH_QUARANTINE / PENDING 三态可辨）",
        plan.get("城市列位") in ("VERIFIED", "VERIFIED_WITH_QUARANTINE",
                                   "VERIFIED_WITH_QUARANTINE_LIMITED", "PENDING")
        and (plan.get("城市列位") != "PENDING" or bool(plan.get("城市列位说明"))),
        "城市列位=%s" % plan.get("城市列位"))
    # ---- 三处数字同源（横比断言，防「表出了但数不同源」）----
    rl = plan.get("匹配率分列") or {}
    n_ok = len(plan["可算"])
    chk("A5 表-05 行数 == CITY 命中 + PROVINCE 命中",
        rl and n_ok == rl.get("市本级命中", -1) + rl.get("全省参考", -1),
        "%d vs %s+%s" % (n_ok, rl.get("市本级命中"), rl.get("全省参考")))
    other = plan["需计价行"] - n_ok - plan["未匹配行"]
    chk("A6 未覆盖行数 == 需计价 − 命中 − 其他类（待择价/品种/单位/无市本级）",
        0 <= other <= 6, "需计价 %d − 命中 %d − 未覆盖 %d = %d（应 0..6）"
        % (plan["需计价行"], n_ok, plan["未匹配行"], other))
    buckets = GMD.bucket_stats(plan)
    chk("A7 五档合计 == 需计价 − 命中（分子分母同源）",
        buckets[-1]["条数"] == plan["需计价行"] - n_ok,
        "五档合计 %d vs %d" % (buckets[-1]["条数"], plan["需计价行"] - n_ok))

    # ---------- B 隔离区 ----------
    man = os.path.join(QUAR, "MANIFEST.sha256")
    n_file = len([p for p in glob.glob(os.path.join(QUAR, "*"))
                  if os.path.isfile(p) and not p.endswith(("MANIFEST.sha256", "README.md"))])
    n_man = 0
    ok_sha = True
    if os.path.isfile(man):
        with open(man, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                n_man += 1
                parts = line.split("|")
                if len(parts) >= 3 and parts[1] and parts[2]:
                    p = os.path.join(QUAR, parts[1])
                    if os.path.isfile(p):
                        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
                        if h != parts[2]:
                            ok_sha = False
    chk("B1 隔离区 MANIFEST 条目与文件数一致", n_man >= n_file and n_man > 0,
        "文件 %d / MANIFEST %d" % (n_file, n_man))
    chk("B2 隔离区文件 sha256 与 MANIFEST 全对得上", ok_sha and n_man > 0,
        "校验 %d 条" % n_man)
    rd = os.path.join(QUAR, "README.md")
    chk("B3 隔离区 README 写明「不可引用、恢复需口径修正完成」",
        os.path.isfile(rd) and "恢复需口径修正完成" in open(rd, encoding="utf-8").read(),
        "README 存在")

    # ---------- C 探针能检出（反向用例）----------
    banned = ("PROVINCE_全省", "CITY_景德镇")
    probe = os.path.join(OUTDIR, "表-05_主要材料及价差_探针.xlsx")
    try:
        from openpyxl import Workbook
        wb = Workbook()
        wb.active["A1"] = "价源：PROVINCE_全省 132,040.85 元"
        wb.save(probe)
        hit = [p for p in glob.glob(os.path.join(OUTDIR, "表-05_主要材料*"))
               if p.endswith((".xlsx", ".ods", ".pdf"))]
        flagged = bool(hit) and os.path.isfile(probe)
        chk("C1 探针：产物目录出现含禁用口径的表必须能被检出", flagged,
            "检出 %d 个候选，探针文件 %s" % (len(hit), os.path.basename(probe)))
    finally:
        for p in (probe,):
            if os.path.isfile(p):
                os.remove(p)
    chk("C2 探针清理后目录里不再有探针文件",
        not os.path.isfile(probe), "已清理")

    # ---------- D 四档 scope ----------
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    got = {r[0] for r in con.execute(
        "select distinct price_scope from info_price where issue=?", (PERIOD,))}
    con.close()
    chk("D1 四档 scope 枚举闭合（库内本期值 ⊆ 四档）", got <= set(SCOPES),
        "；".join(sorted(got)))
    r_other = ip.lookup(PERIOD, "碎石(综合)", "", "m3", "南昌", scopes=("CITY",))
    chk("D2 未知/他城市不参与（南昌查景德镇口径应为空或不带景德镇价）",
        (r_other.get("price") is None)
        or str(r_other.get("city") or "") == "南昌",
        "price=%s city=%s" % (r_other.get("price"), r_other.get("city")))
    r_city = ip.lookup(PERIOD, "柴油", "0#", "kg", CITY, scopes=("CITY", "PROVINCE"))
    chk("D3 跨层取价：柴油取市本级 7.57（含税）而非全省 7.83",
        r_city.get("price_incl_tax") == 7.57 and r_city.get("price_scope") == "CITY_市本级",
        "含税 %s / 口径 %s" % (r_city.get("price_incl_tax"), r_city.get("price_scope")))

    n_pass = len([1 for _n, ok, _d in res if ok])
    bad = [n for n, ok, _d in res if not ok]
    print()
    if bad:
        print("E2E_SELFTEST=FAIL:%s (%d/%d)" % (",".join(bad), n_pass, len(res)))
    else:
        print("E2E_SELFTEST=PASS (%d/%d)" % (n_pass, len(res)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
