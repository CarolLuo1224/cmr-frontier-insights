# 海外社媒热度通道接入指南（X / YouTube / LinkedIn）

本项目的社媒通道定位是**热度信号层**：抓公开讨论与互动量，驱动实时/周/月热点榜和「其余动态一览」，**不进入精选**（精选只来自同行评审论文、政策文件、权威产业信息）。这样既捕捉海外热度，又不会让转发和短评稀释证据质量。

链路已实现于 `src/collectors/social.py` + `src/collectors/bridge.py`，4 条通道默认 `enabled: false`，按下面任一路径启用即可。

---

## 先理解你的网络条件

本机实测：`x.com`、`api.x.com`、`youtube.com`、`googleapis.com`、`rsshub.app` 均不可直连，`linkedin.com` 仅返回跳转。因此有两条可行路线：

| 路线 | 适用场景 | 成本 |
|---|---|---|
| **A. GitHub Actions 云端跑官方 API** | 最推荐。GitHub 托管 runner 可直连海外，只需在仓库 Secrets 填 Key | 免费额度内为 0 |
| **B. ToDesk 外网机器跑 RSSHub / 采集器** | 想在自己的外网环境聚合，或需要 LinkedIn 等无免费 API 的平台 | 需一台常开外网机器 |

> 若本机配置了代理，在 `.env` 填 `HTTPS_PROXY=http://127.0.0.1:端口` 后，`http_get` 会自动走代理，本机也能直接跑这些通道。

---

## 路线 A：官方 API（推荐，配合 GitHub Actions Secrets）

### 1. X / Twitter（X API v2）

1. 登录 https://developer.x.com（或新版 https://console.x.com）→ 接受开发者协议 → 创建 Project 与 App。
   - 若要求填写 **"Describe all of your use cases of X's data and API"**，可直接粘贴下面这段（只读、公开数据、聚合热度，避免 `scraping` / `bulk` / `resale` / `AI training` 等敏感词）：

   > We operate a research intelligence digest for chemistry, materials science, and rare-earth policy. We use the X API v2 in app-only read mode to retrieve public posts mentioning scientific terms, journal names, and critical-mineral topics, together with public engagement counts (likes, reposts, replies, quotes). These signals are aggregated into a topic heat ranking alongside academic publications and official policy notices, so readers can see which research topics are gaining attention. We do not post on behalf of users, do not collect or store personal profile data, do not display full tweet archives, do not sell or redistribute raw X data, and respect all rate limits, robots directives, and the X Developer Policy. Each displayed item links back to the original public post with attribution.

   - 若输入框有字数限制，用精简版：`Read-only app-only access to public posts about chemistry, materials science and rare-earth topics; aggregate engagement metrics into a topic heat ranking for a research digest. No posting, no personal data storage, no resale or redistribution of raw data, full compliance with the X Developer Policy and rate limits.`
2. 在 App 的 **Keys and tokens** 标签页生成 **Bearer Token**（只需要 Bearer，不需要 OAuth 1.0a / Access Token）。它只显示一次，立刻复制。
   - 外观：一串以 `AAAAAAAAAAAAAAAAAAAAA` 开头的超长字母数字串（通常 100+ 字符），**不含 `Bearer ` 前缀**。
   - 注意：X API 现为按量计费，读取推文需在 Console → Billing 充值额度（约 $0.005/条），否则会返回 `402 CreditsDepleted` 或 `403 client-not-enrolled`；建议设置月支出上限。
3. 在 GitHub 仓库 **Settings → Secrets and variables → Actions → Secrets（不是 Variables 标签）→ New repository secret** 添加 `CMR_X_BEARER_TOKEN`，Secret 栏只粘贴纯 Token。
4. 编辑 `config/sources.yaml` 中 `x_api_v2` 的 `enabled: true` 并推送。

> `ingest.yml` 与 `daily.yml` 已把这些 Secrets 注入为同名环境变量，无需再改工作流。Secrets 加密存储且不会回显到日志；Variables 是明文，切勿把 Token / API Key 放进去。

两种模式二选一：
- **关键词流**（默认）：`query: "(rare earth OR neodymium OR ...) lang:en -is:retweet"`，抓近 7 天公开推文；
- **白名单 List**（更干净）：先在外网用 X 网页建一个 List（期刊官方号、PI、稀土分析师、MP Materials/Lynas 等），把 List ID 填到 `list_id`，删掉 `query`。

互动量（`public_metrics`：转推/赞/回复/引用）会写入条目摘要，供热度引擎加权。

### 2. YouTube（Data API v3）

1. 打开 https://console.cloud.google.com → 新建项目 → **API 和服务 → 库** 启用 **YouTube Data API v3** → **API 和服务 → 凭据 → 创建凭据 → API 密钥**。
   - 外观：以 `AIza` 开头的约 39 位字母数字串（可含 `-`、`_`），例如 `AIza...`；不要复制「OAuth 2.0 客户端 ID」里那串 `xxx.apps.googleusercontent.com`。
   - 免费配额 10,000 units/天，本通道每小时检索一次（search.list 100 units/次）约 2,400 units/天，额度内足够。
