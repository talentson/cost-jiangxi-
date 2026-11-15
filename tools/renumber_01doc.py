# -*- coding: utf-8 -*-
"""01-广联达数据格式.md 章号重排：把并行写入的「第二轮补充」「第三轮」并回正文，
按 Chief 定案排成连续 0→20，并修正交叉引用。只改章号与顺序，不改任何结论内容。"""
import re, io, os

P = r"D:\dsh\计价软件\01-广联达数据格式.md"
lines = open(P, encoding="utf-8").read().split("\n")

# 1) 定位一级标题
idx = [i for i, s in enumerate(lines) if s.startswith("## ")]
pre = lines[:idx[0]]
secs = []
for k, i in enumerate(idx):
    j = idx[k + 1] if k + 1 < len(idx) else len(lines)
    secs.append(lines[i:j])

def title(sec):
    return sec[0]

# 2) 按标题认领
def find(*keys):
    for s in secs:
        if all(k in s[0] for k in keys):
            return s
    raise KeyError(keys)

S = {}
S[0] = find("## 0. 结论速览")
S[1] = find("## 1. 目录布局")
S[2] = find("## 2. 定额库明文层")
S[3] = find("## 3. 数值存储")
S[4] = find("## 4. 编码串")
S[5] = find("## 5. 加密容器一")
S[6] = find("## 6. 容器二")
S[7] = find("## 7. 工程文件 GBQ7")
S[8] = find("## 8. 清单库")
S[9] = find("## 9. 标准换算")
S[10] = find("## 10. 与神机妙算")
S[11] = find("## 11. 报表模板")
S[12] = find("## 12. 未解")
S[13] = find("## 13. 工具与产物")
S[14] = find("## 14. 纪律与边界")
S[15] = find("## 15. GBQ7 工程数据解码")
S[16] = find("## 17. zlib 对象流的版本边界")
S[17] = find("## 15. 第二轮补充")
S[18] = find("## 16. 清单标准换代")
S[19] = find("## 18. 可回读通道")
S[20] = find("## 19. 各册校验口径")

order = [S[i] for i in range(21)]

# 未认领的散落 ## 块（原本被并行写入塞在 §19 后面）并进 §20，降为 ### 20.k
claimed = set(id(x) for x in order)
stray = [s for s in secs if id(s) not in claimed]
if stray:
    for s in stray:
        S[20].extend(s)
    print("并入 §20 的散块:", [s[0][:40] for s in stray])

# 3) 重排章号：块内只有第一行是章标题，其余 ## 一律降级为 ###
out = list(pre)
for n, sec in enumerate(order):
    subk = 0
    for pos, ln in enumerate(sec):
        if pos == 0 and ln.startswith("## "):
            body = re.sub(r"^\d+\.\s*", "", ln[3:])
            out.append("## %d. %s" % (n, body))
        elif ln.startswith("## "):
            subk += 1
            body = re.sub(r"^\d+\.\s*", "", ln[3:])
            out.append("### %d.%d %s" % (n, subk, body))
        elif ln.startswith("### "):
            body = ln[4:]
            m = re.match(r"^(\d+)\.(\d+)\s*(.*)$", body)
            rest = m.group(3) if m else body
            if n == 20:
                subk += 1
                out.append("### 20.%d %s" % (subk, rest))
            else:
                out.append("### %d.%s %s" % (n, m.group(2) if m else "1", rest))
        else:
            out.append(ln)

txt = "\n".join(out)

# 4) 交叉引用修正（旧号 → 新号）
fixes = [
    ("§15 + §17", "§15 + §16"),
    ("（§18）", "（§19）"),
    ("| §18 |", "| §19 |"),
    ("§15.1", "§17.1"),
    ("§15.2", "§17.2"),
]
for a, b in fixes:
    txt = txt.replace(a, b)

open(P, "w", encoding="utf-8", newline="").write(txt)

# 5) 校验
chk = txt.split("\n")
heads = [s for s in chk if s.startswith("## ")]
print("行数 =", len(chk), " 一级标题 =", len(heads))
nums = []
for h in heads:
    m = re.match(r"^## (\d+)\.", h)
    nums.append(int(m.group(1)) if m else -1)
print("章号序列 =", nums)
print("连续? ", nums == list(range(len(nums))))
print("重复? ", len(nums) != len(set(nums)))
for h in heads:
    print("  ", h[:70])
