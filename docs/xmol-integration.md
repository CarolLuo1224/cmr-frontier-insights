# X-MOL 联动与数据分析

X-MOL（www.x-mol.com，北京衮雪科技）是化学、材料领域常用的中文文献与资讯平台，提供「行业资讯」「学术期刊」「文献直达」等栏目。

## 合规边界（先说清楚）

实测结果：
- `robots.txt` 明确 `Disallow: /news/search`、`/paper/search`、`/paper/journal` 等检索路径，`Allow: /`，`Crawl-delay: 0.5`；
- 站点对自动化访问启用了登录墙与阿里云人机验证，未登录请求会跳转到登录/验证页；
- 站内中文解读版权归 X-MOL，未经许可谢绝转载。

因此本项目**不绕过登录或人机验证、不抓取 X-MOL 站内检索结果、不全文转载中文解读**。下面三条路径均为合规做法。

## 方案一：检索直达 + 本地数据分析（默认已启用）

- 站点侧栏「分析」页提供 **X-MOL 检索台**：输入关键词或 DOI，一键跳转
  - 资讯检索：`https://www.x-mol.com/news/search?pageNo=1&keyWords=<关键词>`
  - 期刊频道：`https://www.x-mol.com/paper`
  - 文献直达：`https://www.x-mol.com/zd`（粘贴 DOI 或「期刊名, 年, 卷, 页」）
- 每条精选卡片与详情弹窗新增「X-MOL ↗」按钮：带 DOI 的条目指向文献直达页，其余指向资讯检索。
- 「分析」页基于本站已收录条目提供：近 14 天收录/精选趋势、信源分布、元素/材料/机理 TOP、类别/区域/语种/评分分布、高频主题词，以及输入任意关键词的**主题即时分析**（命中条数、均分、趋势、关联元素、代表条目）。

## 方案二：订阅「X-MOL资讯」微信公众号授权桥（可选）

X-MOL 的中文资讯与其官方微信公众号「X-MOL资讯」同步。`config/sources.yaml` 已预留通道 `xmol_wechat_bridge`（默认 `enabled: false`）：

1. 在自有服务器/外网机器部署 WeWeRSS 或兼容的授权 RSS 桥，订阅「X-MOL资讯」；
2. 在 GitHub 仓库 Settings → Secrets and variables → Actions 新增：
   - `CMR_XMOL_BRIDGE_URLS`：桥的 RSS 地址（多个用逗号分隔）
   - `CMR_XMOL_BRIDGE_TOKEN`：若桥需要鉴权，填 Bearer Token（纯 Token，不含 `Bearer ` 前缀）
3. 将 `xmol_wechat_bridge` 的 `enabled` 改为 `true` 并推送。

通道已配置 `allow_accounts: [X-MOL资讯]` 与领域关键词白名单，仅保存标题、摘要与原文链接，不保存全文；`ingest.yml` 与 `daily.yml` 已注入上述 Secrets。

## 方案三：手动导出题录导入（适合专题分析）

在已登录的 X-MOL 页面检索专题，导出 DOI 列表、BibTeX 或 CSV（含 DOI/标题列），保存为纯文本文件后运行：

```bash
python -m src import-xmol --file data/xmol_import/rare-earth-dois.txt
```

解析器 `src/collectors/xmol_import.py` 支持三种格式，按 DOI 通过 Crossref 公开接口补全标题、期刊、摘要与发表日期，写入 SQLite 后自动完成实体标注、五维评分、热度榜与日报/前端数据包刷新。题录来源标记为 `X-MOL 题录导入`，并保留 DOI 溯源。

```bash
# 只检查解析结果，不入库
python -c "from src.collectors.xmol_import import parse_export; print(parse_export(open('dois.txt',encoding='utf-8').read()))"
```

## 推荐组合

日常运行用**方案一**（零凭据、零风险）+ **方案二**（拿 X-MOL 官方中文解读的一手线索）；需要做某个专题的深度定量分析时，用**方案三**把登录态下导出的题录批量纳入评分与热度模型。
