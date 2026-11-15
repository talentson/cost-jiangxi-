# -*- coding: utf-8 -*-
"""计算引擎 PoC：江西2017 取费程序可复算实现 + 三个对账样例。

设计
  * 取费程序**不写死**：从 out\\取费程序_江西2017.csv 读入（该 CSV 由
    tools\\engine\\extract_fee_program.py 从广联达「数据库30.0\\江西\\定额库\\
    江西2017序列定额」下的明文费用文件抽取，原件只读）。
  * 求值规则：行有费率 → 金额 = 基数 × 费率/100；无费率 → 金额 = 基数（多为上层合计）。
    基数表达式里出现的变量名，须是已在 env 中的费用代号或外部输入。
    行按「依赖可满足即求值」多轮推进（程序文件里父行常排在子行之前）。
  * 金额一律 Decimal，每行 quantize(0.01, ROUND_HALF_UP) 后再进下一行；
    每行打印「序号/费用代号/名称/基数式/基数金额/费率/金额」，即留痕。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\engine\\calc_poc.py
"""

import csv
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(WS, "out")
FEE_CSV = os.path.join(OUT_DIR, "取费程序_江西2017.csv")
RESULT_JSON = os.path.join(OUT_DIR, "对账样例_计算结果.json")

Q = Decimal("0.01")
QUOTA_FILE = "定额计价工料法__费用文件__一般计税__建筑__建筑工程.ZYFY"
LIST_FILE = "清单计价__费用文件__一般计税__多专业汇总.FY"
GF_FILE = "清单计价__费用文件__一般计税__建筑__建筑工程.ZYFY"


def D(x):
    return Decimal(str(x))


def money(x):
    return D(x).quantize(Q, rounding=ROUND_HALF_UP)


def load_program(path, fname):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["__file"] != fname:
                continue
            for k in ("SequenceNo", "Description", "BaseAmount",
                      "BaseAmountRemark", "CostRatio", "CostCode", "Remark"):
                v = (r.get(k) or "").strip()
                if len(v) >= 2 and v.startswith("'") and v.endswith("'"):
                    v = v[1:-1]
                r[k] = v.strip()
            rows.append(r)
    return rows


VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def resolver(env, expr):
    """把基数表达式解析成 Decimal；变量缺失时抛 KeyError。"""
    expr = expr.replace(" ", "")
    if expr == "":
        return D(0)
    names = set(VAR.findall(expr))
    scope = {}
    for n in names:
        if n in env:
            scope[n] = env[n]
        elif n == "FBF_ZJF":       # 分包费，样例为 0
            scope[n] = D(0)
        else:
            raise KeyError(n)
    return D(eval(expr, {"__builtins__": {}}, scope))


def run_program(rows, inputs, label, show=True):
    env = {k: money(v) for k, v in inputs.items()}
    pending = list(rows)
    trace = []
    guard = 0
    while pending:
        guard += 1
        if guard > 50:
            raise RuntimeError("%s 未收敛：%s" % (label, [p["CostCode"] for p in pending]))
        nxt = []
        for r in pending:
            code = r["CostCode"] or ("__row%s" % r["SummaryID"])
            expr, rate = r["BaseAmount"], r["CostRatio"]
            if expr == "":
                # 空基数 = 数据输入项（如暂列金额/措施清单金额），保留外部输入值
                amt = money(env.get(code, D(0)))
                trace.append({"序号": r["SequenceNo"], "费用代号": code,
                              "费用名称": r["Description"], "基数式": "(输入项)",
                              "基数金额": str(amt), "费率%": rate,
                              "金额": str(amt), "计算式": r["Remark"],
                              "输出": r.get("Output", "")})
                continue
            try:
                base = resolver(env, expr)
            except KeyError:
                nxt.append(r)
                continue
            amt = money(base * D(rate) / D(100)) if rate not in ("", None) else money(base)
            env[code] = amt
            trace.append({"序号": r["SequenceNo"], "费用代号": code,
                          "费用名称": r["Description"], "基数式": expr,
                          "基数金额": str(base), "费率%": rate,
                          "金额": str(amt), "计算式": r["Remark"],
                          "输出": r.get("Output", "")})
        pending = nxt
    trace.sort(key=lambda t: _sort_key(t["序号"]))
    if show:
        print("\n[%s] 取费程序逐行留痕（%d 行）" % (label, len(trace)))
        print("  %-8s %-5s %-22s %-44s %8s %14s"
              % ("序号", "代号", "费用名称", "基数式", "费率%", "金额"))
        for t in trace:
            print("  %-8s %-5s %-22s %-44s %8s %14s"
                  % (t["序号"], t["费用代号"], t["费用名称"], t["基数式"],
                     t["费率%"], t["金额"]))
    return trace, env


