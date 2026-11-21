# -*- coding: utf-8 -*-
"""装载 江西2004 序列级费率文件（数据侧抽取产物）→ 派生库 out\\gld_derived.sqlite。

数据源：`out\\fee_2004_gsp\\费率映射_长表.csv`（2,655 行）与 `字典表.csv`（85 行），
由数据侧 `tools\\import_\\extract_fee_gsp_2004.py` 从四个纯 UTF-8 XML 费率文件解出。
**引擎只消费，不重抽**；`gld.sqlite` 只读，本脚本写引擎自有库。

为什么需要它：`.DJ` 侧（`out\\取费程序_江西2004.csv`）给的是**每个费用文件烘死的费率**，
序列级这张表给的是「专业 × 工程所在地 × 工程类别」三维字典。两者互补：
  - 对账：程序里的费率 vs 字典同维度费率（`fee_program.crosscheck_2004_rates`）
  - 换维度：工程类别/所在地与程序烘死值不同时，有据可查（而不是改数）

两个坑（实测踩到，写在这里免得下一个人再踩）：
  ① 源 CSV 首列带 BOM：必须 `utf-8-sig` 读，否则列名变成 `\\ufeff文件`，全表 0 行而"不报错"。
  ② 条件串 `ProjectSiteDictID=1,ProjectTypeID=1` 里的字段名与字典表名**语义错位**：
     `ProjectSiteDictID` 索引的是「工程所在地」（字典表却叫 `ProjectTypeID`），
     `ProjectTypeID` 索引的是「工程类别」（字典表叫 `ProjectTypeDict`）。
     本脚本按语义落列：`site_id` / `project_class_id`，并在注释里写明错位关系。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\engine\\load_fee_rate_2004.py
  … --db <另一个库> --src <另一个抽取目录>
退出码：0 装载完成；2 用法/源文件缺失。
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import re
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEF_DB = os.path.join(WS, "out", "gld_derived.sqlite")
DEF_SRC = os.path.join(WS, "out", "fee_2004_gsp")

DDL = """
CREATE TABLE IF NOT EXISTS source_registry(
  id INTEGER PRIMARY KEY, src_name TEXT, src_file TEXT, rows INTEGER,
  loaded_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS fee_rate_2004(
  id INTEGER PRIMARY KEY,
  tax_method TEXT,            -- 一般计税 / 简易计税（源「计税」）
  bill_standard TEXT,         -- 13清单04定额 / 18清单（源「清单体系」）
  specialty_id TEXT,          -- 取费专业 ID（源「专业ID」）
  specialty TEXT,             -- 取费专业名（源「专业名」）
  ratio_key TEXT,             -- 源「费率列」，如 Ratio621
  ratio_name TEXT,            -- 源「费率名」，如 管理费
  cond_id TEXT,               -- 源「条件ID」
  cond TEXT,                  -- 源「条件」原串
  site_id TEXT,               -- 从 cond 取 ProjectSiteDictID → 工程所在地
  project_class_id TEXT,      -- 从 cond 取 ProjectTypeID     → 工程类别
  rate TEXT,                  -- 费率原值（保留原文比较，不用 float）
  status TEXT,                -- 空=正常；「待核实」=该格已列明但解析不通（费率留空）
  reason TEXT,                -- 待核实原因
  evidence TEXT,              -- 待核实旁证（如「部分 trace 读出 9，不作为费率采用」）
  src_file TEXT);             -- 源「文件」
CREATE TABLE IF NOT EXISTS fee_rate_dict_2004(
  id INTEGER PRIMARY KEY,
  tax_method TEXT, bill_standard TEXT,
  table_name TEXT, table_cn TEXT, key TEXT, value TEXT,
  default_checked TEXT, src_file TEXT);
"""

COND_RX = re.compile(r"ProjectSiteDictID=(\d+)\s*,\s*ProjectTypeID=(\d+)")


def rows_of(path: str) -> list[dict]:
    """读源 CSV：**必须 utf-8-sig**（首列带 BOM，实测踩过）。"""
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def load(db_path: str, src_dir: str) -> int:
    long_csv = os.path.join(src_dir, "费率映射_长表.csv")
    dict_csv = os.path.join(src_dir, "字典表.csv")
    hold_csv = os.path.join(src_dir, "待核实格_占位行.csv")
    finger_json = os.path.join(src_dir, "产物指纹.json")
    for p in (long_csv, dict_csv):
        if not os.path.isfile(p):
            print("缺少源文件：%s" % p, file=sys.stderr)
            return 2
    rates = rows_of(long_csv)
    dicts = rows_of(dict_csv)
    # 待核实格：数据侧单列的一份，**必须一起装载**——只装长表的话，这格在下游表现为
    # 「该档不存在」并被归进「未映射」从此消失；装了它，下游才能报「该档已列明待核实」。
    holds = rows_of(hold_csv) if os.path.isfile(hold_csv) else []

    # 内容指纹（数据侧 产物指纹.json）：按内容对齐，不看 mtime。
    # 实测「长表 mtime 比库新 10 分钟但内容一致」——mtime 差 ≠ 内容差。
    fp_note, fp_bad = _check_fingerprint(finger_json, src_dir)

    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    con = sqlite3.connect(db_path)
    con.executescript(DDL)
    # 只 drop 自己的两张表：同库另有 fee_program_2004 / fee_row_2004（另一个装载器建的）
    con.executescript("DROP TABLE IF EXISTS fee_rate_2004;"
                      "DROP TABLE IF EXISTS fee_rate_dict_2004;")
    con.executescript(DDL)

    n_rate = n_no_cond = 0
    for r in rates:
        cond = (r.get("条件") or "").strip()
        m = COND_RX.search(cond)
        site_id = m.group(1) if m else None
        class_id = m.group(2) if m else None
        if m is None:
            n_no_cond += 1
        con.execute(
            "insert into fee_rate_2004(tax_method,bill_standard,specialty_id,specialty,"
            "ratio_key,ratio_name,cond_id,cond,site_id,project_class_id,rate,"
            "status,reason,evidence,src_file)"
            " values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (r.get("计税"), r.get("清单体系"), r.get("专业ID"), r.get("专业名"),
             r.get("费率列"), r.get("费率名"), r.get("条件ID"), cond,
             site_id, class_id, (r.get("费率") or "").strip(),
             (r.get("状态") or "").strip() or None,
             (r.get("原因") or "").strip() or None,
             (r.get("旁证") or "").strip() or None, r.get("文件")))
        n_rate += 1

    n_hold = 0
    for r in holds:
        cond = (r.get("条件") or "").strip()
        m = COND_RX.search(cond)
        con.execute(
            "insert into fee_rate_2004(tax_method,bill_standard,specialty_id,specialty,"
            "ratio_key,ratio_name,cond_id,cond,site_id,project_class_id,rate,"
            "status,reason,evidence,src_file)"
            " values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (r.get("计税"), r.get("清单体系"), r.get("专业ID"), r.get("专业名"),
             r.get("费率列"), r.get("费率名"), r.get("条件ID"), cond,
             m.group(1) if m else None, m.group(2) if m else None,
             "",                      # 费率**留空**：待核实不得填推测值
             (r.get("状态") or "待核实").strip(),
             (r.get("原因") or "").strip() or None,
             (r.get("旁证") or "").strip() or None, r.get("文件")))
        n_hold += 1

    for r in dicts:
        con.execute(
            "insert into fee_rate_dict_2004(tax_method,bill_standard,table_name,table_cn,"
            "key,value,default_checked,src_file) values(?,?,?,?,?,?,?,?)",
            (r.get("计税"), r.get("清单体系"), r.get("表名"), r.get("表中文名"),
             r.get("键"), r.get("值"), r.get("默认选中"), r.get("文件")))
    n_dict = len(dicts)

    con.execute("delete from source_registry where src_name in "
                "('fee_rate_2004','fee_rate_dict_2004')")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    con.execute("insert into source_registry(src_name,src_file,rows,loaded_at,note)"
                " values(?,?,?,?,?)",
                ("fee_rate_2004", long_csv, n_rate, now,
                 "江西2004 序列级费率（专业×工程所在地×工程类别）；下游："
                 "fee_program.crosscheck_2004_rates"))
    con.execute("insert into source_registry(src_name,src_file,rows,loaded_at,note)"
                " values(?,?,?,?,?)",
                ("fee_rate_2004_hold", hold_csv, n_hold, now,
                 "待核实格（费率留空、带原因与旁证）；下游据 status 与「未映射」分桶"))
    con.execute("insert into source_registry(src_name,src_file,rows,loaded_at,note)"
                " values(?,?,?,?,?)",
                ("fee_rate_dict_2004", dict_csv, n_dict, now,
                 "费率字典（工程所在地/工程类别/取费专业/税改期数）"))
    if fp_note:
        con.execute("insert into source_registry(src_name,src_file,rows,loaded_at,note)"
                    " values(?,?,?,?,?)", ("产物指纹", finger_json, 0, now, fp_note))
    con.commit()
    con.close()

    print("FEE_RATE_2004=DONE db=%s" % db_path)
    print("  费率行 %d（无条件串 %d）｜待核实行 %d ｜字典行 %d"
          % (n_rate, n_no_cond, n_hold, n_dict))
    print("  %s" % (fp_note or "FINGERPRINT=NA（无 产物指纹.json）"))
    print("  幂等：重跑先 drop 自己的两张表，不追加；同库 fee_program_2004 不受影响")
    return 0


def _check_fingerprint(finger_json: str, src_dir: str) -> tuple:
    """按**内容**（sha256）核对数据侧产物指纹；返回 (说明文本, 不符清单)。

    看内容不看 mtime：实测长表 mtime 比装载库新 10 分钟而内容一致，
    只看时间会误判过期；反之内容被改过也会被时间掩盖。
    """
    if not os.path.isfile(finger_json):
        return "", []
    try:
        with io.open(finger_json, encoding="utf-8") as fh:
            fp = json.load(fh)
    except (OSError, ValueError) as exc:
        return "FINGERPRINT=UNREADABLE（%s）" % exc, []
    files = (fp.get("文件") or {})
    self_name = os.path.basename(finger_json)
    bad, skipped = [], []
    for name, meta in files.items():
        if name == self_name:
            # **自指必然不符**：文件不可能包含自己的最终 sha256（写进去哈希就变了）。
            # 实测 指纹件登记自己 1167 字节、实际 1332 字节。跳过并说明，不当缺陷。
            skipped.append(name)
            continue
        path = os.path.join(src_dir, name)
        want = (meta or {}).get("sha256")
        if not want or not os.path.isfile(path):
            continue
        got = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if got != want:
            bad.append(name)
    if bad:
        return ("FINGERPRINT=MISMATCH n=%d 不符：%s（源产物与指纹对不上，"
                "先确认是否正在重生成）" % (len(bad), "、".join(sorted(bad))), bad)
    return ("FINGERPRINT=OK n=%d（按内容核对，不看 mtime；跳过自指项 %s）"
            % (len(files) - len(skipped), "、".join(skipped) or "无"), [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="装载江西2004 序列级费率（引擎侧）")
    ap.add_argument("--db", default=DEF_DB)
    ap.add_argument("--src", default=DEF_SRC)
    a = ap.parse_args(argv)
    return load(a.db, a.src)


if __name__ == "__main__":
    raise SystemExit(main())
