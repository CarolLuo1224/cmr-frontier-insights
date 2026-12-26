# CMR Frontier Insights

化学 · 材料 · 稀土前沿动态系统。对标 [CBA Frontier Insights](https://www.cba-usa.news/) 的四段流水线（**采集 → 收录与归并 → 精选评分 → 成刊与榜单**），并开放**静态站、REST API、MCP Server 与 RSS 桥**。

**零外部依赖，Python 3.10+ 直接运行。**

## 核心能力

| 模块 | 说明 |
|---|---|
| 采集 | 36 条配置通道（29 条启用）：顶刊 OA 与两本稀土核心刊（JRE / Rare Metals）、预印本、行业协会与公告；**微信公众号推送（授权桥）、行业标准（XB/T·YS/T·GB/T·SN/T 公开备案题录）、官媒新闻（新华网/人民网/科技日报/中新网/央视）**，以及南华早报、X-MOL、X/YouTube/LinkedIn 授权桥；这些信源直接进入同一评分与热度分析，不设独立入口 |
| 归并 | 17 种稀土元素与材料/机理/政策/机构词表，DOI 与事件键聚类，中英文同事件合并 |
| 精选 | 规则预筛 + 五维评分；配置 LLM 后执行**双次独立打分与分歧仲裁**，附推荐理由与「待核查」标注 |
| 成刊 | 日报 Markdown、实时/周/月热点榜、7 类累积热度榜、17 种元素追踪 |
| 开放 | 零依赖静态前端 `web/`、只读 REST API v1、stdio MCP Server、`llms.txt` |

## 快速开始

```bash
python -m unittest discover -s tests -v   # 44 项离线测试
python -m src pipeline --offline          # 离线样例，跑通全链路并生成前端数据
python -m src status                      # 查看库内条目数
python -m src ingest --hours 72           # 联网采集已启用的 MVP 通道
python -m src pipeline --hours 168        # 标注 + 打分 + 日报/榜单/前端数据包
python -m src serve --port 8765           # 静态站 + 只读 API：http://127.0.0.1:8765
python -m src mcp                         # MCP Server (stdio JSON-RPC)
python -m src bridge --check              # 自检授权 RSS 桥配置与连通性
```

静态站也可直接双击打开 `web/index.html`（读取 `web/data/bundle.js`）。

## 目录结构

```text
config/          sources.yaml · taxonomy.yaml · scoring.yaml · heat.yaml
prompts/         select_score.md · arbitration.md · deep_digest.md · cluster_merge.md
src/
  collectors/    rss · scholar · social（X/YouTube 官方 API）· web（政府/官媒列表与行业标准题录）· bridge（授权白名单 RSS 桥）· base
  normalize/     entities.py（实体抽取与事件聚类）
  score/         selector.py（预筛 + 启发式 + LLM 双评仲裁）
  heat/          engine.py（实时/周月榜 + 累积榜）
  render/        daily.py（Markdown / JSON / bundle.js）
  server.py      HTTP API v1 + 静态站
  mcp_server.py  MCP Server（6 tools / 5 resources / 1 prompt）
  cli.py         统一命令行入口
web/             index.html · style.css · app.js（零依赖前端）
docs/            methodology.md · sources-compliance.md · rss-bridges.md · social-channels.md · xmol-integration.md · mcp.md · github-setup.md
.github/workflows/ ci.yml · ingest.yml · daily.yml · pages.yml
tests/           test_pipeline.py · test_bridges.py · test_llm_scoring.py · test_mcp.py · test_social.py
```

## 开放接口

- **HTTP API**：`GET /api/v1/items?mode=selected|all&window=24h|7d&q=关键词`、`GET /api/v1/hot-topics`、`GET /api/v1/dailies/latest`、`GET /llms.txt`
- **MCP**：`search_items`、`get_item`、`hot_topics`、`cumulative_ranking`、`latest_daily`、`source_status`；资源 `cmr://daily/latest` 等；客户端配置见 [`docs/mcp.md`](docs/mcp.md) 与 `mcp.json.example`
- **GitHub Pages**：启用 `pages.yml` 后自动部署 `web/` 静态站

## 配置与凭据

复制 `.env.example` 为 `.env`（已忽略，不入库），按需填写：

| 变量 | 用途 |
|---|---|
| `OPENALEX_API_KEY` / `OPENALEX_EMAIL` | 提升 OpenAlex 检索额度 |
| `CMR_LLM_URL` / `CMR_LLM_KEY` / `CMR_LLM_MODEL` / `CMR_LLM_SECOND_MODEL` | OpenAI 兼容接口，启用双次独立打分与分歧仲裁；`CMR_LLM_TIMEOUT` 控制超时 |
| `CMR_WECHAT_BRIDGE_URLS` / `CMR_WECHAT_BRIDGE_TOKEN` | 已授权微信公众号白名单 RSS 桥 |
| `CMR_WECHAT_RSS_URLS` | RSSHub / WeWeRSS 微信公众号推送路由（多个逗号分隔） |
| `CMR_STANDARDS_FEED_URLS` | 国标委 / ISO / ASTM 标准公告 RSS 桥（可选） |
| `CMR_XMOL_BRIDGE_URLS` / `CMR_XMOL_BRIDGE_TOKEN` | X-MOL 公众号授权桥（可选） |
| `CMR_X_BRIDGE_URLS` / `CMR_X_BRIDGE_TOKEN` | X 白名单 List 桥 |
| `CMR_X_BEARER_TOKEN` / `CMR_YOUTUBE_API_KEY` | X API v2 与 YouTube Data API v3 官方热度流 |
| `CMR_SOCIAL_RSS_URLS` / `CMR_LINKEDIN_BRIDGE_URLS` | X / YouTube / LinkedIn RSSHub 授权桥 |
| `FEISHU_WEBHOOK` | 每日推送 Top5 热点到飞书群 |

在 GitHub 仓库 Settings → Secrets and variables → Actions 中配置同名 Secret 即可让定时任务生效。授权桥搭建见 [`docs/rss-bridges.md`](docs/rss-bridges.md)，海外社媒热度接入见 [`docs/social-channels.md`](docs/social-channels.md)。

## 定时任务

- `ingest.yml`：每 2 小时采集一次
- `daily.yml`：每天 UTC 00:00（北京时间 08:00）打分成刊并推送飞书
- `ci.yml`：PR/Push 跑单元测试、离线全链路与 MCP 冒烟测试
- `pages.yml`：部署静态站到 GitHub Pages

## 推送到自己的 GitHub

先在 GitHub 创建一个空仓库，然后：

```bash
bash scripts/push-to-github.sh https://github.com/<your-name>/<repo>.git
```

GitHub 授权（浏览器授权 / 细粒度 Token / SSH 密钥）与 Actions Secrets 配置见 [`docs/github-setup.md`](docs/github-setup.md)。

或手动：

```bash
git init && git add -A && git commit -m "feat: CMR Frontier Insights"
git branch -M main && git remote add origin <repo-url> && git push -u origin main
```

## 合规说明

仅做摘要、链接与署名，不全文转载付费正文；价格与上市公司信息仅作新闻线索，不构成投资建议；社媒与公众号通道仅使用官方 API 或授权白名单。详见 [`docs/sources-compliance.md`](docs/sources-compliance.md)。

## 方法论与许可

评分判据、热度公式与事件归并规则见 [`docs/methodology.md`](docs/methodology.md)。代码以 [MIT](LICENSE) 许可发布。
