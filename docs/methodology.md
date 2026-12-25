# 方法论：从采集到成刊

对标 CBA Frontier Insights 的四段流水线，按化学·材料·稀土的学科逻辑重定义判据。

## 1. 采集（Collect）

`config/sources.yaml` 是唯一信源注册表，字段包括 `kind`、`region`、`lang`、`weight`、`interval_min`、`compliance`。支持 8 类采集器：

| kind | 实现 | 典型来源 |
|---|---|---|
| `rss` | `src/collectors/rss.py` | Nature Chemistry / Nature Materials RSS（RSS 1.0/2.0、Atom） |
| `crossref` / `arxiv` / `scholar` | `src/collectors/scholar.py` | Angew、ChemRxiv、arXiv、OpenAlex |
| `html_links` / `cninfo` / `ac_rei` | `src/collectors/web.py` | 工信部、商务部、科学网、中稀协价格指数、巨潮公告 |
| `rss_bridge` | `src/collectors/bridge.py` | 已授权微信公众号 / X 白名单 List / 官方更新桥 |

单通道异常被隔离，不影响其他信源；429/503 自动指数退避重试。

> **展示口径**：`config/sources.yaml` 的明细不进入公开 `web/data/bundle.js`，而是单独生成 `web/data/registry.js`。前端默认不渲染「信源注册表」入口与 DOM；站主可用管理口令解锁（URL 加 `?owner=1` 或按 `Ctrl+Shift+O`），解锁后按需加载 `registry.js`。这是展示层隐藏，并非服务端鉴权：公开仓库与公开 Pages 上的原始文件仍可被直接访问，需要严格保密请改为私有后端或私有仓库。修改口令：更新 `web/app.js` 中 `OWNER_HASH` 为 `ownerHash("新口令")` 的值。

## 2. 收录与归并（Normalize & Cluster）

- `src/normalize/entities.py` 从标题与摘要中抽取：17 种稀土元素、16 类材料体系、8 类机理、5 类政策、14 家机构，并识别 DOI；
- 事件主键 `event_key` 由 `DOI + 元素/材料/政策实体 + 标题词袋` 组合生成，使中英文不同来源对同一事件的报道归并为一个事件簇；
- SQLite 按 `sha1(source_id|link|title)` 去重，DOI 可后补。

## 3. 精选评分（Select & Score）

先做规则预筛（相关性、文本长度、标题黑名单、无数据公告），再走五维评分（0–100，权重见 `config/scoring.yaml`）：

| 维度 | 权重 | 化学/材料/稀土判据 |
|---|---|---|
| 实质份量 | 0.25 | 性能提升幅度、对照组与误差棒、可重复性与放大条件 |
| 信息增量 | 0.20 | 相对文献与材料数据库是否为新体系、新机制或新数据 |
| 证据强度 | 0.25 | 同行评审实验 > 预印本 > 会议摘要 > 企业宣称；**实验证实与 DFT/ML 计算预测必须区分** |
| 机制信息量 | 0.15 | 4f 电子与晶场、缺陷/界面/离子输运、构效关系与反应路径 |
| 可迁移性与影响面 | 0.15 | 元素替代、工艺兼容、供应链可行性与下游撬动 |

**双次独立打分与仲裁**：配置 `CMR_LLM_URL` / `CMR_LLM_KEY` 后，以「严谨审稿人」与「产业分析员」两个视角分别独立打分（支持 `CMR_LLM_SECOND_MODEL` 指定不同模型）；总分按配置权重重算以防算术偏差；分差 > `arbitration_delta`（默认 15）时调用 `prompts/arbitration.md` 只复核分歧最大的两个维度，并强制标注 `needs_verification: true`。LLM 不可用时自动降级启发式评分，全链路不中断。评分审计信息存于 `score_details`。

硬性规则：阴性结果与失败试验照常评价；无数据的扩产、签约、战略合作、营销稿总分不高于 45；政策文号、总量指标、出口管制清单、价格指数异动属事实性事件，按来源权威性评价。

## 4. 热度与成刊（Heat & Publish）

`config/heat.yaml` 定义热度公式：

```
Heat = Σ(来源权重 × 类别权重 × 区域权重 × e^(-ln2·Δt/半衰期) × (1+政策/价格冲击加成))
       × (1 + 跨语种扩散加成) × (1 + 0.15 × (独立信源数 - 1))
```

- 实时榜要求 ≥2 个独立信源；周/月榜同口径滚动；累积榜逐日记录近 7 天元素/材料/机理/机构/政策/价格标的排名；
- `src/render/daily.py` 产出 `daily-YYYY-MM-DD.md`、`daily-latest.md`、`items.json`、`hot.json`、`cumulative.json` 与前端数据包 `bundle.js`；
- 同一份数据通过只读 HTTP API v1、MCP Server、静态站对外开放。
