## 12-01 第四轮：信息价 / 人工调差 / 说明文档 / 取费费率 / 报表模板 / 取费结构

阶段：完成。源库全程只读。

### 突破一：`.XXJ` 与 `.Dict` 全部解开（原判定为死路）

`Microsoft.Jet.OLEDB.4.0` 只有 32 位版本，64 位 PowerShell / Python 枚举为空。
改用 **`C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe` + ADODB.Connection** 直连即可。
`MSysObjects` 无读权限，改 `OpenSchema(20)` 枚举表名，`OpenSchema(4)` 取列。

13 个 Jet 库（8 × `.XXJ` + 5 × `Resource.Dict`）全部导出：
- 南昌2012年2月价格信息：2,319 条材料价
- 人工费调整：赣建价[2011]8号（47/57）、[2013]5号（60/73）、[2018]5号（64/78/91/102）
- 人防工程人工工资标准（2018）：10 条
- 各序列 Resource.Dict：人材机字典 + 映射关系

**踩坑**：PS 5.1 按 GBK 解码无 BOM 的 `.ps1`，中文路径变乱码；必须写成 UTF-8 **带 BOM**。

### 突破二：信息价挂接定额（99.8% 命中）

`SingleResRelation` 表提供 `InfoResCode → NormDBResCode` 映射（7,734 条 / 1,053 个码），
对 `resources.res_code` 命中 **1,048/1,053**，去重后落成 **7,868 条挂接**。

**单位口径必须处理**：`UnitFactor` 分布为 None(6,427) / 1.0(634) / 0.001(585) / 100(48) / 0.01(26) / 1000(8) / 10(6)。
白水泥信息价 530（元/吨）× 0.001 = 0.53 元/kg，对基价 0.51 差 +0.02 —— 换算后完全吻合。
**直接相减会得到 529 倍的错值**，这是必须乘系数的硬证据。

### 突破三：取费费率从文档表格取得

`.FY/.DJ/.CSX/.GSP` 二进制为 `00 00 00 01` + 高熵密文，无法直读。
但 15 个 CHM 解包后有 2017 版《费用定额》完整明文表格，按 `<table>` 逐格解析并展开 rowspan/colspan，
得到 **104 条费率**（9 专业 × 11 项 + 5 项税金）。

校验点：建筑工程 安全文明 9.43 / 临时设施 4.04 / 其他措施 4.16 / 管理费 23.29 / 利润 15.99，
与人防 2018 规则文本、营改增计算程序表相互印证。

### 突破四：CHM 与 RPT 解包

- CHM：`hh.exe -decompile` 需要**目标目录预先存在**且走 ASCII 临时路径，15 个 → 1,885 个 HTML → 去标签入库 **1,629 篇 / 193 万字**。
- RPT：双层 ZIP（外层 ZIP → 内层 ZIP → XML MetaData），787 个全部解析成功，0 失败，分 5 个报表组。
- GSPModel XML：877 个明文文件只有 schema 无数据行，提取 **22,802 行**表/字段定义（40+ 表）。
  其中 `Conv1~Conv8` 是各类换算规则表（一类/二类/三类/厚度/混合配比/工料消耗/乘系数/综合子目）。

### 环境坑（重要）

D 盘默认 `journal_mode=delete` 时 **SQLite 的 DDL 会静默不落盘**：`CREATE TABLE` 不报错、
`sqlite_master` 为空、文件 0 字节。必须显式 `PRAGMA journal_mode=OFF`（或 MEMORY），
且残留的 `-journal` 文件被锁时会持续阻塞，需先删除。

### 产物

- `out/gbq4_info_price.sqlite` — price_item 2,319 / price_map 7,734 / res_catalog 26 / price_linked 7,868 / labor_adjust 70
- `out/gbq4_fee_rates.sqlite` — fee_rate 104
- `out/gbq4_docs.sqlite` — chm_doc 1,629 / chm_toc 1,921
- `out/gbq4_meta.sqlite` — rpt_template 787 / gsp_schema 22,802
- `out/信息价_南昌2012_挂接定额.csv`、`out/人工费调整_各期.csv`、`out/定额取费费率_2017.csv`、`out/报表模板清单.csv`、`out/取费程序结构字典.csv`
- `out/gbq4_全库资料导出报告_v3.html`

### 新发现的缺陷

- `resources.price > 50000` 共 **206 条**呈浮点错位特征（419430.4 / 503316.48 / 51118.08），
  已在信息价表中标 `基价存疑`，不参与价差统计。
- `resources.unit` 部分册存的是规格型号（C15、D25×2）而非计量单位。

### 剩余未解

加密二进制 357 个（`.FY/.DJ/.CSX/.QTF/.GSP/.DLF`）算法未逆向；费率已由文档补齐，结构已由 schema 补齐。
源库内信息价仅南昌 2012 年 2 月一期，无其他地市/期次。

## 12-01 GBQ4 三费分解导出（闭合率 99.0%）

阶段：完成。源库只读。

突破：记录里直接写有定额编制时的费用分解——`ff×4 | 1B len + 编号 | 00 | f64 人工费 | f64 材料费 | f64 机械费`，
三者之和恰等于子目基价（轨交 1-24：27.40 = 8.14 + 15.57 + 3.69）。这是**官方口径**，不依赖库内材料单价。

成果：
- `out/gbq4_quota_fees.csv` / sqlite 表 `quota_fee`：94,758 子目，三费闭合 93,849 = **99.0%**。
- 分册：轨交 100.0%、市政2017 100.0%、安装2017 100.0%、市政2006 100.0%、园林 100.0%、
  人防2013 99.9%、安装2001 98.1%、建筑基础 98.4%、修缮 96.1%。

关键认知修正：
- 此前「基价闭合率只有 87.6%、轨交仅 55.3%」不是解析错误——轨交的材料费按库内现价算比编制时高 45%，
  重算必然偏高。**三费分解才是该册的权威口径**。
- 人防2013 的两个工日单价 75（掘开式）/ 78（坑地道）均为真值，不是解析错误。
- 「量价自洽选基价」实验净效果为负（修缮 94.6%→93.4%），已否定并记录。

未完成：`.XXJ` 人工费调差（Access Jet 4.0 无驱动）；取费程序与报表模板。
下一动作：若继续，优先级为 `.XXJ` 解析（人工单价政策调差）> 取费模板。

## 12-01 GBQ4 全库导出 v2（解析纠错，闭合率 41.6% → 87.6%）