def _sort_key(seq):
    """'5.1.1' → (5,1,1)；'一'/空 → 大数排后。"""
    s = (seq or "").strip()
    if s == "":
        return (999,)
    parts = s.split(".")
    keys = []
    for p in parts:
        keys.append(int(p) if p.isdigit() else 998)
    return tuple(keys)


# ------------------------------------------------------------------ 样例 A
def sample_a(quota_rows):
    """定额计价（建筑，2017 定额，一般计税，工料法）。"""
    inputs = {
        "ZJF": 280000, "JSCSZJF": 14000, "GJXM_ZJF": 0,
        "RGF": 84000, "JSCSRGF": 4200, "GJXM_RGF": 0,
        "JXF": 33600, "JSCSJXF": 1680, "GJXM_JXF": 0,
        "SBF": 0, "ZCF": 0, "GJXM_SBF": 0, "GJXM_ZCF": 0,
        "RCJJC": 0,
        "D1": 20000, "D2": 0, "D3": 0, "D4": 0, "D5": 0,
    }
    trace, env = run_program(quota_rows, inputs, "样例A 定额计价(建筑)")
    return trace, env


# ------------------------------------------------------------------ 样例 B
def unit_price(rows):
    """清单综合单价 = 人工费+材料费+机械费+企业管理费+附加税+利润（建筑费率）。"""
    out = []
    fee = {"管理费": D("23.29"), "附加税": D("1.84"), "利润": D("15.99")}
    for r in rows:
        rgf, clf, jxf = D(r["人工费"]), D(r["材料费"]), D(r["机械费"])
        gl, fj, lr = (money(rgf * fee["管理费"] / 100),
                      money(rgf * fee["附加税"] / 100),
                      money(rgf * fee["利润"] / 100))
        total = money(rgf + clf + jxf + gl + fj + lr)
        up = money(total / D(r["工程量"]))
        hj = money(up * D(r["工程量"]))
        out.append({"项目编码": r["项目编码"], "项目名称": r["项目名称"],
                    "计量单位": r["计量单位"], "工程量": r["工程量"],
                    "人工费": rgf, "材料费": clf, "机械费": jxf,
                    "企业管理费": gl, "附加税": fj, "利润": lr,
                    "金额": total, "综合单价": up, "合价": hj})
    return out


def sample_b(list_rows, gf_rows):
    """清单计价（建筑，13 清单，一般计税）。"""
    items = unit_price([
        {"项目编码": "040901001001", "项目名称": "钢梯制作安装（含除锈刷油）",
         "计量单位": "t", "工程量": "5", "人工费": "8000",
         "材料费": "20000", "机械费": "3000"},
        {"项目编码": "040901002001", "项目名称": "钢梯油漆（调和漆二遍）",
         "计量单位": "m2", "工程量": "200", "人工费": "1600",
         "材料费": "2400", "机械费": "0"},
    ])
    A = money(sum(i["合价"] for i in items))
    A1 = money(sum(i["人工费"] for i in items))
    A2 = money(sum(i["机械费"] for i in items))
    B1, B2, B = money(600), money(0), money(2000)
    csf = {"GC_HBWMSGF": 2000, "GC_LSSSF": 800, "GC_QTZZCSF": 1200,
           "GC_QXZZCSF": 0, "GC_YCZJF": 0}
    ZZCSF = money(sum(csf.values()))          # 总价措施合计由措施清单汇总
    other = {"QTXMHJ": 5000}

    gf_inputs = {"DERGF_JZ": A1, "JSCS_DERGF_JZ": B1,
                 "DEJXF_JZ": A2, "JSCS_DEJXF_JZ": B2,
                 "GJXM_DERGF_JZ": 0, "GJXM_DEJXF_JZ": 0}
    gf_trace, gf_env = run_program(gf_rows, gf_inputs, "样例B 建筑工程规费", show=False)
    E = D([t["金额"] for t in gf_trace if t["序号"] == "5.1"][0])

    inputs = {"FBFXHJ": A, "DERGF": A1, "DEJXF": A2,
              "JSCSF": B, "JSCS_DERGF": B1, "JSCS_DEJXF": B2,
              "ZZCSF": ZZCSF, "ZYHJ_GF": E, **csf, **other}
    trace, env = run_program(list_rows, inputs, "样例B 清单计价(建筑)", show=False)
    return items, trace, env, gf_trace, gf_env


