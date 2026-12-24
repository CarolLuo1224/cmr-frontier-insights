# MCP Server 接入说明

把 `cmr-frontier-insights` 的同一份情报数据直接暴露给 Claude、Cursor、WorkBuddy 等支持 MCP 的 Agent，无需额外后端。

## 启动

```bash
cd cmr-frontier-insights
python -m src pipeline --offline   # 先生成 data/ 产物
python -m src mcp                  # stdio JSON-RPC，协议版本 2024-11-05
```

## 客户端配置

参考 `mcp.json.example`，把 `cwd` 与 `--data-dir` 改成你的实际路径：

```json
{
  "mcpServers": {
    "cmr-frontier-insights": {
      "command": "python",
      "args": ["-m", "src", "mcp", "--data-dir", "<你的仓库>/data"],
      "cwd": "<你的仓库>"
    }
  }
}
```

WorkBuddy 用户可写入 `~/.workbuddy/mcp.json` 的 `mcpServers`，并在连接器管理页点击「信任」启用。

## Tools

| 工具 | 用途 | 主要参数 |
|---|---|---|
| `search_items` | 检索条目 | `q`, `element`, `category`, `region`, `lang`, `selected_only`, `hours`, `limit` |
| `get_item` | 按 ID 或 DOI 取详情（含五维评分与推荐理由） | `id`, `doi` |
| `hot_topics` | 实时/周/月热点事件榜 | `board` |
| `cumulative_ranking` | 元素/材料/机理/机构/政策累积榜 | `category` |
| `latest_daily` | 最新日报 Markdown | 无 |
| `source_status` | 信源与授权桥状态 | `check_bridges` |

## Resources

`cmr://daily/latest`、`cmr://hot-topics`、`cmr://cumulative`、`cmr://items`、`cmr://llms.txt`。

## Prompts

`daily_brief`：基于当日精选生成带来源链接、区分实验与计算、标注待核查项的晨报，可选 `focus` 参数。

## 协议兼容性

实现 `initialize`、`notifications/initialized`、`ping`、`tools/list`、`tools/call`、`resources/list`、`resources/read`、`prompts/list`、`prompts/get`，返回标准 JSON-RPC 2.0 帧；未知方法返回 `-32601`。只读、无写操作、无网络外呼（除 `source_status(check_bridges=true)` 主动自检桥地址）。