阶段：完成。源库 `D:\Program Files (x86)\GrandSoft\数据库\江西\` 全程只读。

成果：
- 16 册定额 / 104,817 子目 / 1,103,225 行消耗量 / 62,533 人材机 / 6 套清单 10,564 条。
- 基价闭合率（±0.5%%）：**87.6%%**（89,642 / 102,388）。上一版 41.6%%，最初版 22.3%%。
- 破解记录内人材机对布局：`i32 id | f64 用量 | 0x01 | 类别 | 3×00 | f64 复核值`（25 字节）。
- 发现类别字节 1=人工 2=材料 3=机械 **5=未计价主材**；未计价主材 13,562 行不计入基价，剔除后闭合率跃升。

本轮修的三个真 bug：
1. 宽松扫描把 `01 02 00 00 00` 里的 `02 00 00 00` 当 id=2 → 小 id 空间（2001/2004）产生约 110 万伪项。
2. `range(0, n-25)` 的 off-by-one，导致每条记录最后一个材料对必被漏掉（2017 从 100%% 掉到 54.8%% 的真因）。
3. `main` 里用「单材料反推单价」无条件覆盖字段单价，反而把闭合率从 65.7%% 压到 41.6%%；改为字段单价优先。

偏差残余 12,746 条的定性：
- 抽样核到材料单价本身正确（水 3.37、电 0.98、综合工日 85.00、型钢 4.26 均与定额口径一致）。
- 2001 修缮册部分子目基价字段定位偏移（如 1-35 取到 0.0225，实际 31.59）——`find_base_price` 遇 8 连 ff 分隔符时的定位缺陷，下一轮修。
- 安装类为定额编制时的材料/台班单价版本差，属数据口径，非解析错误。

产物：
- out/gbq4_library.sqlite（711.4 MB，quota_consum 增 cat 列）
- out/gbq4_quota_consum_final.csv（1,103,225 行 × 12 列）
- out/消耗量按册/*.csv（16 个）
- out/gbq4_全库资料导出报告.html（新版）
- tools/engine/gbq4_report_v2.py（报告生成）

未完成：`.XXJ`（Access Jet 4.0，无驱动）；取费程序与报表模板；2001 修缮册基价定位。
下一动作：修 `find_base_price` 对 8 连 ff 的处理，预期再提 10 个百分点。

# SDD progress（接续卡）

## 12-01 GBQ4 全库资料导出（16 册定额 + 6 套清单，源库只读）

- **当前阶段**：GBQ4 数据库全量盘点并导出完成。库不是只有 2017 三册，而是 5 个年度序列 × 4 类目 = **16 册定额 + 6 套清单**。
- **成果**：定额子目 **102,946**、消耗量明细 **2,213,239 行**、人材机 **62,533 条**、清单项目 **10,564 条**（含工程量计算规则 9,176、项目特征 8,505）。
  人工工日单价：2001 期 17.55/19.00、2004 期 23.50、**2017 期 85.00（装饰 96.00）**。
- **产物**：`out/gbq4_library.sqlite`（711 MB，4 表 + 索引，可查询）、`out/gbq4_resources.csv`、`out/gbq4_bill_items.csv`、
  `out/消耗量按册/*.csv`（16 个）、`out/gbq4_全库资料导出报告.html`。
- **证据**：① 清单规则版本差异可辨（010101001 在 2013 为「首层建筑面积」、2008/2004 为「首层面积」）；
  ② 2017 房建/市政基价闭合率 **100.0%**，人工工日解出 85.0202（真值 85.00）；③ 1-1 复算 2.096×85=178.16 与记录基价一致。
- **已知偏差**：2000–2004 各册基价闭合率 9.7%–61.1%（单位估价表基价构成与 2017 不同，非消耗量错误）；单价列在 2001 册应重算。
- **未完成**：① `.XXJ` 政策调差（Access Jet 4.0）未解析，本机无 OLEDB 驱动且 pip 触发 `WinError 145`；
  ② 费用文件/独立费模板/单价构成/措施项目模板/报表模板未导；③ 未写入 `out/gld.sqlite`（只读库，需另立新库或经批准）。
- **下一动作**：确认是否把消耗量入库到 `sjms_quota.sqlite` 的 `quota_consum_2017`/新增多期表；确认取费资料是否需要继续解析。
- **阻塞**：无。**复盘**：详见 `docs/reference/各年度数据完整性评估.md §11.11`。


## 12-01 GBQ4 明文库导出成功（270 分钟，源库只读，未改库未提交）

- **当前阶段**：2017 江西定额消耗量已拿到。改数据源绕开 GCCP token 硬阻塞：GBQ4.0（GrandSoft）自带 2017 江西库为**明文、无 token**，
  子目记录尾部内联 `<i32 人材机ID, f64 用量>`，ID 空间与 GCCP 侧一致（847785=综合工日）。
- **成果**：三册 25,581 子目 / **304,357 行**消耗量 / 8,006 种人材机；子目名 100%、单位 99.3%（148 种）。
  产出 `out/gbq4_2017_consum_final.csv`（57 MB）与 `out/gbq4_2017_定额库导出报告.html`。
- **证据**：① 超定方程组（25,385×8,416）最小二乘独立解出综合工日 **85.0202**（真值 85.00）；② 92.0% 方程残差 <0.5%，
  <1% 达 95.6%，<5% 达 99.1%；③ 严格复算 16,244/25,385（64.0%）在 0.5% 内闭合。
  证据文件 `_recon/gbq4_parse.txt`、`gbq4_solve.txt`、`gbq4_final.txt`。
- **偏差成因已定位**：含未计价主材的子目（如 2-1-45 袋装砂井，编织袋/钢轨/枕木不计入基价）复算必然偏高，数据本身正确。
- **未完成**：① 单价列 1.6 万行仍回退记录字段值，未逐条校正；② 仅覆盖三册（人防/园林/仿古未导）；③ 未入库到 sqlite，
  `quota_consum_2017` 表仍为空；④ 测试门禁 basetemp `WinError 183/145` 未修。
- **下一动作**：① 与用户确认入库口径（2017 定额口径标签、来源字段）后再写库；② 补导其余分册；③ 修正 2-1 系列单价回退项。
- **阻塞**：无（源库只读，无阻塞）。**复盘**：已按「目标/实际/证据/待办」落本文与 `docs/reference/各年度数据完整性评估.md §11.10`。


更新时间：2026-12-01（T-20261201-001 2017 名称来源修正：note/来源列同源、core 931 passed）
HEAD：以 `git log -1` 为准
规则：每轮开始读本文件；每轮结束更新「当前阶段 / 下一动作 / 阻塞 / 证据」；阶段未复盘不进下一阶段。
本文件已入库（Q24，`434ef1e`）；仅 `.superpowers/sdd/_scratch/` 忽略。

## 12-01 token 逆向第三轮（侦察收口，未改库未提交）

更新时间：2026-12-01（本轮结束）

- 路线：仍按用户指令继续静态逆向 token 变换，未启动 GUI、未改产品代码/数据库。
- **本轮决定性结论**：token 是「跨库全局材料身份」编码，明文不是任何一册的编号/名称/自增 ID。
  - 同一 token `wznzD/urwb8=` 在 20 册编号各异而语义一致（RGFBC/RGF/az0010/0000010/00010104/GJ00001/FG00001/00010101/SZWS1 全部指向「综合工日/综合人工/人工费」类）。证据 `recon_token_scope.py` → `_recon/token_scope.txt`。
  - 因此此前「用 code/name/id 反推算法」的三大类穷举必然 0 命中（明文选错，不是密钥错）。
- **索引域与子目域零交集**：20 册 `人材机索引.Index` union 后 46,759 token；2017 房建 `子目数据.dat` 25,295 token（127,534 次出现，空占位 `mHEIK7SBGYc=` 13,398 次）。单册可解释 0.0%，跨册 union 可解释 0 个。证据 `recon_cross_union.py` → `_recon/cross_union.txt`。
- 本轮补充排除（0 命中）：MD5/SHA1/SHA256 × 8 明文 × 6 切片 = 144 变体（`recon_md5_token.py`）；DLL 内 2,583 个「8 字节 GBK 四汉字」密钥 × DES 双方向（`recon_gbkkey.py`）。
- 前序结论作废 3 项：① `c_DefDESKey` 是数组本体非指针（0xfecff5c1c7cad2ce 小端即该 8 字节）；② GWPBase64 那 16 字节确为编译期常量（已二次调用验证），但 1,800 组合仍 0 命中；③ BaseBizModule 0x1BB24C0 处同形 8 字节在代码中 0 引用，非密钥。见 `_recon/defdeskey.txt`。
- 引擎定位：`Construction\16\Core\GNDBEngine64.dll`（5,968,480 B）——用 **UTF-16LE** 字面量才扫到（此前只搜 GBK/ASCII 才一直漏）。其对 GLDCrypt 只导入 5 符号：tripleDESEncryptStream / DES / DESEncrypt / SHA1HashStream / getMD5；真实调用 4 处，密钥分别为常量「刘洪张熊」(c1f5bae9d5c5d0dc) 与运行时 QString 拷贝，均与 token 无关。证据 `recon_gndb.py`/`recon_gndb_crypt.py`/`recon_des_range.py`。
- 工具经验：capstone `md.disasm()` 遇首个非法字节即整体停止，必须 `md.skipdata=True`（否则 5MB .text 只扫开头）；skipdata 的 `.byte` 伪指令 id==0 且无 operands，需 `continue`。
- 唯一明文可读结构：`人材机分组数据.dat`（6,506 B）格式已解 = `组名(GBK) | i32 成员数 | N×(成员编码, 材料全名)`，成员用 `C000xx`/`GQPBxx`，与 token 无对照。
- **阻塞（本轮定性为硬阻塞）**：静态逆向已到信息上限——子目 token 缺少任何已知明文锚点（明文在本机不存在），无锚点则任何算法假设都无法验证，继续穷举密钥收益为零。
- 下一动作（须用户选择）：① 动态抓取：GCCP 加载 2017 册时在 GNDBEngine64 的 DESEncrypt/记录解析处下断或读内存，一次性导出 token→(名称,用量)；② 换数据源：让用户手动导出一次 2017 消耗量 Excel/GBQ 作为样例反推字段；③ 接受现状（2017 仅编号名称+基价三费+台班单价，消耗量以 2004–2006 跨版参照并标注）。
- `quota_consum_2017` 保持空表，未回灌。
- 证据文档：`docs/reference/各年度数据完整性评估.md` §11.9（本轮权威落点）。
- 门禁：本轮未改测试/产品代码/数据库，未重跑 `scripts/test.ps1`；上一轮门禁堵点（basetemp `WinError 183`、`export_pack.py:519` `WinError 145`）仍未修，仍需单独立项。
## 12-01 token 逆向第二轮（侦察中，未改库未提交）

- 路线：用户拍板搁置 GCCP GUI 导出（路线2），继续静态/动态逆向 token 变换。解释器 `.venv` 3.12.15。
- 本轮新证据：
  - 64 位非加密哈希字典攻击 0 命中（CRC64 ECMA/ISO、FNV1a64、Murmur64A、xxHash64；code/name/pad/拼接 × LE/BE）：`tools/engine/recon_token_hash.py`，`_recon/token_hash.txt`。
  - 人材机数据.dat 记录头串是单位词不是材料名；记录体重建映射后子目覆盖率 房建13.7/市政11.8/安装11.1/文物23.7%：`tools/engine/recon_dat_body_map.py`，`_recon/dat_body_coverage.txt`。
  - 未解 token `zDWNtjD+7bc=` 全盘检索：仅在各册子目数据.dat/.datEx，主数据/GCCP 安装/ProgramData/Roaming 均 0 命中。
  - 新线索 `GWPBase64.dll`（CryptoPP，28 导出）：`encryptParam/decryptParam`、`getTextToDesEncryptedText`、AES 串加解密、`initGlobalKeyValues/initGlobalQ4KeyValues`（运行时派生全局密钥，解释了静态键穷举 0 命中）：`tools/engine/recon_gwpbase64.py`，`_recon/gwpbase64.txt`。
- 已排除：DES/3DES/TEA/XTEA、MD5/SHA 截断、CRC32/64、XOR、FNV/Murmur/xxHash、GLDCrypt 直调默认键、GSP 容器多算法多密钥（详见评估文档 §11.8）。
- 阻塞：token 明文侧未知（派生 ID 还是加密编号未定）；GWPBase64 的 QString/QIODevice ABI 需 Qt 运行时在场，ctypes 直调可行性未验；密钥派生链（注册表/狗/配置）未定位。
- 下一动作：① 枚举 GWPBase64 导入表与依赖 Qt DLL；试 ctypes 调 `initGlobalKeyValues` 后用锚点对照 DES/AES/decryptParam；② 若静态不通，动态挂接 GCCP 加载册子时 hook 导出抓明文↔token 对；③ 未破解 GSP 容器前不回灌数据库，`quota_consum_2017` 保持空表。
- 证据文档：`docs/reference/各年度数据完整性评估.md` §11.8。
- 门禁（本轮未过，环境问题，非产品断言失败）：`.venv` 3.12.15，`test.ps1 -Tier core` → 28 failed / 531 passed / 374 errors，exit 1；`-Tier fast` → 5 failed / 62 passed / 5 errors。失败两类均为 Windows 临时目录清理：① pytest basetemp 预建后 `rm_rf` 未删净 → `FileExistsError WinError 183`（setup）；② `export_pack.py:519` `TemporaryDirectory` 退出清理 `WinError 145 目录不是空的`。未见断言类失败。`_tmp` 累计 1,778 条目、`out/qa` 119 个旧 basetemp；未发现杀软进程。tests/ 与 conftest.py 经 `git diff` 干净，本轮未改测试/产品代码/数据库。该门禁堵点需单独立项排查（临时目录清理句柄/杀软/长路径），不在本逆向计划内。

## 12-01 T-20261201-001 2017 定额名称来源修正（完成，待提交）

- 问题：`app/service.py` health note 仍写「名称取自同页 OCR」；`quota_2017_full.来源` 14,313 行全带「OCR名称」。
- 只读复算：总行 14,313；书↔库+同号+同名且长度 ≥4 = **14,212**；不卡长度 = 14,213，差 1 行为房建 5-447「天沟板」（3 字）；无同编号 101、同号异名 0。
- 根因：`build_2017_full.py` 组装时写死来源；后续 `ocr_line`/`std17`/`import_glodon_2017` 只改名称不改来源；health note 硬编码。
- 修复：新增 `tools/engine/quota_2017_source.py`（唯一判定实现）+ `recompute_2017_source.py`（备份/分布/幂等）；`import_glodon_2017.py` 覆盖名称后刷新来源；`service.health()` 增加 `full_name_from_glodon` 并由同源函数生成 note。
- 数据：改前备份 `out/qa/backup_sjms_quota_pre_2017source_20261201_112333.sqlite`（162.7 MB）；改后 广联达 14,212 / OCR 101；重跑 `changed=0`。
- 环境堵点：`.venv` SQLite 3.53.1 在本机只读连接无法落临时文件，大 `GROUP BY` 报 `unable to open database file`；已在 `service.health()` 与 `info_price._con()` 加 `PRAGMA temp_store=MEMORY`，PATH 3.13.7 无此问题；其他只读大分组仍可能中招，建议单独立任务统一收口。
- 门禁：`scripts/test.ps1 -Tier core` → `931 passed, 2 skipped, 30 deselected, 2 warnings in 199.19s`，`TESTS=PASS`，basetemp `out/qa/pytest_full_20261201_112807`。
- 证据：`docs/superpowers/specs/2026-12-01-2017名称来源口径-design.md`、`docs/superpowers/plans/2026-12-01-2017名称来源修正.md`、`.superpowers/memory/2026-12-01-T-20261201-001-名称来源修正.md`、`tests/test_quota_2017_name_source.py`（5 passed）。
- 下一动作：逐文件提交；用户决定是否统一收口只读连接 temp_store，以及是否给 `2017三费提取报告.md` §四加「已被 §11.4 取代」指针。


## 11-30 M2 设计批准与分阶段实施计划（完成，待用户审阅）

- 用户裁决：M2 固定 `jx-2013-2004 + 建筑工程`，不扩展支持 2017；合盛路 `2013+2017` 仅作审核原型，另找黄金样本；批准 M2 设计进入独立实施计划编制。M2 规格状态已同步为“批准进入计划编制”，当前 SHA-256 `5607681c71a4c1d715e38a6281a5212803a63bf53286f98c35edd45b2f66d39e`。
- 总计划：`docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`，408 行、M2-0～M2-8 共 9 阶段、17 个规格章节映射、19 项 DoD 映射；SHA-256 `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100`。
- 阶段 1 详细计划：`docs/superpowers/plans/2026-11-30-M2-阶段1-精确数量与Schema实施计划.md`，1932 行、22 个 TDD 任务、27 个 Python 片段；SHA-256 `870b0140284cbe67323812d427db419c6d0ffac2cf450d0d6f1d1b32a4560970`。
- 机械核验：22 个任务字段完整，`MISSING_FIELDS=[]`；27 个 Python 片段 AST 全通过；无 TBD/TODO/FIXME；总计划阶段/规格/DoD 计数为 9/17/19；定向 `git diff --check` 退出 0。
- 边界：只新增两份计划并更新 M2 规格批准状态；未写 M2 产品代码、未改数据库、未提交/推送。M0/M1/A0 外部前置仍 BLOCKED，用户审阅并批准计划前不执行 M2-1。
- M2-0.1 环境风险：首次 full 在 1200 秒上限被停止，最后测试目录为 `test_material_uses_quota_units0`；该单例新鲜复跑 `1 passed in 36.00s`。第二次 full 在 1800 秒上限被停止，最后目录为 `test_impact_reason_code_enum0`，超时前持续创建测试目录。两次均无 PASS/FAIL，M2-0.1 判 `BLOCKED/UNVERIFIED`，证据 `out/qa/m2_0_1_baseline.md`。
- M2-0 核查进展：M2-0.2 判 M0 `BLOCKED`（Task 5 缺最终绿色/复审，Task 6 未构建新包，当前旧包按新合同失败 12 项）；M2-0.4 判 A0 `BLOCKED`（NAS 未登录、复核人 0/4 字段、合同 0/7、M2 实现 0/11）。M2-0.3 本地搜索发现真实带价候选 `19#楼室外钢梯建筑工程.GBQ4` + 带价 `预算书1.xls`，但复核人/签字与计税价差口径未冻结，黄金验收仍阻塞。M2-0.6 已签署 `BLOCKED` 并通过复审。HEAD 已由并行会话推进到 `c52bd3c`；当前 HEAD 的 M2 探针仍 0/11，后续 full/包合同证据必须按新 HEAD 重取。
- M0 Task 5 当前 HEAD 重跑（2026-12-02）：`51 passed, 1 warning in 17.83s`，退出 0；basetemp `out/qa/pytest_m0_release_task5_current`；日志 `out/qa/m0_release_task5.log`；回执 `.superpowers/sdd/2026-11-29-M0-发布包收口/task-5-report-current.md`。独立复审指出漏记接续卡，已补记；真实包内验收仍待 Task 6。旧包已备份到 `out/qa/release_backup_20261202_153344_pre_task6_current`。

## 11-30 A0-3 开工前置核查（完成，A0=BLOCKED，未提交）

- 范围：只读核对 M2 契约、NAS 认证状态、复核人与合同口径，运行 A0-2 盘点器和当前 full；只改本接续卡、指定核查文档和任务报告，`out/qa/` 保存 QA 证据。未改产品代码、数据库、Git 配置，未登录 NAS、未猜路径、未派发子代理、未提交/推送。
- M2：`tools/model/project_repository.py` 不存在；样本无 `project.revision/schema_version/profession/contract_type`、`pricing_run`、精确数量列和 `boq_subitem.line_no`；未找到写入口 allowlist，旧直接写库入口仍存在。12 项核心检查全部 false，`M2_CORE_PRESENT=False`。M2 规格第 3 行仍标草案待用户批准。
- 样本边界：旧库 `caliber="2013清单+2017定额"`，不是 M2 固定的 `jx-2013-2004`；不得直接当 M2 黄金样本。
- NAS：`unc auth status --format json` 退出 0，`authenticated=false`、`message=未登录`；未执行 NAS 业务命令。
- 本地盘点：`out/projects/real/白改黑-合盛路` 共 47 文件/4,067,958 字节，`src=0`；独立复验 47/47 哈希与字节一致。该目录不是 NAS 完整资料包；材料价差 PDF 被关键词误归“图纸”，不能据此判定资料齐备。
- 复核人：姓名/角色代号、可参与时间、签字方式均缺失；只有通用角色要求。
- 合同口径：合同类型、计价方式、税口径、下浮、风险幅度、调价公式、争议处理 7 项均缺条款位置和确认人。旧库 `tax_method/tax_basis/tax_confirmed_by` 不构成合同条款证据。
- full：`.venv/Scripts/python.exe` 3.12.15，命令 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1 -Tier full`，退出 0；`948 passed, 2 skipped, 2 warnings in 459.02s`，`TESTS=PASS`，basetemp `out/qa/pytest_full_20261130_134104`。
- 证据：`docs/superpowers/plans/2026-11-30-审核开工前置核查.md`；`out/qa/a0_3_{m2_contract_probe,legacy_db_schema,unc_auth_status.json,local_inventory_manifest.json,inventory_files,inventory_verify,inventory_test,full_gate,full_gate_capture,full_gate_summary.json}`；完整回执 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-3-report.md`。
- 阶段复盘：目标是形成 A0 前置核查记录；实际完成五项契约核对、认证检查、人员/合同登记、本地盘点和 full；未完成 M2 批准与实现、NAS 完整包、复核人、合同口径和签署。指标前为前置仅有文档要求，核查后 M2 0/12、NAS 未登录、src 0、复核人 0 项、合同 0/7。口径无变化，未补默认值。**A0=BLOCKED，不得进入 A1。**
- 下一动作：由用户/责任方补齐 M2 批准与实现、NAS 授权及完整资料包、复核人、合同条款与确认人；齐备后重跑对齐/盘点/full 并重新签署 A0。

## 11-30 A0-3 修复轮 1：补齐入库只读探针（完成，A0 仍 BLOCKED，未提交）

- 范围：仅新增 `tools/qa/a0_3_precheck_probes.py`、`tests/test_a0_3_precheck_probes.py`，更新核查文档、本接续卡和 A0-3 报告，并生成 `out/qa/a0_3_fix1_*` 证据；未改产品代码、数据库、Git 配置，未提交/推送、未派发子代理。
- TDD：先红为测试收集 `ImportError`（探针不存在，退出 2）；实现后首轮 `4 failed, 1 passed`，根因是测试把哈希不匹配误计为 verified、report 计数条件错误、M2 缺样本库被当成探针错误及 Windows 路径断言；逐项修正后定向 `5 passed in 0.07s`，退出 0，basetemp `out/qa/a0_3_fix1_final4`。
- 四探针：`m2` 的 11 项 checks 全 false、`m2_core_present=false`；`schema` 为 `user_version=0`、22 张表、`repository_table_present=false`；`inventory` 为 47 文件/4,067,958 字节、`mismatches=[]`、verify=true；`report` 定稿复跑 required/nine_part 均空、inventory/full verify=true、`progress_a0_blocked=true`、`report_verify=true`；四条命令均退出 0。
- 口径纠正：旧 `HAS_REPOSITORY_TABLE=True` 与旧表清单矛盾，已由显式 `repository_table_present=false` 取代，旧字段不再引用。首次 report 探针对千分位字节数误报不一致，修正为数字规范化并用测试覆盖；未改 manifest 或样本。
- 证据：`out/qa/a0_3_fix1_{m2,schema,inventory,report}.log`、`out/qa/a0_3_fix1_tests_final4.log`；完整追加回执见 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-3-report.md` §13。
- 阶段复盘：目标是把仅存在于忽略日志的核查逻辑变成可复现脚本；实际完成四子命令、五个定向测试、四探针复跑和文档命令回填；指标从无入库生成器变为 5 条自动化测试 + 四条退出 0 的可复现命令；未完成项仍是 M2 批准/实现、NAS 完整包、复核人和合同口径；阻塞未新增也未解除，**A0=BLOCKED，不得进入 A1**。

## 11-30 A0-3 修复轮 2：限制 inventory 路径边界（完成，A0 仍 BLOCKED，未提交）

- 范围：仅修改 `tools/qa/a0_3_precheck_probes.py`、`tests/test_a0_3_precheck_probes.py`，更新核查文档、本接续卡和 A0-3 报告，并生成 `out/qa/a0_3_fix2_*` 证据；未改产品代码、数据库、manifest、样本、Git 配置，未提交/推送、未派发子代理。
- 根因：旧 inventory 探针直接拼接 `root / relative`，绝对路径和 `..` 可验证根外文件；只要哈希匹配即计入 verified。
- 修复：根路径只解析一次；先拒绝绝对路径和 `..`，再解析候选项并检查 `is_relative_to(root_resolved)`；越界记 `path_outside_root` 且不读文件、不取 stat、不哈希，存在 mismatch 时 verify 必为 false。
- TDD：RED 退出 1，`2 failed, 5 passed in 0.15s`（两条均实际 verified=1）；GREEN 退出 0，`7 passed in 0.08s`，basetemp `out/qa/audit_a0_3_fix2_green`；两条新测试均断言 `_sha256` 零调用。full 后新鲜复跑 `7 passed in 0.12s`，basetemp `out/qa/audit_a0_3_fix2_final`。
- 合法清单：47 文件/4,067,958 字节，`mismatches=[]`、`inventory_verify=true`，退出 0；manifest SHA-256 仍为 `08a8f7a3fc0016f6dd40779d9c9717c28b4b7b42fe35c041419dcd03bee2b0c7`。
- 越界 CLI 探针：绝对路径与 `../a0_3_fix2_outside.bin` 两条真实根外文件均记 `path_outside_root`，verified 文件/字节均为 0，verify=false，退出 0。
- 定稿代码 SHA-256：探针 `c97b13ddd2b491249bcf405b6babdf516d32f342385f1f0bed2e7e323e882044`；测试 `ab16edf5c1e0158dfcd62a9c9d8a0a01c721e8f354e2ab866b22efe26b6448fb`；源计划哈希不变。
- full：`.venv/Scripts/python.exe` 3.12.15，命令 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1 -Tier full`，退出 0；`955 passed, 2 skipped, 2 warnings in 401.57s`、`SECONDS=402`、`TESTS=PASS`，basetemp `out/qa/pytest_full_20261130_145939`。当前比旧 948 多 7，本轮新增 2；其余 5 与范围外 onboarding 文件当前 5 条数量一致但缺旧节点清单，不逐节点归因。
- 证据：`out/qa/a0_3_fix2_{red,green,inventory}.log`；完整追加回执见 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-3-report.md` §14。
- 阶段复盘：目标是封堵 QA 探针越界读取；实际完成两条先红回归、最小包含性修复、7 条定向绿测和 47 文件合法清单复验；指标从根外文件可计 verified 变为绝对/父穿越均零 verified、零哈希；未完成独立复审、提交及 A0 外部前置；本修复无新增阻塞，也不解除原阻塞，**A0=BLOCKED，不得进入 A1**。

## 11-30 T-20261130-004 计算服务：02 交叉复核（完成，未提交）

- 范围：按 HEAD `2e8d7d7` 交叉复核未提交的 `02-计算引擎规格.md`；只改现测到过时的字句；422/400 只登记，不改代码；未提交、未推送。
- 复核证据（`.venv/Scripts/python.exe` 3.12.15；`TEMP/TMP=D:/dsh/计价软件/_tmp`）：
  - 路由/状态：`tests/test_web_error_code_alignment.py` **2 passed**（`/price` 与 `/export` 对「明挖工程」均 400）；`tests/test_price_all_missing_2008.py` **6 passed**；`tests/test_A_rounding_caliber.py` **1 passed**。
  - 计数：`test_labor_price_series.py` 5 passed、`test_labor_price_in_total.py` 7 passed；`test_exit_code_contract.py` 5 + `test_fee_key_per_family.py` 7 + `test_error_causes.py` 9 + `test_caliber_from_gbq4_comment.py` 10 合跑 **31 passed**。
  - 现测值：`out/real/verify_labor_series_e2e.py` → 层1 A=149,435.92／M=208,638.00，统一 A=183,424.29／M=256,091.57，分系列 A=182,723.33／M=255,112.92；`out/real/probe_A_rounding_0_01.py` → 2,526.27 vs 2,526.26（差 0.01）；`out/real/scan_t09_material_coverage.py` → 166,119.97／36.54%。
- 02 修改（仅过时字句）：
  - §24.4 422/400：HEAD 已统一为 400/422 分流（`/export` `v1_workbench.py:886-894`），旧「/export 落 422」记录作废；只登记，不改代码。
  - 行号：`system_registry.py:92-95`、`v1_workbench.py:898`（`_single_caliber_alts`）、`:929`（`ALT_CALIBER_MAX`）。
  - §23.2 导出退出码：补 `p5_from_project.py:624-627`「既无组价也无清单价」exit 2，避免「只有缺 project.db／清单数 0」的过窄表述。
  - §23.10 人工价差 A 值：统一 182,425.00→183,424.29、差 298.32→700.96；`test_labor_price_in_total.py` 6→7 passed。
  - 计数：`test_error_causes.py` 8→9、`test_fee_key_per_family.py` 6→7、`test_caliber_from_gbq4_comment.py` 7→10。
- 未做：full 全量复跑、代码改动、提交/推送。下一动作：用户审阅 02 diff；若提交，按 §9.6 重跑 `git status`/`git diff --stat`。

## 11-30 江西造价资料采集首阶段（景德镇基线完成，全省全量未完成）

- 用户要求：全网系统搜集江西省 2016-11-30 至 2026-11-30 建设项目造价资料，重点景德镇市及珠山区、昌江区、浮梁县、乐平市；需总清单、原始附件归档、景德镇重点汇总和不可获取原因。
- 输入附件：`out/江西造价资料_20261130/江西造价资料_景德镇_2016-2026.zip`，实测 430,928 字节、52 条目、44 份 HTML；旧包 863 条仅保留有金额项目。
- v3 产物：`out/江西造价资料_20261130_v3/`；项目-年度 1,892、稳定项目键 1,802、公告证据 2,401、金额明细 3,664；有控制价 462、有中标价 575、双金额项目 135、仅有候选人报价 276、无公开金额 714。
- 口径修正：控制价/预算/中标价/候选人报价分列；保留无金额项目；取消“同名前12字且同金额”危险合并；冲突金额不猜；汇总增加双金额配对列；设备/服务采购剔除。
- 证据归档：2,401 份公告快照与原始 API 记录；44 份网页原件；补充省住建指标 PDF、省交通材价 PDF、景德镇/乐平财政汇总、审计整改与政府采购附件受限样例。
- 附件边界：项目原附件取得 0 份；44 份网页中 1 份列出“中标候选人公示.pdf”，匿名下载返回验证码/登录中间页，未取得原附件。
- 全省计数探针：77/77 请求成功；11 个地市 × 7 类关键词合计 574,090 次查询命中，按 rn=50 折算约 11,516 页；关键词重叠，不能当作唯一项目数。
- 独立校验：`.venv/Scripts/python.exe` 运行 `04_工作数据/verify_v3.py --sample-per-year 2 --workers 4`，退出 0；回源抽样 22/22 通过，ERROR 0、WARN 0；两份 Excel 经 office-excel 检查 issues=[]。
- 打包校验：`04_工作数据/package_v3.py` 退出 0；ZIP 19,152,128 字节、4,902 条目、CRC 无错误、逐文件 SHA-256 无不一致；压缩包 SHA-256 `a7ef8cc6dc32d4432ab1f93b4de6d849eadafda29e9d08c7c51de0391b680a20`。
- 阶段反思：`.superpowers/memory/2026-11-30-江西造价资料采集阶段反思.md`。
- 当前边界：主清单仅覆盖景德镇重点地区和一个主平台；项目原附件取得 0 份；结算/审计仅年度汇总；不得写“江西全省全量”或“控制价明细已采集”。
- 用户裁决（2026-11-30）：只交付当前景德镇基线，不启动江西全省分批补采；全省计数探针仅作为规模记录。
- 下一动作：本阶段收口；后续如用户另行要求，再就全省补采范围、预算和附件深度立项。

## 11-30 A0-1 当前测试与发布基线冻结（完成，未提交）

- 范围：按批准计划在当前 dirty `feat/import-pricing` 工作树测量，不新建 worktree；未改产品代码、数据库、Git 配置，未提交、未推送。
- Git 基线：HEAD `2e8d7d7414d8eb74190e27c0ff5345bdd86721bd`（2026-11-30 08:11:19 +0800）；A0-1 开始与当时 full 完成后均记录 **19 个状态条目（8 modified + 11 untracked）**，暂存区空；当时计划 SHA-256 为历史值 `74117f8e…ad3777`，已被后续计划编辑取代，当前有效值见 A0-1b 修复轮 1。
- 环境：`.venv/Scripts/python.exe`，Python **3.12.15** / SQLite 3.53.1 / pytest 9.2.0；fast 与 full 的 `TEMP/TMP` 均为 `D:/dsh/计价软件/_tmp`。
- fast：命令 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1 -Tier fast`，退出 0，**72 passed in 3.87s / TESTS=PASS**，basetemp `out/qa/pytest_full_20261130_103425`。
- full：同一 `-Tier full` 命令完整运行至结束，退出 0，**941 passed, 2 skipped, 2 warnings in 429.36s（脚本 SECONDS=430）/ TESTS=PASS**，basetemp `out/qa/pytest_full_20261130_103439`；失败用例 `FAILED_LINES=[]`。
- warnings：Starlette TestClient 的 `httpx` 弃用警告、`test_utf8_detected_from_env` 的 `python_multipart` PendingDeprecationWarning；均不改变退出码，本轮不修依赖。
- 证据：`out/qa/audit_a0_baseline_20261130.md`；完整回执 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-1-report.md`。本任务另仅更新本接续卡；`out/qa` 报告被 Git 忽略。
- 阶段复盘：目标是冻结当前测试与发布基线；实际完成 fast/full、解释器、basetemp、测试数、工作树归属与文件边界记录；未完成项为独立发布包验收与真实工程业务验收（不属 A0-1）；指标前为当前 full 状态未证实，指标后为 941 passed / 2 skipped / 退出 0；阻塞无；**放行 A0-1，未执行 A0-2/A0-3**。

## 11-30 A0-1b Tier 参数传递修复（完成，未提交）

- 范围：仅改 `scripts/test.ps1`、`tests/test_test_tiers.py`，并更新 A0-1 基线、本接续卡和指定报告；未改其他产品代码、数据库、Git 配置，未提交、未推送。
- 根因：原脚本使用未注册的 `-m pytest`，PowerShell 5.1 原生 exe 数组 splat 丢掉开头的 `-m` 对；`-CollectOnly` 未声明而被忽略。
- 实现：新增 `[switch]$CollectOnly`；删除全部 `-m pytest`；fast/core/full 显式调用，core 直接传 `-m 'not integration'`；收集模式追加 `--collect-only -q -o addopts=`。
- TDD：先缩到 fast 收集，旧脚本 RED 为 `1 failed in 5.31s`（实际 `72 passed in 3.43s`，没有收集输出，basetemp `out/qa/audit_a0_1b_red`）；实现后扩展三 tier，GREEN 为 `1 passed in 8.73s`（basetemp `out/qa/audit_a0_1b_green`）。
- 环境：仓库 `.venv/Scripts/python.exe`，Python 3.12.15 / SQLite 3.53.1 / pytest 9.2.0；测试通过 `venvpy.sh`，Git 通过 `gitd.sh`。
- 首轮 fast（历史）：退出 0，`72 passed in 3.24s / TESTS=PASS`，basetemp `out/qa/pytest_full_20261130_122530`，日志 `out/qa/a0_1b_fast.log`。
- 首轮 full（历史）：退出 0，`942 passed, 2 skipped, 2 warnings in 413.59s / TESTS=PASS`，合计 944，失败 0，basetemp `out/qa/pytest_full_20261130_122541`，日志 `out/qa/a0_1b_full.log`。修复前 941 passed 是 943 条旧测试集，不含后加的契约测试。
- 首轮并发检查：开工脚本 SHA-256 `b14fbab2…a465`、测试 `157e6239…a042`；完成后分别 `7bc381a3…0906`、`bab4b69e…d96`。编辑前与 full 后复核均无意外目标文件变化。
- 首轮证据：`out/qa/audit_a0_baseline_20261130.md` §9；完整报告 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-1b-report.md` §1–8。
- 首轮阶段复盘：目标为修复 Tier 传参；实际完成 RED→GREEN 与 fast/full；指标从 full 941 passed/943 条变为 942 passed + 2 skipped/944 条；未完成提交、core 全量执行、release/真实工程验收；当时阻塞无。独立复审后进入修复轮 1。
- 首轮 Concerns：dirty worktree；2 条第三方弃用 warning 未修；契约按当时计划断言 full 为 9xx，达到 1000 条时需更新。该计数问题已在修复轮 1 解决。

## 11-30 A0-1b 修复轮 1：独立复审四项问题收口（完成，未提交）

- 范围：只改 `tests/test_test_tiers.py`、A0-1 基线、本接续卡和指定报告；**未改 `scripts/test.ps1`**，未改数据库、Git 配置，未提交、未推送。
- 当前计划 SHA-256：`23bd1f0b4e934808efa663cea26772856da88b089571b05cde1e8da355a1f839`；首轮旧值 `74117f8e…ad3777` 已标为历史。
- 三项 Important：三 tier 改为逐 tier `timeout=60` 且返回码/输出断言通过后才启动下一 tier；core 新增 `tests/test_test_tiers.py::test_markers_registered` 正向断言，防止回退 fast 假通过；当前声明统一使用新计划哈希。
- Minor：full 收集数从固定 `9\d{2}` 改为解析 `(\d+) tests collected` 后断言 `>= 900`，1000+ 不再误红。
- 定向契约：`.venv/Scripts/python.exe`（经 `venvpy.sh`）运行 `-m pytest -o addopts= -q tests/test_test_tiers.py::test_collect_only_tier_contract --basetemp=out/qa/audit_a0_1b_fix1_contract`，退出 0，`1 passed in 10.47s`。
- 控制流探针（同解释器、不落盘）：fast 回归只调用 `['fast']`；core 回退 fast 只调用 `['fast', 'core']` 后断言失败；fast 超时只调用 `['fast']`；模拟 full 1000 条收集通过；四项均 `PASS`。
- 当前 fast：退出 0，`72 passed in 3.80s / TESTS=PASS`，basetemp `out/qa/pytest_full_20261130_124943`。
- 当前 full：退出 0，`943 passed, 2 skipped, 2 warnings in 445.79s / TESTS=PASS`，合计 945，失败 0，basetemp `out/qa/pytest_full_20261130_124958`。比首轮增加的 1 条来自开工前已存在、范围外的 `tests/test_onboarding_caliber_notes.py`，本任务未改该文件。
- 并发 guard：`tools/web/app.py` 编辑前/测试编辑后/full 后/证据文档完成后均为 `d3e4d3698f2b261e9b0f0ec0f1591a38ba35fc33acb9ff0e0003562cb1162c03`；`tests/test_onboarding_caliber_notes.py` 均为 `250d9f7663390a03f1d6900675215d68292cebdd7a713fdf88810dd4ff40a28b`，mtime/大小也未变。测试文件新 SHA-256 `0cd9d43f4e9aa87f67444e2f637a7cbd06ef1ee030f45eabff057b8250f4f710`。
- 证据：`out/qa/audit_a0_baseline_20261130.md` §10；完整报告 `.superpowers/sdd/2026-11-30-工程结算审核落地执行计划/task-A0-1b-report.md` §9。
- 阶段复盘：目标为收口四项复审问题；实际完成顺序超时、core 正向、full 阈值和哈希纠偏，定向/fast/full 均退出 0；指标从无界三 tier 调用变为逐 tier 60 秒上限、core 从仅排除变为排除 + 正向、full 从 9xx 固定匹配变为 `>= 900`；未完成独立复审、提交、core 全量、release/真实工程验收；阻塞无；放行本修复轮交独立复审，A0-2/A0-3 仍由控制方决定。
- Concerns：dirty worktree；2 条第三方弃用 warning 未修。

## 11-30 结算审核落地前反思与能力盘点（只读调研，未实施）

- 用户要求：先反思从零到现在的困难、堵点、想象与落地差距、与用户想法不一致之处，并写入项目记忆和相关技能；再设计完整工程结算审核工作流。当前处于需求澄清前，不写产品代码、不提交、不推送。
- 反思产物：`.superpowers/memory/2026-11-30-反思与结算审核落地.md`。承接 11-29 反思，固化“阶段结束/每连续5工作日反思、五栏目、无证据不评价、项目记忆与技能双落点、技能先基线测试”等纪律。
- 审核设计产物：`docs/superpowers/specs/2026-11-30-工程结算审核工作流-design.md`。用户已逐节认可业务主线、数据架构、计算规则、页面与验收；文档 517 行/20 个 H2，无 TBD/TODO/FIXME，定向 `git diff --check` 退出 0，SHA-256 `73f510331e1ffebd1096c91edd5b9e9c8b0ede69b3a5141f8d850e1cf77d3b86`。用户随后明确“继续整体提升优化”，视为批准进入实施计划编制；未提交。
- 审核实施计划：`docs/superpowers/plans/2026-11-30-工程结算审核落地执行计划.md`。共 26 个任务、6 个阶段；任务完整性检查 `MISSING_TASKS=[] / EXTRA_TASKS=[]`，无占位符，定向 `git diff --check` 退出 0。编制完成时 SHA-256 为历史值 `74117f8e56136f69c158008e2e0e90924e6098226e32bfa00fa0b341a3ad3777`；当前有效值 `23bd1f0b4e934808efa663cea26772856da88b089571b05cde1e8da355a1f839` 见修复轮 1。计划按任务门禁执行，A0 未放行前不写产品代码。
- 当前证据基线：HEAD `2e8d7d7`（2026-11-30 08:11:19 +0800）；工作树 16 个状态条目；`.venv` Python 3.12.15 / SQLite 3.53.1；核心依赖导入通过。
- 测试新证：`pytest --collect-only -q -o addopts= tests` 退出 0，`943 tests collected in 1.45s`；`scripts/test.ps1 -Tier fast` 输出 `72 passed in 3.88s / TESTS=PASS`（basetemp `out/qa/pytest_full_20261130_094145`）；审核定向回归输出 `7 passed in 1.97s`（basetemp `out/qa/pytest_audit_review_20261130_summary`）。
- 全量状态更正：`out/qa/full_gate_20261129.log` 的 `816 passed, 2 skipped` 是旧测试集绿；更晚复核为 `2 failed, 899 passed, 2 skipped`，后续有修复记录但本轮未重跑 full。当前 943 条测试集的 full 状态未证实，不得写“全量通过”。
- 能力盘点：现有系统主要是“清单导入/组价 + 送审审定金额对比 + 审核报告产物 + 分散留痕”。设计变更、洽商、签证没有独立业务模型；材料调价缺合同规则、主材/其他信息价分类、认价与审批；审核复核缺岗位流转、退回补正、意见采纳和定案门禁。
- 已核验风险：`tools/engine/audit_diff.py:27-33` 仍按 `base/unit_factor*qty` 重算，与正式计价数量口径存在冲突风险；`app/modules_api.py:640-715` 调价落地信任客户端行数据且撤销直接删除日志；`tools/web/v1_workbench.py:418-429` 编辑不写审核日志；`tools/web/app.py:1985-1997` 报告文件当清单导入只有 WARN。
- 真实验收边界：未找到“真实工程 + 造价员签字认可 + 非开发用户独立走完”同时成立的证据；历史真实样本对账、报告产物和测试自洽不能替代业务验收。
- 同类项目调研：OpenConstructionERP（AGPL-3.0，活跃）借分层 BOQ/校验/数量关联，不复制代码；DDC CWICR（代码 Apache-2.0，数据 CC BY-NC 4.0 + 商业许可）借技术定额与区域价格分离，不商用其数据；IfcOpenShell（LGPL-3.0，活跃）借 IFC 数量/模型差异思路，未获许可前不集成。本仓库根目录未找到已跟踪 LICENSE，`pyproject.toml` 未声明许可证，复制代码/数据前必须先裁决。
- 技能验证：现有 `superpowers-project-workflow` 已覆盖主要纪律；三组基线场景与三组新增差异场景均通过。按 writing-skills 的“控制组无失败不得为改而改”原则，本轮不修改技能文件，只把验证结果与新增项目事实写入记忆。
- 下一动作：向用户澄清结算审核角色/立场、首个真实项目、优先级是否从 v2 提前、合同与调价口径、资料范围、交付模板、验收人与争议处理；答复后先做方案比较与分节设计，用户批准后才写设计文档和实施计划。

## 11-28 完成度评估与路线图草案（只读评估，未实施）

- 证据基线：HEAD `b56092e`；相对发布清单 `ff86ca4` 已前进 181 个提交。评估开始时工作树 6 个已修改文件、12 个未跟踪条目；本轮新增路线图文档，未改产品代码、未提交。
- 本轮新证：`.venv\Scripts\python.exe`（Python 3.12.15）跑 `scripts/test.ps1 -Tier fast` → `72 passed in 15.28s / TESTS=PASS`，basetemp `out/qa/pytest_full_20261128_071527`。
- 全量门禁：首次 `scripts/test.ps1 -Tier full` 运行 600 秒后被超时停止（basetemp `out/qa/pytest_full_20261128_071129`），未取得结论；按 1800 秒上限重跑（basetemp `out/qa/pytest_full_20261128_072147`）推进到约 52% 后被超时停止，仍未取得 PASS/FAIL。
- 发布门禁：`release/release_selftest.py` 运行 600 秒后被超时停止，未取得 PASS/FAIL 结论；现有 `release/PACKAGE_MANIFEST.json` 仍是 2026-11-19 的 dirty 快照，缺当前 v1 编制台与数据底座。
- M0 超时定位（只读计时，未改产品代码）：当前收集 816 tests / 129 files，integration 30、slow 2、其余 784；`test_export_creates_file` 单例 323.82 秒，pipeline 单例 365.66 秒。对 `export_pack` 的 cProfile 实测总耗时 385.479 秒，其中 `plans_for/load_base` 累计 280.529 秒、`quota_suggest` 103.100 秒，工作簿保存仅 0.244 秒；52% 附近被疑似的导入用例单例 5.21 秒、整文件 28.38 秒。证据支持“全量重导出链累计超过 1800 秒”，不支持“卡死在某个导入用例”；release 内部各阶段尚未逐段计时，仍不得宣称 release 通过。
- 关键发现：v1 主路径可演示但只覆盖“导入→套法→组价→导出”；`project.json` 与旧 `project.db` 分裂，旧 app 的清单 CRUD/人材机/措施/审核未统一接入。审核对比 `audit_diff._amount` 仍按 `base/unit_factor*qty` 且忽略子目含量；探针输出 `0.20`，正式计价同输入为 `200.00`。
- 数据/业务：历史 M1 命中 667/1261（52.9%），L2 可判 0/20；换算源仍阻塞。最新 UI 证据 26/26 仅覆盖 5 条清单的单一导出样本；仓库内没有“真实工程 + 造价员认可 + 非开发用户独立走完”三项同时成立的证据。
- 推荐路线：先做“江西 2013 清单 + 房建 2004 定额 + 本地 Web + xls/xlsx 导出件”的单场景纵向打穿；M0 基线收口 → M1 真实工程锚 → M2 统一状态与编制闭环 → M3 三份真实工程试点 → M4 可交付发布；文件格式、预算结算审核、AI 在核心闭环稳定后分段扩。
- 评估产物：`docs/superpowers/plans/2026-11-28-真实落地评估与路线图.md`（含五项能力评分、B1–B6 阻断、A/B/C 路线比较、M0–M7 工程节点、验收门、工作量与止损条件）。
- 下一动作：等用户确认路线后，先写正式设计 spec，再按 writing-plans 拆执行计划；未批准前不写产品代码。

### 11-28 M2 设计草案（待审阅，未实施）

- 用户已说“继续推进”，按推荐路线 A 起草 M2 正式设计；未进入 writing-plans，未写产品代码，未提交。
- 设计产物：`docs/superpowers/specs/2026-11-28-单场景编制闭环-design.md`（749 行；第十轮独立终审问题已修订，待再次独立复审，尚未交用户批准）。
- 关键决策：`project.db` schema v2 为唯一权威存储；`project.json` 仅旧迁移输入/只读投影；新增 Project Repository 作为唯一写入口。
- 数量口径：`content` 为权威含量，`QuotaItem.qty = content × bill.qty`；禁止在审核/报表/CLI 再次除 `unit_factor`；同号重复定额按 `line_no` 保序。
- 迁移边界：旧 `boq_subitem UNIQUE(item_id, quota_code)` 必须重建为 `(item_id,line_no)`；JSON/DB 同工程冲突不自动覆盖；迁移前备份、迁移报告、失败回滚。
- 证据：`git diff --check -- docs/superpowers/specs/2026-11-28-单场景编制闭环-design.md` 退出 0；占位符扫描仅命中 API 路径省略号，无 TBD/TODO 占位。
- 独立只读审查：已完成并核验主要证据；草案初版因“无逐行计价快照、措施/换算/其他项目未进正式输入、JSON 层级与绝对 qty 不可无损迁移、旧写入口清单不全”被判不应直接批准。
- 已修订：固定 M2 为 `jx-2013-2004` 房建；新增单位/分部实体、精确有理数含量、`PricingInput`/`PriceResultV2`、不可变 `pricing_run` 快照、报表只读运行结果、全量旧写入口清单和严格缺源门禁。
- 第二轮复审：仍判 P0，指出精确数量/舍入链、外部数据快照、跨 revision 审核配对、旧写入口全集、旧表 UNIQUE/层级/换算/源价映射、缺源枚举与历史导出门禁未闭合；主要证据已核验。
- 二次修订：新增 `ExactQuantity` 全链路与唯一舍入顺序、`data_snapshot_json/data_hash`、人材机逐行 schema、跨 revision occurrence 配对、全量旧写入口与静态 allowlist、仅 `jx-2013-2004 + 建筑工程`、composed/quota 同义、2013 试算水印、两个 UNIQUE 重建、单位归属/换算歧义/源价映射、缺源四态、run 不可变触发器、迁移冲突/幂等和反向用例。
- 设计产物：`docs/superpowers/specs/2026-11-28-单场景编制闭环-design.md`（第六轮终审修订后 720 行；草案，待独立复审，尚未交用户批准）；路线图 M2 已同步收窄。
- 机械检查：17 个完整章节、13.1–13.6 编号连续；第四轮关键契约扫描无缺失；本任务三份文档 `git diff --check` 退出 0；无 TBD/TODO/FIXME 占位。
- 第三轮独立终审：判“不通过”，核验指出 3 个 P0（UUIDv5 同名兄弟碰撞、迁移先覆盖目标、content/qty API 二义性）和 6 个 P1（result_hash、审核恒等式/API、data_hash 时间戳、pricing_cli 旁路、措施/其他项目/费用迁移、黄金工程净差抵消）。
- 第三轮修订：层级 ID 种子加入父稳定 ID 与同级序号，全部旧 unit_project 保留且缺归属清单进入隔离单位；迁移改目标预盘点→同卷暂存→校验→不可覆盖原子切换；API 严格 content/quota_qty 互斥并校验单位基准；新增 result_hash/engine_hash/确定性复算；审核按稳定 ID/来源/精确签名配对并按四类无重叠贡献闭合；读取时间移出数据哈希；pricing_cli 纳入写入口；旧措施/其他项目/费用只留源值或归档、缺源不补价；黄金工程全部行逐行绝对差验收并出机器报告。
- 第四轮独立终审：仍判 FAIL，但无证据充分的必然 P0；指出 6 个 P1：换算形成双数量权威、电子标书绕过运行、非子目重复候选强配、迁移五桶不可判定、逐资源舍入无权威、REPLACE 绕过不可变触发器。代码证据已逐项核验。
- 第四轮修订：M2 换算只改资源单价、含量仅子目 API 可写；p5_from_project/export-xml 强制绑定 pricing_run；source_identity 唯一且所有审核类别统一歧义规则；迁移改四互斥桶加正交标志；资源金额保存精确有理数、类别汇总后 q2 并显示调整；pricing_run 增加同主键 BEFORE INSERT 防护。
- SQLite 探针：`.venv/Scripts/python.exe` 内存库实测无同主键 INSERT 触发器时 `INSERT OR REPLACE` 由 old 替换为 new；有触发器时 `BLOCKED:immutable` 且值仍 old。
- 第五轮独立终审：仍判 FAIL，无必然 P0；指出 5 个 P1：类别换算可能命中多条资源、来源身份未保证实体唯一、表-09总调整可能掩盖类别误差、普通 INTEGER PRIMARY KEY 删除后复用 ID、revision 未进入哈希和复算载荷。
- 第五轮修订：换算强制唯一 `target_resource_key` 并拒绝缺失/0 命中/多命中；`source_identity` 增加实体唯一约束；资源展示调整按 labor/material/machine 分开保存；六个整数实体表改为 AUTOINCREMENT 并规定迁移序列推进；business_revision 显式进入 input_hash，复算取运行行 revision，输入快照不重复保存 revision。
- SQLite ID 探针：`.venv/Scripts/python.exe` 创建普通 `id INTEGER PRIMARY KEY`，插入 id=1、删除、再插入，输出 `REUSED_ID (1, 'new')`。
- 第五轮机械检查：`.venv/Scripts/python.exe` 输出 `LINES 674 / H2 17 / REQUIRED_MISSING []`；六项关键契约扫描全部命中，13.1–13.6 编号连续，AUTOINCREMENT 表声明 6 处，无 TBD/TODO/FIXME；本任务三份文档 `git diff --check` 退出 0（仅 progress 的 LF→CRLF 提示）。规格证据 SHA-256：`93d71a098b57448d6a833cabc2cc3f9f4621d6c4ac96d9af7c071e48a622377a`。
- 第六轮独立终审：判“需修订后批准”，无必然 P0；指出 9 项 P1（零含量、未知量 Schema、措施/其他项目金额模型、税下浮公式、审核 provenance 快照、身份 NULL、外层 total/status、XML 试算标识、静态扫描范围）和 3 项 Minor（日志 ID、最新运行并列、独立用户验收协议）。
- 复核纠正：复审称同一实体可插入多条 `source_id=NULL` 不成立；`.venv/Scripts/python.exe` 探针输出 `DUPLICATE_BLOCKED ('p','bill',1,None)`。真正缺口是 `project_id/entity_kind/entity_id/source_id` 未全部 NOT NULL，`project_id=NULL` 等非法身份可重复；已按此修订，不沿用错误机制。
- 第六轮修订：普通 content 强制 >0；未知清单量用 NULL+quantity_status=unknown 保真；新增措施/其他项目方法联合与全局 calculation_order；新增 2013 税政策、进项/暂估/分包扣除和含税总价 discount 固定顺序；审核身份/来源/层级/签名冻结进快照；source_identity 四字段 NOT NULL；删除 pricing_run 外层 total/status，改用 run_seq 确定最新运行；XML/表格/PDF/manifest 增加机器可断言试算标识；静态扫描区分运行时与 legacy_offline_allowlist；operation_log 增加 AUTOINCREMENT；独立用户验收改为固定任务脚本、禁止开发者协助、留逐步证据和签字。
- 第六轮机械检查：`.venv/Scripts/python.exe` 输出 `LINES 720 / H2 17`，8.1–8.6 与 13.1–13.6 连续，AUTOINCREMENT 声明 7 处，十项新契约无缺失、无 TBD/TODO/FIXME；本任务三份文档 `git diff --check` 退出 0。规格证据 SHA-256：`84b96b74367ac155bb34072e95e8290c5616becce898b03f3f1917119d24ec22`。
- 第七轮独立终审：判 FAIL，提出 2 项 P0（pricing_run 另一唯一键可被 REPLACE 删除、present 叶子可标不贡献形成漏价）及 6 项 P1、2 项 Minor；另指出措施层级、税基/调整去重、历史引擎制品、XML 4000 字符边界和 manifest 产物哈希等缺口。
- 第七轮 P0 复现：`.venv/Scripts/python.exe`（Python 3.12.15 / SQLite 3.53.1）内存库中，无触发器时不同 ID 同 run_seq 的 `INSERT OR REPLACE` 输出 `UNGUARDED new_id_same_seq ALLOWED`；双唯一键 `BEFORE INSERT` 触发器输出 `GUARDED new_id_same_seq BLOCKED:pricing_run_immutable`，旧行不变，新 ID 新 run_seq 正常 INSERT 仍允许。
- 第七轮修订：同时防护 `id` 与 `(project_id,run_seq)`；贡献标志由方法/层级/状态派生；措施父子同项目同单位且无环；`total_usable` 改为完整性校验后的封闭谓词，缺失传播 NULL；新增历史引擎制品保留、税基覆盖与调整去重、正换算系数、跨工程局部 ID 禁用、XML 有界总说明和 manifest 产物哈希契约。复审中“进项来源不得与税基资源重叠”的过宽表述已收窄为允许正常含税资源抵扣、但同一来源税额不得重复扣。
- 全文自审补充：同一子目同一资源增加至多一条 active 换算（部分唯一索引），消除重复系数顺序歧义；税基新增全量覆盖谓词 `TAX_COMPONENT_OMITTED`，防止漏税后仍显示可用总价；调整唯一性改用稳定 `source_component_id`，不误拒不同资源的相同税额；清单单位必须与所属分部单位一致。SQLite 表内 `UNIQUE ... WHERE` 不是合法语法，已在规格和探针中明确改为 `CREATE UNIQUE INDEX ... WHERE`。
- 第七轮机械检查：`.venv/Scripts/python.exe` 输出 `LINES 745 / H2 17`，8.1–8.6、13.1–13.6 连续，AUTOINCREMENT 声明 7 处，关键契约无缺失、无 TBD/TODO/FIXME；规格 SHA-256 `0851056034c3f992ead234337e3e7ba11c0fd7533be25ed9748a25a22fe87b4f`。
- 第七轮最终 SQLite 断言探针：`.venv/Scripts/python.exe` 内存库输出 `ASSERTIONS=PASS`；重复 INSERT、UPDATE、DELETE、同 ID REPLACE、不同 ID 同 run_seq REPLACE 均被阻断，旧行 `('old','p',1,'old-result','old-hash')` 不变；不同 ID 新 run_seq 允许；重复 active 换算被部分唯一索引阻断，inactive 历史和其他资源允许。本任务三份文档 `git diff --check` 退出 0（仅 progress 的 LF→CRLF 提示）。
- 第八轮独立终审：判 FAIL，提出 4 项 P1（税调整缺持久化表/API、简易计税仍可抵扣进项、费率基数可重叠父子节点、同工程删除后同名同签名可伪配）及 2 项 P2（贡献字段 NULL 绕过联合 CHECK、UUIDv5 层级 ID 删除后复用）；逐项反例与代码/政策证据已核验，不按复审结论盲改。
- 政策依据：国家税务总局海南省税务局公开答复明确“用于简易计税方法项目的进项税额不得从销项税额中抵扣”，来源 `https://hainan.chinatax.gov.cn/gzcy_2_4/02156988.html`；规格固定简易计税 `input_tax=0`，正数进项返回 `INPUT_TAX_NOT_DEDUCTIBLE`。现有 `tools/engine/tax_policy.py` 的原型对一般/简易均减进项，属于设计已识别、待批准后修正的产品代码，不在本轮擅改。
- 第八轮修订：新增 `tax_adjustment` 正式表、项目级来源组成唯一约束、复合外键及费用/税调整 API；三类金额输入贡献字段改 `NOT NULL`；每项目 tax/discount 部分唯一索引；新增 `id_allocator` 并把新层级分配号纳入 UUIDv5，改名/父级/序号编辑不重算稳定 ID；费率基数禁止重复及祖先/后代重叠；同工程 ID 缺失直接删除/新增未配对，不回退签名；同步测试、DoD 与 D11/D20/D22。
- 第八轮结构与约束探针：`.venv/Scripts/python.exe`（Python 3.12.15 / SQLite 3.53.1）内存库输出 `LINES 749 / H2 17`，8.1–8.6、13.1–13.6 连续，AUTOINCREMENT 声明 9 处，关键契约与占位符检查通过，`ASSERTIONS=PASS`；重复 tax/discount、贡献 NULL、跨项目税调整外键、同来源组成重复均被拒绝，不同资源相同税额允许，allocator 删除后 `1→2` 且 UUIDv5 不同；规格 SHA-256 `88caa047487713b81b439c47aecaf2323c51a6c07872e3c6a81449524813aa2f`。
- 第八轮旧约束回归：同一内存探针环境输出 `PRICING_RUN_AND_CONVERSION_ASSERTIONS=PASS`；重复 INSERT、两种 REPLACE、UPDATE、DELETE 及重复 active 换算均阻断，原行/哈希不变，不同 ID 新 run_seq 正常 INSERT 允许。首次回归脚本因基线插入未提交、失败分支又显式 `rollback()` 导致基线自身回滚，出现假失败；拆分探针确认语句执行后旧行仍在，修正脚本为先提交基线、按语句内 ABORT 回滚语义断言后重跑通过，规格触发器无需因此修改。
- 第九轮独立终审：判“需修订后通过”，无 Critical、3 项 Important（pricing_run 运行键 NULL 绕过、source_component_id 随等价公式变化、税调整集合 PUT 创建/更新语义缺失）及 2 项 Minor（迁移 AUTOINCREMENT 高水位只取 MAX(id)、空工程可满足封闭谓词）；第八轮六项修复中五项通过，税调整持久化因来源身份与 PUT 语义仅部分通过。独立复现确认两条全 NULL 运行可插入、交换公式数组顺序得到不同 ID；迁移高水位反例在按新表仅写 MAX(id)=90 时下一 ID 为 91，而非旧序列 100 后的 101。
- 第九轮修订：pricing_run 全部运行键与快照/哈希字段 NOT NULL，run_seq>0，触发器显式拒绝 NULL id/project_id/run_seq；source_component_id 只由服务端来源实体、登记组成键和政策/规则生成，formula_json 仅作证据；措施/其他项目/费用/税调整集合 PUT 统一省略 ID 新建、提供 ID 更新、遗漏旧行删除，未知/跨项目 ID 拒绝且整事务回滚 revision；迁移序列取 `max(旧 sqlite_sequence, 旧 MAX(id))` 并记录无可靠序列时的证据限制；total_usable 增加至少一个持久化清单前提；同步单元、反向、DoD 与 D8/D20/D22/D25。
- 第九轮机械与断言：`.venv/Scripts/python.exe`（Python 3.12.15 / SQLite 3.53.1）运行 `.superpowers/sdd/verify_m2_design_contracts.py`，输出 `LINES 749 / H2 17`、章节连续、AUTOINCREMENT 9 处、无占位符、`ASSERTIONS=PASS`；两种 REPLACE、UPDATE/DELETE、四类 NULL 运行键均阻断且旧行不变；等价公式重复抵扣被唯一约束阻断，不同资源同税额允许；集合替换与失败回滚通过；迁移坏值下一 ID=91、修正高水位下一 ID=101；空工程不可用。规格 SHA-256 `3f6b460bd8d0ed8a91d8e3e32f84781910728b8c8a6a70d45ba06007d41ff3d7`。
- 第十轮独立终审：判“需修订后通过”，无 Critical、2 项 Important（税行改类型/删除后可遗留或重复抵扣、分包税基覆盖与调整类型措辞冲突）及 1 项 Minor（集合 PUT 重复请求 ID 未定义）；前轮五项修订中运行键、迁移高水位、空工程通过，集合 PUT 部分通过。独立内存库复现：税行 T1 改普通费用后 A1 仍保留，再建税行 T2 可插入 A2，项目全表 2 条而当前税行仅 1 条；删除带子调整税行被外键拒绝。
- 第十轮修订：税调整复合外键增加 `ON DELETE CASCADE`，插入/更新触发器强制父行同项目且 `fee_kind=tax`，带子调整改 kind 返回 `FEE_KIND_CHANGE_WITH_TAX_ADJUSTMENT`；删除税行级联当前子调整并由 Repository 同事务留前后审计；PricingInput 只消费当前税行调整。source_component_id 进一步移除政策/规则身份，换政策也不能形成第二抵扣身份。税基覆盖改为 `tax_base_included` 与 `adjustment_kind` 正交字段，明确普通/进项/暂估/分包合法组合；集合 PUT 重复 ID 返回 `DUPLICATE_REQUEST_ID` 并全事务回滚。
- 第十轮机械与断言：`.venv/Scripts/python.exe -B`（Python 3.12.15 / SQLite 3.53.1）运行 `.superpowers/sdd/verify_m2_design_contracts.py`，输出 `LINES 749 / H2 17`、章节连续、AUTOINCREMENT 9 处、无占位符、`ASSERTIONS=PASS`；带子调整改 kind、调整挂非 tax、等价公式及换政策重复来源均阻断；删税行级联后无孤儿，当前税行仅消费 1 条；集合 PUT 新建/更新/删除/重复 ID/回滚通过；分包纳入并扣除、暂估未纳入并加回等正交组合通过；前轮 REPLACE、NULL、迁移和空工程断言无回归。规格 SHA-256 `86b8095f0438a02e3999c31dbc782c4e1e6758efd0e4ad612ce18e1d7502bb9a`。
- 第十一轮独立终审：判“需修订后批准”，2 项 Important（fee_input 部分唯一键仍可 REPLACE 隐式删除、税基覆盖缺持久化载体）及 1 项 Minor（重复未知 ID 优先级）；另指出资源 gross 终态祖先语义。逐项内存库复现后，新增 `tax_base_coverage`、覆盖/调整复合外键、`FEE_INPUT_IMMUTABLE_ID`、资源唯一终态祖先规则与事务前重复 ID 预扫描。
- 第十一轮机械与断言：`.venv/Scripts/python.exe -B`（Python 3.12.15 / SQLite 3.53.1）运行 `.superpowers/sdd/verify_m2_design_contracts.py`，输出 `ASSERTIONS=PASS`；同 ID fee_input REPLACE、`(false,none,'0','1')` 覆盖、规范化重复 ID 回滚均通过；规格 751 行、AUTOINCREMENT 10 处，SHA-256 `d677ac21126f2a283754e513efc9ff055fed37b6c9b84ea67280fe0cf1aa74b5`。
- 第十二轮独立终审：无 Critical，4 项 Important（fee_input 新 ID/UPDATE OR REPLACE 仍可绕过、覆盖/调整 REPLACE 绕过、正有理数与来源矩阵/金额一致性缺失、稳定 tax/discount ID 对调无法完成）、1 项 Important 级证据边界问题及 1 项 Minor（TEXT 主键 NULL）；先以 Unguarded 模型复现两类隐式删除，再补冲突预检、不可变 ID、来源矩阵、规范正有理数、金额一致触发器、`FEE_KIND_SWAP_STAGING` 和 TEXT 主键非空。
- 第十二轮机械与断言：同解释器运行诊断脚本输出 `LINES 760 / H2 17`、章节连续、AUTOINCREMENT 10 处、无占位符、`ASSERTIONS=PASS`；新 ID tax REPLACE、UPDATE OR REPLACE、覆盖/调整同 ID 与同来源 REPLACE、负/零分母、resource 排除税基、分包金额不一致均阻断，稳定 ID 对调与失败回滚通过；脚本明确标注 `DESIGN_MODEL_LOCAL_ONLY`，产品 API/快照/报表/审核/迁移/黄金工程仍未证实。规格 SHA-256 `cf42e5a80d3fa7277be1348d801cc433e243f40ef72178fb76caf98c6993cfa0`。
- 发布自检新证：新增只读计时包装 `.superpowers/sdd/profile_release_selftest.py`，未改门禁或产品代码。`.venv/Scripts/python.exe`（Python 3.12.15 / SQLite 3.53.1），命令 `TEMP="$PWD/out/qa" PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe -u -B .superpowers/sdd/profile_release_selftest.py`，basetemp/验收现场 `out/qa/MVP 验收 p9rv5d2f`，退出码 0：`RELEASE_SELFTEST=PASS_WITH_SKIP_NA pass=68 fail=0 skip=1（na 1 / unknown 0）`，总耗时 121.267 秒。复制 2.113 秒、Web 13.748 秒、真实审核 PDF 82.934 秒、离线诊断 3.719 秒、双口径 import 1.218 秒、报表 import 4.086 秒、verify_package 0.667 秒、fee auto 0.774 秒、quota 缺库拒出 0.784 秒；唯一 skip 为包内不含 `sjms_quota.sqlite` 的 quota 完整复算，明确转 make_release 判据。证据 `out/qa/release_profile_20261128.log`。此次完整 PASS 推翻“release 当前必然卡死”的推测，但不解释此前 600 秒超时的环境原因，也不替代 full pytest 或 M1。
- 第十三轮终审 C1–C4 已逐条独立复现并修订：三张税表的 `UPDATE OR REPLACE` 改主键可绕过旧保护、bill 终态节点无法入税基、零额 estimate 无合法组合、`+1/01` 被宽松接受。修订增加三表 `BEFORE UPDATE OF id,project_id`、bill 合法组合、estimate 零额 `(false,none,'0','1')`、严格 `[1-9][0-9]*` 词法、`other_item.tax_source_kind` 与来源实体映射，并同步 §6.1/6.3/8.6/10/14/15/16/D22。`source_identity` 四字段 NULL 反例已补。
- 第十三轮机械与断言：`.venv/Scripts/python.exe -B`（Python 3.12.15 / SQLite 3.53.1）运行 `.superpowers/sdd/verify_m2_design_contracts.py`，输出 `LINES 764 / H2 17`、8.1–8.6 与 13.1–13.6 连续、AUTOINCREMENT 10 处、`REQUIRED_MISSING=[]`、`PLACEHOLDERS=[]`、`ASSERTIONS=PASS`；三表主键/project_id 修改均阻断且旧行/子行不变，bill 与零额 estimate 覆盖可插入，零额 estimate 无调整，正额 estimate 唯一正数加回，`+1/01` 等非法词法拒绝。证据 `out/qa/m2_review13_probe_20261128.log`，规格 SHA-256 `edf900de951af78ab27027c0d778a8d9836f643b0d0714cd830deb881ecd4cd0`。脚本仍明确标注 `DESIGN_MODEL_LOCAL_ONLY`，产品 API/快照/报表/审核/迁移/黄金工程未证实。第十四轮独立复审已派发但因服务 403（Billing daily count exceeded）未能执行，不能声称独立复审通过。
- 第三次 full 新结论：同一解释器、命令 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test.ps1 -Tier full`、basetemp `out/qa/pytest_full_20261128_115153`，退出码 1：`1 failed, 813 passed, 2 skipped, 2 warnings in 2073.46s (0:34:33)`，`TESTS=FAIL exit=1`。唯一失败 `tests/test_plan_gap.py::test_plan_gap_report`，其 `plan_gap.py` 子进程 600 秒超时；日志 `out/qa/full_gate_20261128.log` 为 GBK，已按 gb18030 解码核对。
- full 根因（只读）：`plan_gap.py` 对 562 个标准编码逐个调用 `plans_for`，每次重连 170,647,552 字节参考库并全量执行 `load_base`。单次非 profile 1.083–2.474 秒；cProfile 单次 1.322 秒，其中 `load_base` 1.315 秒、转换 151,527 个基价值，562 次仅该步即约 739 秒，超过测试 600 秒上限。确认是 N+1 重复全量装载，不是导入或 LibreOffice 卡死；证据 `out/qa/plan_gap_profile_20261128.log`。未改产品代码，修复前仍不得放行 M0。
- 下一动作：M0 `plan_gap` 修复已通过 full 并完成阶段复盘；继续 M0 剩余发布包与工作树收口前，需先取得用户对范围/归属的确认。M2 第十三轮本地修订与机械验证完成，待可用的独立复审或用户审阅；未写 M2 产品代码、未提交。
- 工作树回执：全仓仍有范围外未提交改动，包括 `.gitignore`、两份广联达资料、`docs/reference/组价缺口清单.md`、`tools/import_/gbq_source.py` 及多个未跟踪目录/文件；其中前两份参考资料与 `gbq_source.py` 存在行尾空白。本轮未抢改这些项目，M0 基线收口时需原作者处理；本任务三份文档的定向 `git diff --check` 退出 0。

## 11-29 M0 plan_gap 性能修复（完成）

- 用户已批准 `docs/superpowers/plans/2026-11-29-M0-plan-gap性能修复.md`；本轮不提交、不推送。
- Task 1 TDD：先红为 `AttributeError: ... no attribute 'plans_for_codes'`（basetemp `out/qa/pytest_plan_gap_task1_red`），实现后批量与逐编码 `plans_for` 等价且 `load_base` 仅一次；`tests/test_plan_price.py tests/test_plan_price_batch.py` 退出 0（basetemp `out/qa/pytest_plan_gap_task1_regression`）。
- Task 2 TDD：先红为旧实现 `len(calls) == 2`（basetemp `out/qa/pytest_plan_gap_task2_red`），切换 `plans_for_codes(codes, db=DB, limit_sources=1)` 后目标 3 用例退出 0（basetemp `out/qa/pytest_plan_gap_task2_green`）。真实报告仍为 460 条/17 章，直接生成 2.133 秒；规范化 SHA-256 保持 `5784f7709764c1ef7f436c338c18bdb7bd16193e452509d26460c5901e331e3a`。
- 独立复审：无 Critical；指出的两项 Important 测试护城河已补强为自动化规范化哈希、`mode=ro` 连接断言与 `bill_quota_ref_all` 单次读取断言。Minor 中报告口径文案保留原样以维持黄金哈希；`startswith` 与 SQLite `LIKE` 的差异仅影响非数字通配输入，本次调用限定为标准数字清单编码。
- 补强后目标回归 5 用例退出 0（basetemp `out/qa/pytest_plan_gap_review_green`）；fast 门禁 `72 passed in 21.17s / TESTS=PASS`（Python 3.12.15，basetemp `out/qa/pytest_full_20261129_073340`）。
- full 门禁已按补强后的测试集完成：Python 3.12.15，basetemp `out/qa/pytest_full_20261129_073416`，退出码 0，`816 passed, 2 skipped, 2 warnings in 1521.36s (0:25:21)`，`SECONDS=1526 / TESTS=PASS`；日志 `out/qa/full_gate_20261129.log`。
- 最终报告复核：直接生成 1.956 秒，460 条缺口；规范化 SHA-256 仍为 `5784f7709764c1ef7f436c338c18bdb7bd16193e452509d26460c5901e331e3a`。
- 改动边界：产品/测试/生成报告均在本计划允许文件内；工作树原有范围外改动未触碰。引擎与报告维持原 CRLF，空白检查使用 `git -c core.whitespace=cr-at-eol diff --check` 退出 0，避免把 Windows 行尾误报为尾随空白。

### 阶段复盘

- **目标**：消除 562 个清单编码重复全量装载基价导致的 600 秒超时，保持缺口报告与 `plans_for` 业务语义不变。
- **实际**：新增批量 `plans_for_codes`，一次只读连接、一次 `load_base`、一次引用表读取；`plan_gap` 改用批量 API；补强报告哈希、只读连接和单次读取回归。
- **指标前→后**：`plan_gap` 从子进程 600 秒超时/ full 唯一失败，降为 1.956 秒直接生成；full 从 `1 failed, 813 passed, 2 skipped` 变为 `816 passed, 2 skipped / TESTS=PASS`。
- **证据**：Task 1/2 红绿 basetemp、`out/qa/pytest_plan_gap_review_green`、`out/qa/pytest_full_20261129_073340`（fast）、`out/qa/pytest_full_20261129_073416`（full）、`out/qa/full_gate_20261129.log`、报告规范化哈希。
- **未完成**：本轮不提交、不推送；发布包重建、工作树归属收口、M1 真实工程锚、M2 用户批准与产品实现均未完成。
- **阻塞**：本修复无剩余阻塞；M0 其他验收项与 M1 外部输入仍缺失。
- **是否放行**：放行本修复进入未提交工作树；M0 仅可写“测试门禁通过”，不得写“M0 全部通过”；M1/M2 不放行。

## 11-29 M0 发布包与启动器只读审计（完成，未改产品代码）

- 审计范围：发布构建、双清单、当前 v1 入口与模型、启动器、数据资产、工作树归属；未执行 `make_release.py`，未删除或重建 `release/`，未改产品代码，未提交。
- 旧包自洽但陈旧：`.venv/Scripts/python.exe -B release/verify_package.py` 退出 0，输出 `VERIFY_PACKAGE=PASS code=357 data=9`；`release/PACKAGE_MANIFEST.json` 仍为 2026-11-19、HEAD `ff86ca4`、dirty、228 个 tools Python 文件，不能代表当前 `b56092e` 工作树。
- 当前 v1 未进包：源码树用 `.venv/Scripts/python.exe -B` 导入 `tools.web.v1_workbench` 成功；在 `release/` 作为独立工作区导入同一模块退出 1，`ModuleNotFoundError: No module named 'tools.web.v1_workbench'`。`release/tools/model/` 与 `release/tools/web/v1_workbench.py` 均不存在。
- 构建根因：`tools/make_release.py` 的 `PKG_DIRS` 没有 `tools\model`；现有 `package_import_gate.PATHWAYS` 与 `release_selftest.py` 也没有 v1 路由/模型导入断言。原样重建只会复制新 Web 文件，仍会漏工程模型。
- 数据清单现状：旧包 `DATA_SHA256SUMS.txt` 有 9 条，覆盖精简 `gld.sqlite`、子目索引、合盛路示例、XSD 与登记文件；完整 `out/sjms_quota.sqlite`（163 MiB）按旧设计不入包。v1 的 `pricing.py` 从包根 `out/sjms_quota.sqlite` 取价，包内缺失时不能完成 2004 组价；`plan_price.py` 与 `bill_similar.py` 还硬编码开发机 `D:/dsh/计价软件/out/sjms_quota.sqlite`，换机后候选套法会静默退化为空。
- 启动器现状：包内 `start_web.bat` 已用 `%~dp0` 相对化工作区，但默认 Python 仍为 `D:\工作\audit\.venv\Scripts\python.exe`，仅 `JXJIA_PY` 可覆盖；仓库根 `start_web.bat` 的工作区、TEMP、Python、APPDIR 全部硬编码，且缺 `PYTHONDONTWRITEBYTECODE=1` 与 `PYTHONIOENCODING=gbk:replace`。
- 可复现性：本机构建输入 `out/gld.sqlite`、`out/gld_子目索引.csv`、`out/sjms_quota.sqlite`、合盛路 `project.db` 均存在；但 `out/`、`samples/`、`release/` 被 `.gitignore` 排除，`git ls-files out samples release` 为 0。干净 checkout 目前不能独立重建发布包，必须先定义数据资产来源与校验清单。
- 工作树回执：当前分支 `feat/import-pricing`，HEAD `b56092e`；9 个已修改文件及多个未跟踪条目。本 M0 已批准范围仅涵盖 `plan_price.py`、`plan_gap.py`、对应测试/报告/计划/progress/路线图；`.gitignore`、两份广联达资料、`gbq_source.py`、M2 spec、`standards/`、`tools/probe/`、`uv.lock` 等不是本修复计划的授权写域，继续保持不改。
- 审计结论：full 与旧包 release 自检通过不等于 M0 完成。剩余阻断是“当前 v1/模型未打包、完整定额数据与路径不可移植、启动器默认解释器过期、干净 checkout 无构建输入、工作树归属未收口”。下一动作应先批准发布包可移植性设计，再写 TDD 执行计划；批准前不重建发布包。

## 11-29 M0 发布包收口 Task 1（完成，独立复审通过）

- 目标：统一定额库路径并让缺库显式失败，不再静默返回空候选。
- 实际：新增 `tools/engine/quota_db.py`，接入 `plan_price/bill_similar/plan_gap/pricing/quota_lib/quota_match`；v1 候选读取失败返回 HTTP 503。保持批量性能修复和 460 条缺口/17 章。
- 证据：`.venv/Scripts/python.exe`（3.12.15）目标测试 15 passed，扩展回归 62 passed；basetemp `out/qa/pytest_m0_release_task1_engines_verify`；日志 `out/qa/m0_release_task1.log`。主代理独立复算 normalized SHA-256 `5784f7709764c1ef7f436c338c18bdb7bd16193e452509d26460c5901e331e3a`。
- 复审：独立任务复审无 Critical/Important； deferred Minor 为 TestClient 弃用警告、运行期切换两个有效库路径时的缓存失效边界。
- 未完成：发布包资产、原子构建、启动器和 v1 包内端到端验收；全仓 full 尚未在本收口任务中重跑。
- 是否放行：放行 Task 2；M0 整体仍未完成，未提交、未推送。

## 11-29 M0 发布包收口 Task 2（完成，独立复审通过）

- 目标：把当前 v1、`tools/model`、完整 `out/sjms_quota.sqlite` 和真实 v1 样本纳入发布包与 manifest 合同。
- 实际：扩展发布资产、包目录、四个必需资产预检与 manifest 路径/字节数/SHA-256/行数合同；导入门禁登记 v1 与模型。修复轮补齐 v1/模型缺源保护及测试断言。
- 证据：`.venv/Scripts/python.exe`（Python 3.12.15）有效 RED 后 7 passed，定向回归 18 passed；basetemp `out/qa/pytest_m0_release_task2_fix1_final`；日志 `out/qa/m0_release_task2.log`、`out/qa/m0_release_task2_fix1.log`。真实完整库只读盘点为 170,647,552 字节、`quota=24,148`、`bill_quota_ref_all=1,263`，SHA-256 `9a6bb31d7d1a44f8acc640d55d79f3d2d1ed1ff7a98ec03e603587cacbd1f50b`。
- 复审：修复轮定向独立复审 PASS，三项原发现均 ADDRESSED，无新增 Critical/Important；旧 SELFTEST 缺库预期按计划留给 Task 5，Git 忽略构建输入作为可复现性债务披露。
- 未完成：正式发布包尚未重建；原子切换、启动器、包内 v1 端到端和 full 回归仍待 Task 3–6。
- 是否放行：放行 Task 3；M0 整体仍未完成，未提交、未推送。

## 11-29 M0 发布包收口 Task 3（完成，独立复审通过）

- 目标：发布构建改为同盘临时目录组装、预检与原子切换，失败保留旧包，切换失败恢复旧包。
- 实际：新增 `build_package/verify_staged_package/activate_package/main` 生命周期；stage/backup 使用 PID+纳秒时间戳；构建、预检和激活异常统一返回 1，缺源仍保留 Task 2 的 `SystemExit` 契约；成功保留 backup。
- 复审修复：首轮发现预检子进程会在清单后写入 `__pycache__`，导致激活件不等于已验证件。修复轮为两道预检强制 `PYTHONDONTWRITEBYTECODE=1`，并补环境传播与真实子进程文件树不变测试；定向复审 PASS。
- 证据：`.venv/Scripts/python.exe`（Python 3.12.15）主代理新鲜复跑 `37 passed in 9.46s`，basetemp `out/qa/pytest_m0_release_task3_controller_verify`，日志 `out/qa/m0_release_task3_controller_verify.log`；修复轮原始证据 `out/qa/m0_release_task3_fix1.log`。
- 未完成：真实发布包构建/激活和 full 回归留待后续任务；旧 SELFTEST 缺库预期仍由 Task 5 处理。
- 是否放行：放行 Task 4；M0 整体仍未完成，未提交、未推送。

## 11-29 M0 发布包收口 Task 4（完成，独立复审通过）

- 目标：启动器改为包根相对路径，按 `JXJIA_PY → 包内 .venv → PATH` 解析解释器，并增加依赖/模型导入预检。
- 实际：新增版本化 GBK+CRLF 模板与生成器，根启动器同字节；首轮复审后完成路径回显引号、延迟扩展禁用、盘符根保护、异步测试去竞态、精确退出码、真实中文/空格/`&` 包根执行、文档可移植化与 `pymupdf` 说明恢复。
- 证据：`.venv/Scripts/python.exe`（3.12.15）主代理新鲜复跑 `58 passed in 58.54s`，basetemp `out/qa/pytest_m0_release_task4_fix1_controller_final`，日志 `out/qa/m0_release_task4_fix1_controller_final.log`；真实 `cmd /d /c start_web.bat --check` 退出 0、`LAUNCHER_PRECHECK=PASS`，日志 `out/qa/m0_release_task4_fix1_controller_real_check.log`。
- 复审：修复轮定向独立复审七项全部 ADDRESSED，无新增 Critical/Important；记录 `.superpowers/sdd/2026-11-29-M0-发布包收口/task-4-fix1-review.md`。
- 未完成：正式包未重建，包内 v1 API/候选/组价验收由 Task 5/6 完成；full 回归与真实用户验收未完成。
- 是否放行：放行 Task 5；M0 整体仍未完成，未提交、未推送。

## 12-01 路线2 GCCP 导出 2017 消耗量（进行中，BLOCKED：CU 会话暂停，待主桌面恢复）

- 用户裁决：走路线2（GCCP 软件合法导出人材机分析表）；先房建一册打通；本轮只交原始导出件，解析回灌另立计划、批准后再 TDD。
- 环境盘点（只读）：GCCP6.0 `D:\Program Files\Glodon\GCCP\6.0-X64\Bin\GCCP664.exe`（另有 7.0-X64、GBQ4.0）；2017 定额库 `数据库30.0\江西\定额库\江西2017序列定额`；房建2017 数据 41 文件/8.5MB，含 `人材机数据.dat` 1.608MB、`人材机索引.Index` 196.8KB、`子目数据.dat` 2.595MB（目标消耗量数据源，软件原生可读）。
- 授权：云账号短信登录成功（主界面状态栏 2026/12/01 11:44:07）；狗服务 GSCService Running，设备 V320588989，产品 3028 登录成功，GSCService.log 未见拒绝/缺模块记录。
- 向导已选参数：单位工程/定额、工料法；定额库=江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)；定额专业=建筑工程；一般计税法；赣建价（2019）1号文 9%。
- 阻塞（pip 虚拟桌面）：点「立即新建」后编辑窗一直「正在努力加载…」；采样 30s 主进程 CPU 增量 0.88s、4 个子进程（GYS64/G_ArchQueryData/G_SpecEsti/NewWizardProxy264）近零增量、无 TCP 连接、`D:\广联达工程备份\WorkCopy` 未落盘新 GBQ6；加载窗约数分钟后自行关闭。判为 pip 会话内编辑器初始化卡死；根因未定位，未试错改产品代码。
- 处置：已结束 pip 会话进程（主 30148 及 GYS64 38384 / G_ArchQueryData 32108 / G_SpecEsti 37252 / 备份中心 27288），切主桌面重拉 GCCP（PID 34252，11:58:46）；CU 会话 `CU_PAUSED`，等待用户显式恢复控制。
- 下一动作：恢复后先核主桌面 GCCP 是否已进主界面、是否需重新登录；正常则重走向导建房建单位工程；若主桌面同样卡加载，路线2 在本环境判不可行，回报用户裁决（改回逆向 token 或换可正常开工程的机器）。
- 边界：未写解析/回灌脚本，未改 `out/sjms_quota.sqlite`，未提交/推送；现有 `D:\广联达工程备份\WorkCopy\未命名.GBQ6`（09:41，86KB）与 `未命名ZZ_测试_可删除.GBQ7`（11/19）为既有文件，未改动。

## 当前阶段

- **A0-1/A0-1b/A0-2 已完成**：测试基线、Tier 修复和盘点器均有定向/独立复审证据；A0-3 核查及修复轮 1/2 已完成，探针已入库、路径边界已封堵且 full 复跑通过，但 **A0 门禁仍为 BLOCKED**。
- **A0-3 修复轮 2 新证**：RED `2 failed, 5 passed` → GREEN `7 passed in 0.08s`（Python 3.12.15，basetemp `out/qa/audit_a0_3_fix2_green`）；绝对路径与 `..` 根外文件均零 verified/零哈希，合法 47 文件/4,067,958 字节复验一致。定向独立复审已确认路径边界 finding ADDRESSED，无新增 Critical/Important。
- **当前测试状态**：A0-3 修复轮 2 full 为 `955 passed, 2 skipped, 2 warnings`，退出 0；basetemp `out/qa/pytest_full_20261130_145939`。旧 `948 passed` / `943 passed` / `942 passed` / `941 passed` / `816 passed` / `2 failed, 899 passed` 均为历史测试集结果。
- **审核能力状态**：只有导入、对比、报告和分散留痕，不是完整结算审核闭环；变更/洽商/签证、合同调价、岗位复核与定案均缺业务模型。
- **M0 发布包收口仍未完成**：Task 1–4 有历史完成记录；Task 5/6 与独立发布包验收未在本轮完成，测试门禁通过不等于发布包验收通过。
- **M1 未通过**：仓库内尚无“真实工程 + 造价员认可 + 非开发用户独立走完”三项同时成立的证据。
- **M2 状态**：用户已批准设计与总计划/阶段 1 计划，固定 `jx-2013-2004 + 建筑工程`；M2-0.1～0.6 核查已完成并复审，**M2-0 = BLOCKED**。ProjectRepository、revision、pricing_run、schema v2、写入口 allowlist 仍未实现；本地合盛路旧库为 2013 清单 + 2017 定额，只作审核原型。
- **A0 外部前置**：NAS 未登录，本地 src 为空；复核人与合同七项口径未登记。full 绿不能解除这些阻塞。
- **下一动作**：补齐 M0 Task 5/6、复核签字与计税/价差口径、NAS 授权、合同七项，并在低负载窗口按当前 HEAD 重跑 full 后重签 M2-0/A0。M0/M1/A0 未签署前**不得进入 A1，也不得进入 M2-1 产品代码**。

## 11-25 本轮实测（P0-4b 根因）

- 单独复现：`tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf` 仍失败，实际仅 `{'.xlsx'}`。
- 根因：`app/service.py` 调用 `soffice.exe`，未隔离 profile、未检查返回码、未校验产物；GUI 启动器提前返回。
- 已验证修复路径：`soffice.com` + `-env:UserInstallation=file:///...` + `--norestore --nologo --nodefault`，
  手工转换 `EXIT=0` 并产出 45,751 字节 `.ods`。**未改代码，等 Q27 授权。**
- 工作树 22 项（13 M + 9 ??），未提交；清理清单 434 = keep 8 / review 218 / trash 208（约 1.45 GB）。

## 11-25 用户裁决与 P0-4b 执行

- Q27：**批准按 TDD 修 P0-4b**；Q28：**本周给 1 份真实工程 + 1 名复核人**；
  Q29：**本地 Web 编制台，第一用户=造价员**；Q30：**四项口径由用户本人裁决**；
  Q31/Q32：**清理 `out/` + 逐项提交 A 类**；Q33 按 P0-1 冻结执行。
- 新发现根因（第二层）：Python 启动的 soffice 卡在 `VCL ImplGetDefaultWindow`，因为子进程默认写系统
  TEMP/AppData，而当前环境只允许写工作区；只隔离 profile 不够，必须同时收拢
  `TEMP/TMP/HOME/USERPROFILE/APPDATA/LOCALAPPDATA`。
- 已实现：`app/soffice_convert.py`（`find_soffice` / `convert` / `SofficeError`）；`app/service.py` 的
  `pipeline` 与 `audit_export_formats` 改调 `convert`，删除静默跳过。
- 证据：`tests/test_soffice_convert.py` **6 passed**（`out/qa/p0_4b_green3.txt`）；
  两个原失败 API 用例 **2 passed**（`out/qa/p0_4b_api_green.txt`）。
- 全量：`773 passed, 2 skipped, 3 warnings in 1226.88s`，`TESTS=PASS`（`out/qa/p0_4b_full2_20261125.txt`）。
- **P0-4b 完成，测试门禁绿**；P0-2 已完成（fast 20s / core 667s / full 1226s）；
  P0-3 已完成（moved 207 / 434→59 / core 648s PASS / full 1212s PASS）；P0-4 提交边界已定稿。
- **P0 复盘门：通过**（full `775 passed / 2 skipped / TESTS=PASS`；工作树剩余均为 B/C 类并有归属）。

## 11-26 调度补记（T-20261126-002）

- 范围：只改 `06-使用与界面.md` §22.2；未动页面/接口/测试，未 commit。
- 内容：删过时句「页面尚未改发 `labor_price`」；补记 T-20261125-001 已原则通过（市场人工单价
  确认入口、确认后带 `labor_price`、未确认仍只发 `{system_id}`、不预填 64/78）；写明接人工
  独立浏览器复核另派 T-20261126-001、本轮未做浏览器操作。
- 证据：§22.2 原 1446–1447 → 现 1446–1453；文件 1482 → 1488 行；逆替换回基线后 sha256
  `6e63e1f9…f268b6` `MATCH=True`；改动后 `0d6e8741…913aa`；回执
  `调度\outbox\codearts\T-20261126-002-回执.md`。
- 状态：待 Grok Bot 验收；26-001 浏览器复核未完成，不宣称通过。

## 11-24 基线（历史，已被 Q18 部分取代）

- 当时 HEAD `62ef22e`；工作树 31 项；`.venv`（3.12.15）无 pytest；PATH 3.13 有依赖但 `_pylibs2` 导致收集失败。
- 11-24 06:58–08:39 有 5 个计划外提交（suggest / 缺口 / 异版参照），无对应计划；已在复盘登记。

## P0-1 / P0-2（2026-11-24 12:15 完成）

- 冻结说明：`out/qa/freeze_20261124.md`（F1–F10 禁止项；A1–A7 允许项；解冻条件）。
- 提交边界：`out/qa/commit_plan_20261124.md`（按 HEAD `62ef22e` 重出；34 项 = A 11 / B 18 / C 4 / D 1）。
- 未 `git add` / `commit`；B/C/D 未动。

## P0-2 执行回执（2026-11-24 12:55）

- A 类 11 项已按批次 1–4 提交：`1b53354` / `32de818` / `5de6100` / `5e21faa`。
- Q24：`434ef1e`（79 个文件：`progress.md` + 78 个 sdd 回执 + 仅 sdd 规则的 `.gitignore`）。
- Q18：`ce5c993`（`.venv` 3.12.15 + `requirements.txt` / `requirements-dev.txt` / `requirements.lock` 49 行）。
- 证据：`pip check` = No broken requirements found；`pytest --collect-only` 退出 0；
  核心 6 文件 **33 passed in 14.21s**；OCR **2 passed in 1.64s**。
- 旧 `.venv` 已改名 `.venv_bak_20261124`，未删。

## P0-4 / P0-6 执行回执（2026-11-25 09:20）

### P0-4 `_pylibs2` + 一条命令测试

- 提交：`7a35361 fix(env): _pylibs2 改为 cp 标签感知后备并加一条命令测试`。
- 改动：
  - `tools/engine/ocr_jiangxi_quota.py`：新增 `_runtime_installed()` / `_legacy_inject_path()`；
    仅当 **Python 3.12** 且 site-packages 无可用的 `onnxruntime`（origin 不在 `_pylibs2`）时，
    才把 `_pylibs2` **append** 到 `sys.path`；3.13 不再注入。
  - `tests/test_ocr_quota_parser.py`：新增 `test_legacy_injection_is_cp_tag_aware`。
  - `scripts/test.ps1`：固定 `.venv`、`PYTHONUTF8=1`、`TEMP/TMP=_tmp`、项目内 basetemp；输出 `TESTS=PASS/FAIL`。
- TDD 证据：
  - 先红：`1 failed, 2 passed`（`AttributeError: _legacy_inject_path`）。
  - 后绿：`3 passed in 1.68s`。
- 一条命令门禁：`scripts/test.ps1` 已跑全量，输出 `TESTS=FAIL exit=1`。
- **全量测试结果（2026-11-25，3.12 venv）**：
  - `2 failed, 765 passed, 2 skipped, 2 warnings in 1132.37s (0:18:52)`
  - 失败 1：`tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf`，实际只产出 `.xlsx`，缺 `.ods`/`.pdf`。
  - 失败 2：`tests/test_app_api.py::test_audit_export_formats_pdf`，实际只产出 `.xlsx`，缺 `.pdf`。
  - 单独复跑失败 1（清理 soffice 后）：`1 failed in 192.54s`，仍缺 `.ods`；不是并发残留。
  - 判断：与 `_pylibs2` 无关；指向 `app/service.py` 的 LibreOffice 转换调用（默认 profile/未校验产物）。
- **P0-4 结论：实现与脚本完成，但全量未绿，P0 门不通过。**

### P0-6 `out/` 清理候选清单

- 文件：`out/qa/cleanup_candidates_20261125.tsv`。
- 结果：**434 个顶层条目 = keep 8 / review 218 / trash 208**；
  标为 trash 的合计 **1,454,747,325 字节 / 2,253 个文件**。
- 只生成清单，**未删除、未移动任何文件**。

## 下一动作（P0 门已过，准备 P1）

1. 等 Q28：本周内的 1 份真实工程 + 1 名造价员复核人；到位后按 P1-1/P1-2 启动。
2. 真实工程未到前，只做 P2 的只读盘点：594 缺码分类、L2 桶闭合（不动引擎计价逻辑）。
3. 真实工程到位后：端到端首跑 → 表-04/08/09/13 回表 → 差异归因 → 用户裁决四项口径。
4. 不新增功能、不扩语料；2024 不出审定件；加密容器不伪造解析。
5. 每轮开始读本卡，结束更新；P1 未复盘不进 P2。

## 阻塞

- **P0 门**：全量 2 项 LibreOffice 导出失败（见上），未通过。
- **修复授权**：Q27 未决，不能改 `app/service.py`。
- 真实工程 + 造价员复核：未提供（Q20）→ L-1/L-2 无法成立。
- 业务口径：舍入位置、2024 出件、下浮范围、价差是否进基数（Q15/Q21 裁决人未定）。
- 产品形态/第一用户：Q22 未定 → P3 无法定范围。
- 数据侧：594 行缺码映射、可 join 换算表、20 本体系标注、2017 带价书。
- 外部能力：GBQ4/6/7、GSH6、sjms 工程文件直读。
- 协作：工作树 22 项未归属；单席写域未落成文件级租约。

## 上次证据

- 全量：`2 failed, 765 passed, 2 skipped in 1132.37s`；失败项见 P0-4 回执。
- 11-25 单测复现：`FAILED tests/test_app_api.py::test_pipeline_creates_xlsx_ods_pdf`，实际 `{'.xlsx'}`；
  证据 `out/qa/probe_ods2_20261125.txt`。
- 11-25 手工修复验证：`soffice.com` + 独立 profile → `EXIT=0`，`out/qa/soffice_probe3/*.ods` 45,751 字节。
- 核心：`33 passed in 14.21s`；OCR：`3 passed in 1.68s`；`--collect-only` 退出 0；`pip check` 无破损。
- P0-6：`out/qa/cleanup_candidates_20261125.tsv`（434 / 8 / 218 / 208）。
- Git：HEAD `2c9d326`；P0-4 `7a35361`；此前 `1b53354` / `32de818` / `5de6100` / `5e21faa` / `434ef1e` / `ce5c993` / `0fa30ee`。
- 11-25 复盘：`.superpowers/memory/2026-11-25-复盘与落地计划.md`；计划 v2：`docs/superpowers/plans/2026-11-25-落地执行计划-v2.md`。
- 11-25 分层：fast `72 passed / 16.92s`；core `754 passed / 662.93s`；full `773 passed / 1226.88s`；清理后 full `775 passed / 1212.13s`。
- 11-25 清理：`CLEANUP=PASS moved=207 skipped=1`；`out/` 顶层 434 → 59；manifest `out/qa/cleanup_manifest_20261125.tsv`。
- 11-25 提交：`854c673` / `7e68017` / `37587dc` / `1f1052e` / `579d13c`。

## 11-29 15:03 Chief：S0 三条红清零（TDD，未提交）

- 目标：清掉全量 `2 failed` 与跨路由错误码不一致（复核件 `out/qa/复核_20261129_跨路由错误码与行号.md`）。
- 实际（三条都在既有实现里改，没有另起一套）：
  1. `tools/make_release.py` 的 `quota_fee_smoke()` 成功路径补正向记录：CLI 契约／不出数原因／其他项目费对齐／
     单价措施费对齐／总造价合计各一条 `True`，总造价那条名字含 `fee_result`。目标用例 **1 passed**（改前 `AssertionError: []`）。
  2. `verify_staged_package(dst, skip_import_gate=False)`：字节级用例传 `True`，正式构建仍走默认、不跳过导入闭包。
     `tests/test_release_atomic.py` + `tests/test_release_v1_contract.py` 合跑 **45 passed**。
  3. `/export` 的 `UnmappedProfessionError` 改成与 `/price` 同构（400/422 分流）。新增
     `tests/test_web_error_code_alignment.py`：先红（`422 != 400`）→ 实现 → 与 `test_web_v1_price.py` 合跑 **24 passed**。
- 关键发现（须写进 M0 复盘）：`quota_fee_smoke` 目前只能走「拒出」分支——夹具 `out/projects/real/白改黑-合盛路`
  跑 `fee --mode quota --regime 2013` 输出 `TOTAL_GATE=PASS（Σ明细=500.10，total=None）` 与
  `FEE_RESULT=TOTAL_UNVERIFIED`（三级判定均无登记值）。所以这条自检现在证明的是「拒出且带明确原因」，
  **不是「真算出一个总价并与源值对上」**；要恢复后者需给该夹具登记计税口径（数据侧动作）。别把它当金额锚。
- 未完成：全量复跑（15:03 启动，basetemp `D:/dsh/pytest_tmp_full2`）；`release/` 重建；提交（等用户授权）。
- 触及文件（具名，未 `git add`）：`tools/make_release.py`、`tools/web/v1_workbench.py`、
  `tests/test_release_atomic.py`、`tests/test_web_error_code_alignment.py`（新增）。

## 12-02 M0 Task 6 收口：新包构建 + 三门禁全绿（未提交）

- **目标**：构建新发布包，release_selftest / verify_package / fast / full 全退出 0，完成 M0 阶段复盘。
- **实际**：三处根因修复（均 TDD 红→绿）后重建 r2 包并激活：
  1. fix A：`make_release.TEMP` 继承 Git Bash `/tmp` 致 `mkdtemp` 阻塞 → 固定 `ROOT/_tmp`（faulthandler 45s dump 定位）。
  2. fix B：`tools.pricing_cli` 入 FILES（export_pack 产品依赖）；`chain_rebar.py` 列 PKG_ONEOFF 排除（硬编码 WS + 已删 InfoPrice 接口的一次性取证脚本）。
  3. fix C：r1 自检 FAIL 两项根因——`out/取费程序_江西2004.csv`（841,626 字节）与 `tools/qa/total_gate.py`（11,699 字节）未入包 → 入 FILES。旧包同样缺件，属 Task 5 去 NA 后暴露的既有缺口，非本轮回归。
- **指标前→后**：构建 超时阻塞→MAKE_RELEASE=PASS；自检 r1 `pass=71 fail=2`→r2 `RELEASE_SELFTEST=PASS pass=74 fail=0 skip=0 na=0`；核验 `code=542 data=13`→`543+14=557 VERIFY_PACKAGE=PASS`；fast `72 passed TESTS=PASS`；full 11-30 两次 1200/1800s 无收尾→本轮 `1001 passed / 3 skipped in 652.78s TESTS=PASS`（≥816，test_plan_gap_report 真实执行）。
- **证据**：`.superpowers/sdd/2026-11-29-M0-发布包收口/progress.md` Task 6 各条（含全部日志 SHA-256）；`out/qa/release_selftest_m0_r2.log`、`verify_package_m0_r2.log`、`fast_gate_m0_release.log`、`full_gate_m0_release.log`、`make_release_m0_task6_r2.log`、`m0_task6_quota_fee_repro.log`；独立复审 `task-6-review.md` = **PASS_WITH_MINOR**（fix A/B/C 全 ADDRESSED，哈希 10/10 核对一致，无 Critical/Important）。
- **口径提醒（勿当金额锚）**：quota 自检当前走「拒出且带明确原因」分支（夹具三级判定无登记值，`FEE_RESULT=TOTAL_UNVERIFIED`），证明的是契约不是真实总价；恢复金额锚需数据侧给夹具登记计税口径。
- **未完成 / 阻塞**：
  - M1 真实落地三件（真实工程 + 造价员认可 + 非开发用户独立走完）仍缺 → **不得写「M0 全部通过」或「已真实落地」**。
  - N1：`out/rates_2017.json` 未入包，jx-2013-2017 包内取费显式 RateMissingError（符合缺源不出数）；移交并行 2026-12-02 阶段2（2017 正式取费）工作流，勿静默。
  - N2：`evidence_sl_sand.py`/`vocab_plan.py` 硬编码 WS 随包（当前无用户可达故障）；下轮打包列 PKG_ONEOFF；M1 用户机跑 import 门禁前必须先处理。
  - 闭包判据四类盲区（点号顶层名、qa 排除、importlib 动态加载、数据路径依赖）为声明过的既有债务，重写须另走 brainstorm→plan→TDD。
  - A0 外部前置（NAS 登录、复核人、合同七项口径）与 M2 黄金样本口径冻结仍未解 → A1/M2-1 不得开工。
  - 本轮 M0 改动未提交（用户约束）：`tools/make_release.py`、`tests/test_release_package_contract.py`、新增 `tests/test_make_release_temp.py`、台账；提交需用户授权。
- **是否放行**：**M0 测试门禁通过**（fast/full/release/verify 全退出 0，2026-12-02 实测）。M0→M1 放行仍待真实落地三件；M2-0 的「M0 旧包 FAIL / full 未证实」两项阻塞已消除，其余阻塞不变，M2-0 重签需另跑其探针。
- 下一动作：① 用户授权后提交本轮 M0 diff；② M1 真实工程与造价员/独立用户验收排期；③ N1 移交 2017 工作流、N2 下轮打包处理；④ A0/M2 外部前置补齐后重签门禁。

## 历史（已被取代，仅留档）

- Phase 0：`d79fece` / `2ce6368` / `bbc7c00`；`PHASE0_GATE=PASS`。
- Phase 1：`70794f9`；Phase 2 分段：`9c423d1`。
- 旧卡「HEAD bbc7c00 / 31 项 / .venv 无 pytest / sdd 被忽略」均已被 11-24 Q18/Q24 取代。
- 旧 M3「83/1261、48.2%、unit_mismatch 421」已作废；现行见 `out/qa/recon/metrics.json`。