# ------------------------------------------------------------------ 样例 C
def sample_c(quota_rows):
    """结算审核：以样例A为送审，审减分部分项后重算为审定。"""
    shs_trace, shs = sample_a(quota_rows)
    shen_inputs = {
        "ZJF": 268000, "JSCSZJF": 14000, "GJXM_ZJF": 0,
        "RGF": 80400, "JSCSRGF": 4200, "GJXM_RGF": 0,
        "JXF": 32160, "JSCSJXF": 1680, "GJXM_JXF": 0,
        "SBF": 0, "ZCF": 0, "GJXM_SBF": 0, "GJXM_ZCF": 0,
        "RCJJC": 0,
        "D1": 20000, "D2": 0, "D3": 0, "D4": 0, "D5": 0,
    }
    sd_trace, sd = run_program(quota_rows, shen_inputs, "样例C 审定", show=False)
    return shs_trace, shs, sd_trace, sd


def main():
    quota_rows = load_program(FEE_CSV, QUOTA_FILE)
    list_rows = load_program(FEE_CSV, LIST_FILE)
    gf_rows = load_program(FEE_CSV, GF_FILE)
    print("取费行数：定额计价(建筑)=%d 清单汇总=%d 建筑规费=%d"
          % (len(quota_rows), len(list_rows), len(gf_rows)))

    a_trace, a_env = sample_a(quota_rows)
    items, b_trace, b_env, gf_trace, gf_env = sample_b(list_rows, gf_rows)
    c_shs_trace, c_shs, c_sd_trace, c_sd = sample_c(quota_rows)

    print("\n[样例B] 清单综合单价构成")
    for i in items:
        print("  %-14s %-22s %s %-4s 工程量=%s 人工=%s 材料=%s 机械=%s "
              "管理费=%s 附加税=%s 利润=%s → 综合单价=%s 合价=%s"
              % (i["项目编码"], i["项目名称"], i["工程量"], i["计量单位"],
                 i["工程量"], i["人工费"], i["材料费"], i["机械费"],
                 i["企业管理费"], i["附加税"], i["利润"], i["综合单价"], i["合价"]))
    print("  分部分项合计=%s 其中定额人工费=%s 定额机械费=%s"
          % (money(sum(i["合价"] for i in items)),
             money(sum(i["人工费"] for i in items)),
             money(sum(i["机械费"] for i in items))))

    print("\n[样例B] 清单计价汇总")
    for t in b_trace:
        print("  %-8s %-22s 基数=%-46s 费率=%-4s 金额=%s"
              % (t["序号"], t["费用名称"], t["基数式"], t["费率%"], t["金额"]))

    print("\n[样例C] 送审 vs 审定 逐行差异")
    shs_map = {t["费用代号"]: t for t in c_shs_trace}
    sd_map = {t["费用代号"]: t for t in c_sd_trace}
    print("  %-6s %-22s %14s %14s %12s" % ("代号", "费用名称", "送审", "审定", "审减"))
    for code in sd_map:
        if code not in shs_map:
            continue
        s, d = D(shs_map[code]["金额"]), D(sd_map[code]["金额"])
        print("  %-6s %-22s %14s %14s %12s"
              % (code, sd_map[code]["费用名称"], s, d, s - d))

    result = {
        "样例A_定额计价": {"留痕": a_trace, "工程总造价": a_env["M"]},
        "样例B_清单计价": {"清单": [dict((k, str(v)) for k, v in i.items()) for i in items],
                        "规费留痕": gf_trace,
                        "汇总留痕": b_trace, "工程总造价": b_env["G"]},
        "样例C_结算审核": {"送审": c_shs["M"], "审定": c_sd["M"],
                        "审减": str(c_shs["M"] - c_sd["M"]),
                        "审减率%": str(money((c_shs["M"] - c_sd["M"]) / c_shs["M"] * 100)),
                        "审定留痕": c_sd_trace},
    }
    with open(RESULT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print("\nRESULT_JSON=%s" % RESULT_JSON)
    print("样例A 工程总造价 = %s" % a_env["M"])
    print("样例B 工程总造价 = %s" % b_env["G"])
    print("样例C 送审 = %s 审定 = %s 审减 = %s"
          % (c_shs["M"], c_sd["M"], c_shs["M"] - c_sd["M"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
