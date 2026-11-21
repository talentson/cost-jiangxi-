# 江西省 2017 定额书：网上获取与 OCR（2026-11-21）

## 一、来源（实测可下载）

| 站点 | 链接 | 结果 |
|---|---|---|
| sojianzhu（已建建筑） | http://www.sojianzhu.com/zj/jxs2017dedb7156.html | 302 直链，**下载成功** |
| 直链 | `https://99jianzhu221030.99jianzhu.com/uploads/soft/20220713/ATE5pGSYpS0Gcsu.zip` | 66.5 MB，30 个文件 |
| 规范库 guifanku | https://www.guifanku.com/501483.html | 需微信扫码登录，未用 |
| 筑龙 zhulong | https://www.zhulong.com/zt_zj_3002274/detail44352452/ | 需登录，未用 |

下载注意：直链站证书过期，需 `curl -k`；文件名是 GBK，用
`zipfile.ZipFile(...).infolist()` + `filename.encode('cp437').decode('gbk')` 还原。

## 二、已解压清单（`standards/jiangxi2017/`，26 个 PDF）

- 市政 11 册（土石方/道路/桥涵/隧道/管网/水处理/生活垃圾/路灯/钢筋/拆除/措施）
- 安装 12 册（机械/热力/静置设备/电气/智能化/仪表/工业管道/给排水/消防/通风空调/刷油防腐/…）
- 房建与装饰 1 册、机械台班、仪器仪表台班、费用定额

## 三、PDF 文本层不可用

2017 定额 PDF 用私有字体编码：`page.get_text()` 得到的是乱码（如 `ȼȼȼȼȼ᧞ൕȽᔹൕȽ`），
只有数字偶然可读 → **必须 OCR**。

## 四、OCR 流水线（`tools/engine/ocr_jiangxi_quota.py`）

- RapidOCR（PP-OCRv6 ONNX，本机 `_pylibs2`），200 dpi 渲染；
- 按文字框 x 中心把「定额编号」列与其下方文字对齐，合并 3 行作为名称；
- 「计量单位：X」按页提取；名称去掉基价/工日数字；
- 结果写 `quota_book_ocr(书, 册, 页, 编号, 名称, 单位)`，可追溯页码。

命令：

```bash
python tools/engine/ocr_jiangxi_quota.py --book 市政 [--volumes 1,2] [--pages 40]
```

## 五、已知局限

1. 名称是多行表格里的片段（如「反铲挖掘机(斗容量 m)不装车 三类土」），
   单独看会缺主语，匹配时靠词元重合，需人工确认；
2. 编号列偶有跨页续表，页码仅作定位；
3. 本表只用于**推荐**，不进参考库（`bill_quota_ref_all`）。

## 六、进度（2026-11-21 08:30）

- 已完成册：一、三、七、九（部分）、五（进行中）
- 已入库 OCR 条目：1,588 条，仍在跑（第五册 505 页是最长的一册）
