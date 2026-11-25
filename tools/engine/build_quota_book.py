# -*- coding: utf-8 -*-
"""生成生产表 `quota_book`：只收「严格校验通过」的定额条目，可疑/重复一律隔离。

严格校验（全部满足才进 quota_book）：
1. 中文 ≥4 字，中文占比 ≥60%；
2. 无控制字符、无连续拉丁字母（>3 个）；
3. 含至少一个领域词；
4. 单位为空时，名称必须含空格（说明是「子目 规格」结构）；
5. 同书 (名称,单位) 不重复；
6. 来源可追溯：书/册/页/编号 任一非空。

其余进 `quota_book_quarantine`（保留原始行，便于后续修复）。
"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"

DOMAIN = re.compile(
    "土|石|砖|砌|混凝土|砼|砂浆|钢筋|钢|铁|木|门|窗|瓦|防水|保温|抹灰|涂料|油漆|管|电缆|"
    "桥|路|涵|隧道|池|井|树|草|花|苗|运|安装|制作|拆除|刷|架|模|板|柱|梁|墙|面|层|龙骨|"
    "座|台|套|组|块|条|根|网|布|膜|胶|漆|笼|挖|填|夯|桩|钻|切|锯|磨|抛|压|挂|吊|绑|拧|穿|配|"
    "类土|深度|直径|厚度|标高|运距|宽度|高度|浇筑|铺设|搭设|拼装|焊接|除锈")
CTRL = re.compile(r"[\x00-\x1f\x7f]")
# 构件/物件名词（砌筑类子目多为「名词+材质」结构）
NOUN = re.compile("砖基础|砖墙|砖柱|垫层|基础|面层|找平层|屋面|防水|保温|楼地面|踢脚|墙面|天棚|"
                  "门窗|木门|钢门|窗台|楼梯|台阶|散水|坡道|雨水口|检查井|管道|支架|桥|涵|隧道|"
                  "路基|路面|人行道|侧石|缘石|树池|苗木|草坪|花卉|绿篱|栏杆|扶手|油漆|涂料|"
                  "推土机|挖掘机|起重机|压路机|摊铺机|搅拌机|装载机|自卸车|汽车|泵|机|设备|仪表|"
                  "定额编号")
# 子目名必须含「动作/工艺」词，避免「一、二类土」这类纯规格碎片冒充子目
ACTION = re.compile(
    "挖|砌|浇|铺|安装|制作|拆除|涂|刷|钉|焊|运|填|夯|打|钻|切|磨|吊|挂|绑|拼|搭|抹|贴|摊|"
    "碾压|开挖|回填|运输|除锈|防腐|保温|找平|压光|勾缝|灌浆|养护|支护|降水|顶进|衬砌|喷|锚|"
    "注浆|张拉|压浆|封|包|缠|穿|配|连接|调试|试压|冲洗|消毒|吹扫|探伤|清理|修整|整平|破碎|"
    "破碎|筛|拌|搅|捣|振|切边|倒角|拼装|组对|就位|找正|紧固|铆|粘|镶|嵌|裁|折|弯|卷|压|剪")
LATIN_RUN = re.compile(r"[A-Za-z]{4,}")


OCR_BOOKS = {"市政", "安装", "房建", "园林2023", "园林", "机械台班", "仪表台班"}


UNIT_OK = re.compile(
    r"^((?:10|100|1000)?(?:m2|m3|m|㎡|m²|m³|km|t|kg|个|座|处|套|台|组|根|株|棵|只|条|块|樘|次|项|元|丛))")
PRICE_PREFIX = re.compile(r"^(价|费|合价|单价|金额|定额编号|定额号)[\s:：]*")
TAIL_JUNK = re.compile(r"[\s.。·\"''\u2018\u2019\u201c\u201d]+$")


TAIL_UNIT = re.compile(r"(个|台|套|组|根|条|块|樘|座|处|株|棵|m2|m3|m|t|kg|组|对|副|只)$", re.I)


LEAD_JUNK = re.compile(r"^[^\u4e00-\u9fffA-Za-z0-9]+")
# 旧库名称开头的 OCR 垃圾字（实测高频，剥掉不影响语义）
JUNK_HEADS = "丶佞僰嚅葮酊抷坂凶舍嗗嘧"


def repair(name: str) -> str:
    """温和修复：去价格表头前缀、首尾标点、重复粘连单位、「台班」尾巴。"""
    n = LEAD_JUNK.sub("", (name or "").strip())
    k = 0
    while k < 2 and len(n) > 6 and n[0] in JUNK_HEADS:
        rest = n[1:]
        if len(re.findall(r"[\u4e00-\u9fff]", rest)) >= 4:
            n = rest
            k += 1
        else:
            break
    n = LEAD_JUNK.sub("", n)
    n = PRICE_PREFIX.sub("", n)
    n = TAIL_JUNK.sub("", n)
    if n.endswith("台班"):                  # 台班单价表里没有这个尾巴
        n = n[:-2].strip()
    for _ in range(2):                     # 最多剥两段，避免把正常尾字吃掉
        m = TAIL_UNIT.search(n)
        if not m:
            break
        cand = n[:m.start()].strip()
        if len(re.findall(r"[\u4e00-\u9fff]", cand)) < 4:
            break
        n = cand
    return n


def ok(row: tuple[str, str, str, str, str]) -> bool:
    book, name, unit, vol, page = row
    n = (name or "").strip()
    if len(n) < 4:
        return False
    if CTRL.search(n) or LATIN_RUN.search(n):
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", n))
    # 分母只算「中英文实字」，不把数字/标点算进去，否则「伐树 树干胸径10~20cm」会被误杀
    letters = len(re.findall(r"[\u4e00-\u9fffA-Za-z]", n))
    if cjk < 4 or cjk / max(letters, 1) < 0.6:
        return False
    if not DOMAIN.search(n):
        return False
    # 语义门只对 OCR 书生效；旧序列 dat 库（2000-2012）结构本身可信，不要求语义词
    if book in OCR_BOOKS and not ACTION.search(n) and not NOUN.search(n):
        return False
    if re.match(r"^(价|费|合价|单价|金额|定额|编号)", n):
        return False
        return False
    m = ACTION.search(n)
    if m and m.start() < 2 and len(n) < 8:   # 动作词在最前面且名字很短 → 多为表头碎片
        return False
    if len(n) < 5:
        return False
    if not (unit or "").strip() and " " not in n:
        return False
    if not any((book, vol, page)):
        return False
    return True


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book(
        书 TEXT, 册 TEXT, 页 INTEGER, 编号 TEXT, 名称 TEXT, 单位 TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book_cand(
        书 TEXT, 册 TEXT, 页 INTEGER, 编号 TEXT, 名称 TEXT, 单位 TEXT)""")
    con.execute("DELETE FROM quota_book_cand")
    con.execute("""CREATE TABLE IF NOT EXISTS quota_book_quarantine(
        书 TEXT, 册 TEXT, 页 INTEGER, 编号 TEXT, 名称 TEXT, 单位 TEXT, 原因 TEXT)""")
    con.execute("DELETE FROM quota_book")
    con.execute("DELETE FROM quota_book_quarantine")
    rows = con.execute("SELECT 书, 名称, 单位, 册, 页, 编号 FROM quota_book_ocr").fetchall()
    seen: set[tuple[str, str, str]] = set()
    kept = quarantined = 0
    for book, name, unit, vol, page, code in rows:
        fixed = repair(name)
        if fixed != name:
            con.execute("UPDATE quota_book_ocr SET 名称=? WHERE 书=? AND 名称=?",
                        (fixed, book, name))
            name = fixed
        if not ok((book, name, unit, str(vol), str(page))):
            con.execute("INSERT INTO quota_book_quarantine VALUES (?,?,?,?,?,?,?)",
                        (book, vol, page, code, name, unit, "校验未过"))
            quarantined += 1
            continue
        mu = UNIT_OK.match((unit or "").strip())
        unit = mu.group(1) if mu else (unit or "").strip()
        key = (book, (name or "").strip(), unit)
        if key in seen:
            con.execute("INSERT INTO quota_book_quarantine VALUES (?,?,?,?,?,?,?)",
                        (book, vol, page, code, name, unit, "同书重复"))
            quarantined += 1
            continue
        seen.add(key)
        con.execute("INSERT INTO quota_book(书,册,页,编号,名称,单位) VALUES (?,?,?,?,?,?)",
                    (book, vol, page, code, name, unit))
        kept += 1
    # 基价回填（来自旧序列 dat 的 8 字节 double，见 parse_old_quota_price.py）
    con.execute("""UPDATE quota_book SET 基价=(
        SELECT p.基价 FROM quota_book_price p
        WHERE p.书=quota_book.书
          AND replace(replace(p.名称,' ',''),'（','(')=replace(replace(quota_book.名称,' ',''),'（','(')
          AND ifnull(p.单位,'')=ifnull(quota_book.单位,'') LIMIT 1)
        WHERE EXISTS (SELECT 1 FROM quota_book_price p
        WHERE p.书=quota_book.书
          AND replace(replace(p.名称,' ',''),'（','(')=replace(replace(quota_book.名称,' ',''),'（','(')
          AND ifnull(p.单位,'')=ifnull(quota_book.单位,''))""")

    # 候选表 = 原表中「未进生产表」的条目（去重后），供界面分级展示
    con.execute("""INSERT INTO quota_book_cand(书,册,页,编号,名称,单位)
        SELECT 书,册,页,编号,名称,单位 FROM (
            SELECT o.*, ROW_NUMBER() OVER (PARTITION BY o.书, o.名称, ifnull(o.单位,'')
                                           ORDER BY o.页) rn
            FROM quota_book_ocr o
            WHERE NOT EXISTS (SELECT 1 FROM quota_book b
                WHERE b.书=o.书 AND b.名称=o.名称 AND ifnull(b.单位,'')=ifnull(o.单位,''))) t
        WHERE rn=1""")
    con.commit()
    cand = con.execute("SELECT COUNT(*) FROM quota_book_cand").fetchone()[0]
    print("quota_book 保留 %d 条；候选 %d 条；隔离 %d 条" % (kept, cand, quarantined))
    for book, n in con.execute("SELECT 书, COUNT(*) FROM quota_book GROUP BY 书 ORDER BY 2 DESC"):
        print("  %-10s %6d" % (book, n))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