2. 在 Actions Secrets 添加 `CMR_YOUTUBE_API_KEY`，Secret 栏只粘贴纯 Key。
3. 将 `youtube_api` 的 `enabled: true` 并推送。

默认按 `query` 抓最新公开视频并补 `statistics`（播放/点赞/评论数）；若只跟特定机构频道，可加 `channel_id` 限定。免费配额 10,000 units/天，按每 60 分钟轮询一次足够。

### 3. LinkedIn

LinkedIn 没有面向个人开发者的免费公开内容 API（Company Pages / Marketing API 需企业验证与 OAuth 授权）。**建议走路线 B 的 RSSHub 桥**，只跟白名单公司页与行业人物，不做全量抓取。

---

## 路线 B：ToDesk 外网机器部署 RSSHub（一次覆盖三家）

> **实测结论**：公共 RSSHub 实例（如 `rsshub.app`、`rsshub.rssforever.com`）的 X / Twitter 路由返回 503，因为该路由需要实例配置 `TWITTER_AUTH_TOKEN`，公共实例通常不开放。因此**必须自建 RSSHub**，配置自己的 cookie 令牌；这与 X API 的 Bearer Token 是两套凭据，不需要为 X API 充值。

### 1. 在 ToDesk 外网机器启动 RSSHub

已提供一键部署文件 `deploy/rsshub/docker-compose.yml`：

```bash
cd deploy/rsshub
cp .env.example .env     # 填写 TWITTER_AUTH_TOKEN
docker compose up -d
```

`TWITTER_AUTH_TOKEN` 获取方式：浏览器登录 `x.com` → F12 → **Application → Cookies → https://x.com** → 找到 `auth_token` → 只复制它的 **Value**（一长串十六进制，不带 `auth_token=` 前缀）。

- **务必用专用小号**：该值等同于账号登录凭据，泄露后他人可代你操作账号；不要放进 Git 仓库。
- 若宿主机需代理才能访问 `x.com`，取消 compose 文件中 `PROXY_URI` / `PROXY_URL_REGEX` 两行注释并填写实际代理地址。
- 多账号可用逗号分隔多个 `auth_token`，降低限流吃掉单个 token 的风险；token 失效时重新获取并 `docker compose restart`。

### 2. 生成订阅地址（把 `<...>` 换成实际 ID）

```text
X 白名单 List:      http://<外网机器IP>:1200/x/list/<list_id>
X 用户时间线:       http://<外网机器IP>:1200/x/user/<username>
YouTube 频道:       http://<外网机器IP>:1200/youtube/channel/<channel_id>
LinkedIn 公司页:    http://<外网机器IP>:1200/linkedin/company/<company_id>
```

浏览器打开地址确认返回的是 XML/RSS 而非错误页，再填进 GitHub Actions 的 **Secrets**：

```text
CMR_SOCIAL_RSS_URLS = http://<外网机器IP>:1200/x/list/<list_id>,http://<外网机器IP>:1200/youtube/channel/<channel_id>
CMR_LINKEDIN_BRIDGE_URLS = http://<外网机器IP>:1200/linkedin/company/<company_id>
```

`social_rsshub` 通道已默认 `enabled: true`，Secret 为空时会自动安全跳过；填入地址后下一次定时任务即开始抓取。若要用独立的 X 白名单桥，再把 `x_whitelist` / `linkedin_bridge` 的 `enabled` 改为 `true`。

### 如果本机连不上外网机器的 RSSHub

把**整条采集流水线**放到 ToDesk 外网机器上运行：

```bash
git clone https://github.com/<用户名>/cmr-frontier-insights.git
cd cmr-frontier-insights
cp .env.example .env   # 填好桥地址与令牌
python -m src pipeline --hours 168
```

采集产物 `data/` 与 `web/data/bundle.js` 可定时同步回 GitHub，由 Pages 发布。这样彻底绕开本机网络限制；此时 GitHub Actions 里的 `ingest.yml` 建议设 `workflow_dispatch` 手动触发，避免两处重复采集。

---

## 热度口径与去重

- `config/heat.yaml` 中 `kind_weights.social = 0.7`，社媒信号低于政策（1.5）与论文（1.2），只做放大不做主导。
- 进实时榜仍需 **≥2 个独立信源**；一条推文 + 一篇论文 + 一次价格异动会归并成同一事件，双语扩散额外 ×1.5。
- RSSHub 桥通道启用了 `allow_keywords` 二次过滤，避免把泛娱乐内容带进库。
- 白名单账号与授权桥的合规要求见 `docs/rss-bridges.md`；不要抓取登录墙后内容，不要绕过平台速率限制。

## 自检命令

```bash
python -m src bridge --check          # 查看各 RSS 桥地址与令牌配置状态
python -m src pipeline --hours 72     # 联网跑通全链路
```
