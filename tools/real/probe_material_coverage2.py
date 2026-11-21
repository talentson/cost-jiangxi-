# -*- coding: utf-8 -*-
r"""材料明细覆盖率（页内口径，不受「乘数量」影响）：
每页内 Σ(材料明细合价) 与 Σ(子目材料合价 c11) 的关系，以及「其他材料费」占比。
同一页内明细行与子目行共享同一个「数量 q」与清单量 Q，所以页内比例与乘法无关。
只读。
"""
import datetime
import sys
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
sys.path.insert(0, str(WS))
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = WS / "samples" / "nas_工程样本" / "建筑工程.xls"


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    wb = read_workbook(str(XLS))
    s9 = next(x for x in wb["sheets"]
              if str(x["name"]).strip() == "表-09 工程量清单综合单价分析表")
    rows, nr, nc = to_rows(s9["cells"])

    # 切页：以「项目编码」行（c0=项目编码）开始，到「清单项目综合单价」行结束
    pages = []
    cur = None
    for r in range(nr):
        c0 = str(rows[r][0]).strip()
        if c0 == "项目编码":
            cur = {"start": r, "code": str(rows[r][1]).strip(),
                   "sub_c11": 0.0, "detail": 0.0, "other": 0.0, "n_detail": 0}
            pages.append(cur)
        if cur is None:
            continue
        if c0 == "清单项目综合单价":
            cur = None
            continue
        c5 = str(rows[r][5]).strip()
        if c5 == "人工费":          # 列头行
            continue
        c1 = str(rows[r][1]).strip()
        # 子目行：c0 是定额编号
        if c0 and c0[0].isalpha() and "-" in c0:
            v = num(rows[r][11])
            if v is not None:
                cur["sub_c11"] += v
            continue
        # 材料明细行：c1 是名称，c11 是合价
        if c1 and c1 not in ("材料费小计", "未计价材料费") and "主要材料" not in c1:
            v = num(rows[r][11])
            if v is None:
                continue
            if c1 == "其他材料费":
                cur["other"] += v
            else:
                cur["detail"] += v
            cur["n_detail"] += 1

    print(f"页数 {len(pages)}")
    tot_sub = sum(p["sub_c11"] for p in pages)
    tot_det = sum(p["detail"] for p in pages)
    tot_oth = sum(p["other"] for p in pages)
    print(f"\nΣ子目材料合价 c11（每定额单位）      {tot_sub:,.2f}")
    print(f"Σ材料明细合价（不含其他材料费）      {tot_det:,.2f}")
    print(f"Σ其他材料费                        {tot_oth:,.2f}")
    print(f"明细 + 其他                        {tot_det + tot_oth:,.2f}")
    print(f"（明细+其他）与 Σc11 的差           {(tot_det + tot_oth) - tot_sub:+,.2f}")

    # 每页自洽率
    ok = sum(1 for p in pages if abs(p["detail"] + p["other"] - p["sub_c11"]) <= 0.02)
    print(f"\n页内自洽（|明细+其他−c11| ≤ 0.02）：{ok}/{len(pages)} 页")

    if tot_det + tot_oth > 0:
        print(f"\n=== 覆盖率（页内口径）===")
        print(f"  具体材料占材料费 {(tot_det)/(tot_det+tot_oth)*100:.2f}%")
        print(f"  其他材料费占比   {(tot_oth)/(tot_det+tot_oth)*100:.2f}%   ← 无明细，无法逐项调差")

    # 明细条数分布
    n = [p["n_detail"] for p in pages]
    print(f"\n每页明细条数：min={min(n)} max={max(n)} 合计={sum(n)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
