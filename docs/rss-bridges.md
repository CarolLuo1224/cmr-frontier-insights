# 授权白名单 RSS 桥接入指南

本项目的 `rss_bridge` 采集器**只消费用户本人已授权或自有账号的 RSS 桥**，不绕过平台风控、不抓取全量内容。所有凭据放在 `.env`，不写入 `config/sources.yaml`。

## 1. 微信公众号白名单桥

推荐路径（任选其一）：

1. **WeWeRSS（自建）**：部署 WeWeRSS 并登录你自己的微信读书/公众号源，订阅 15–20 个经过筛选的账号（如「中国稀土行业协会」「稀土在线」「新材料在线」「中国科学报」「高分子科学前沿」「材料人」等），打开其 RSS 输出。
2. **自建订阅桥**：以已授权的企业主体或公众号运营者身份，用官方接口/授权导出生成 RSS 2.0。
3. **第三方授权 RSS 服务**：仅使用明确提供公众号 RSS 且你拥有订阅权限的服务商。

配置：

```bash
cp .env.example .env
# .env 中填入桥地址（多个用英文逗号分隔）与访问令牌
CMR_WECHAT_BRIDGE_URLS=https://bridge.example.com/feeds/wechat/rss,https://bridge.example.com/feeds/wechat2/rss
CMR_WECHAT_BRIDGE_TOKEN=your-private-token
```

在 `config/sources.yaml` 中设置 `wechat_whitelist.enabled: true`，并填写白名单账号（可选，用于桥返回多账号时二次过滤）：

```yaml
allow_accounts: [中国稀土行业协会, 稀土在线, 新材料在线, 中国科学报]
allow_keywords: [稀土, 材料, 化学, 催化, 电池, 磁体]
```

条目会标注来源为 `微信公众号白名单 RSS 桥 · <账号名>`，并保留原文链接。

## 2. X（Twitter）白名单 List 桥

推荐路径：

1. **X API v2 官方 Lists**：创建私密 List，只加期刊官方号、PI、产业链分析师（30–80 个账号），用 `GET /2/lists/:id/tweets` 拉回后由一个小服务转成 RSS 2.0（字段映射：`title` = 推文首句、`link` = `https://x.com/<user>/status/<id>`、`author` = `@<username>`、`pubDate` = `created_at`）。
2. **授权 RSS 桥**：使用你已授权的转换服务，把同一个白名单 List 输出为 RSS。

```bash
CMR_X_BRIDGE_URLS=https://bridge.example.com/feeds/x-list/rss
CMR_X_BRIDGE_TOKEN=your-private-token
```

在 `sources.yaml` 中启用 `x_whitelist` 并填写 `allow_authors: ["@NatureChem", "@NatureMaterials", "@MPMaterials"]`。

## 3. 桥地址协议约定

- 返回标准 RSS 2.0 / RSS 1.0 / Atom；
- 必填 `<title>` 与 `<link>`，建议 `<pubDate>`、`<description>`、`<author>`（或 `<dc:creator>`）；
- 鉴权支持 `Authorization: Bearer <token>` 或 `?token=<token>`，在 `sources.yaml` 中通过 `auth_header` / `auth_query_param` 指定；
- 多桥地址可写在 `urls_env` 对应环境变量，逗号分隔，按 link 去重。

## 4. 自检

```bash
python -m src bridge --check
```

输出每个桥通道的配置状态、令牌是否就绪与条目数，不会写入数据库。

## 5. 合规边界

- 只做标题、摘要、原文链接与署名，不全文转载付费或受版权保护正文；
- 不把桥令牌提交到 Git；`.env` 已在 `.gitignore` 中；
- 价格与上市公司相关内容仅作新闻线索，不构成投资建议；
- 若桥服务商条款禁止再分发，请仅用于个人内部研究。
