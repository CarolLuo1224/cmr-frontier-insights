"""MCP Server（stdio JSON-RPC）：把同一份情报数据开放给 Agent。

对标 CBA Frontier Insights 的 MCP 接口：tools / resources / prompts 三类能力，
只读、零外部依赖，遵循 MCP 2024-11-05 协议子集。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .collectors.bridge import check_bridge
from .heat.engine import build_leaderboards, cumulative_ranking
from .models import Item
from .store import Store
from .util import load_dotenv, load_yaml

ROOT = Path(__file__).resolve().parents[1]
load_dotenv()
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "search_items",
        "description": "检索化学·材料·稀土情报条目，支持关键词、元素、来源区域、类别、语言、时间窗口与仅精选过滤。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "标题或摘要关键词（支持中英文）"},
                "element": {"type": "string", "description": "稀土元素符号，如 Nd、Dy、Tb、Ce"},
                "category": {"type": "string", "description": "paper|preprint|policy|industry|news|social|conference"},
                "region": {"type": "string", "description": "domestic|overseas"},
                "lang": {"type": "string", "description": "zh|en"},
                "selected_only": {"type": "boolean", "default": False},
                "hours": {"type": "integer", "default": 168},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "get_item",
        "description": "按条目 ID 或 DOI 获取单条情报的完整详情，含五维评分、证据等级、推荐理由、待核查标注与原文链接。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "doi": {"type": "string"}},
        },
    },
    {
        "name": "hot_topics",
        "description": "获取实时/周/月热点事件榜：多源独立报道归并、热度分、来源数、跨语种扩散标记。",
        "inputSchema": {
            "type": "object",
            "properties": {"board": {"type": "string", "enum": ["realtime", "weekly", "monthly"], "default": "realtime"}},
        },
    },
    {
        "name": "cumulative_ranking",
        "description": "获取近 7 天元素、材料、机理、机构、政策与价格标的的累积热度排名。",
        "inputSchema": {
            "type": "object",
            "properties": {"category": {"type": "string", "enum": ["element", "material", "mechanism", "institution", "policy", "company", "price_target"]}},
        },
    },
    {
        "name": "latest_daily",
        "description": "获取最新一期化学·材料·稀土前沿日报（Markdown 全文）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "source_status",
        "description": "查看信源通道与授权 RSS 桥的配置/连通状态，用于排查数据缺口。",
        "inputSchema": {"type": "object", "properties": {"check_bridges": {"type": "boolean", "default": False}}},
    },
]

RESOURCES = [
    {"uri": "cmr://daily/latest", "name": "最新日报", "description": "最新一期 Markdown 日报", "mimeType": "text/markdown"},
    {"uri": "cmr://hot-topics", "name": "热点榜", "description": "实时/周/月热点事件榜 JSON", "mimeType": "application/json"},
    {"uri": "cmr://cumulative", "name": "累积热度榜", "description": "元素/材料/机理等累积排名 JSON", "mimeType": "application/json"},
    {"uri": "cmr://items", "name": "情报条目", "description": "近 7 天全部条目 JSON", "mimeType": "application/json"},
    {"uri": "cmr://llms.txt", "name": "站点说明", "description": "供 LLM 阅读的开放接口说明", "mimeType": "text/plain"},
]

PROMPTS = [
    {
        "name": "daily_brief",
        "description": "基于当日精选条目与热点榜生成一份可核验的化学·材料·稀土晨报",
        "arguments": [{"name": "focus", "description": "关注方向，如 稀土永磁/固态电解质/催化", "required": False}],
    }
]


class MCPServer:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.db = self.data_dir / "cmr.sqlite3"

    def _items(self, hours: int = 168) -> list[Item]:
        if not self.db.exists():
            return []
        store = Store(self.db)
        try:
            return store.get_items(hours=hours)
        finally:
            store.close()

    def _json_text(self, obj: Any) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": json.dumps(obj, ensure_ascii=False, indent=2)}]}

    def _text(self, text: str) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}]}

    def _error(self, msg: str) -> dict[str, Any]:
        return {"isError": True, "content": [{"type": "text", "text": msg}]}

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "search_items":
            items = self._items(int(args.get("hours", 168)))
            q = str(args.get("q", "")).strip().lower()
            element = str(args.get("element", "")).strip()
            for key in ("category", "region", "lang"):
                if args.get(key):
                    items = [i for i in items if getattr(i, key) == args[key]]
            if args.get("selected_only"):
                items = [i for i in items if i.selected]
            if q:
                items = [i for i in items if q in (i.title + " " + i.summary + " " + i.source).lower()]
            if element:
                items = [i for i in items if element.lower() in [e.lower() for e in i.entities.get("elements", [])]]
            limit = max(1, min(100, int(args.get("limit", 20))))
            return self._json_text({"count": min(len(items), limit), "items": [i.to_dict() for i in items[:limit]]})

        if name == "get_item":
            item_id, doi = args.get("id"), args.get("doi")
            for it in self._items(hours=24 * 365):
                if (item_id and it.id == item_id) or (doi and doi.lower() in it.doi.lower()):
                    return self._json_text(it.to_dict())
            return self._error("未找到匹配条目")

        if name == "hot_topics":
            boards = build_leaderboards(self._items(hours=24 * 30))
            board = args.get("board", "realtime")
            return self._json_text({"board": board, "topics": boards.get(board, [])})

        if name == "cumulative_ranking":
            ranks = cumulative_ranking(self._items(hours=24 * 30))
            cat = args.get("category")
            return self._json_text({cat: ranks.get(cat, [])} if cat else ranks)

        if name == "latest_daily":
            latest = self.data_dir / "daily-latest.md"
            return self._text(latest.read_text(encoding="utf-8") if latest.exists() else "暂无日报，请先运行 python -m src pipeline。")

        if name == "source_status":
            cfg = load_yaml(ROOT / "config" / "sources.yaml")
            ua = cfg.get("user_agent", "CMR-Frontier-Insights/0.1")
            out = []
            for ch in cfg["channels"]:
                row = {"id": ch["id"], "name": ch["name"], "kind": ch["kind"],
                       "enabled": ch.get("enabled", False), "region": ch.get("region", "")}
                if args.get("check_bridges") and ch["kind"] == "rss_bridge":
                    row.update(check_bridge(ch, ua))
                out.append(row)
            return self._json_text({"channels": len(out), "enabled": sum(1 for c in out if c["enabled"]), "sources": out})

        return self._error(f"未知工具：{name}")

    def read_resource(self, uri: str) -> dict[str, Any]:
        if uri == "cmr://daily/latest":
            p = self.data_dir / "daily-latest.md"
            return {"contents": [{"uri": uri, "mimeType": "text/markdown",
                                  "text": p.read_text(encoding="utf-8") if p.exists() else ""}]}
        if uri == "cmr://llms.txt":
            return {"contents": [{"uri": uri, "mimeType": "text/plain", "text": (
                "# CMR Frontier Insights MCP\n\n"
                "化学·材料·稀土前沿动态：采集→归并→精选→成刊。\n"
                "工具：search_items / get_item / hot_topics / cumulative_ranking / latest_daily / source_status\n"
                "资源：cmr://daily/latest, cmr://hot-topics, cmr://cumulative, cmr://items, cmr://llms.txt\n"
            )}]}
        data: Any = None
        if uri == "cmr://hot-topics":
            data = build_leaderboards(self._items(hours=24 * 30))
        elif uri == "cmr://cumulative":
            data = cumulative_ranking(self._items(hours=24 * 30))
        elif uri == "cmr://items":
            data = [i.to_dict() for i in self._items(hours=168)]
        else:
            return {"error": f"未知资源：{uri}"}
        return {"contents": [{"uri": uri, "mimeType": "application/json",
                              "text": json.dumps(data, ensure_ascii=False, indent=2)}]}

    def get_prompt(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name != "daily_brief":
            return {"error": f"未知 Prompt：{name}"}
        focus = args.get("focus") or "稀土、先进材料与化学前沿"
        daily = (self.data_dir / "daily-latest.md")
        text = daily.read_text(encoding="utf-8") if daily.exists() else "（暂无日报）"
        return {
            "description": "生成可核验的化学·材料·稀土晨报",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        f"请基于以下日报，围绕「{focus}」写一份 300 字以内晨报，"
                        "要求：每条结论附来源链接；区分实验证实与计算预测；标注待核查项；不使用投资建议措辞。\n\n"
                        + text[:12000]
                    ),
                },
            }],
        }

    def handle(self, req: dict[str, Any]) -> dict[str, Any] | None:
        method = req.get("method", "")
        rid = req.get("id")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}, "prompts": {}},
                "serverInfo": {"name": "cmr-frontier-insights", "version": "0.2.0"},
            }}
        if method.startswith("notifications/"):
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": rid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            params = req.get("params") or {}
            try:
                result = self.call_tool(params.get("name", ""), params.get("arguments") or {})
                return {"jsonrpc": "2.0", "id": rid, "result": result}
            except Exception as exc:
                return {"jsonrpc": "2.0", "id": rid, "result": self._error(f"工具执行失败：{exc}")}
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"resources": RESOURCES}}
        if method == "resources/read":
            params = req.get("params") or {}
            return {"jsonrpc": "2.0", "id": rid, "result": self.read_resource(params.get("uri", ""))}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"prompts": PROMPTS}}
        if method == "prompts/get":
            params = req.get("params") or {}
            return {"jsonrpc": "2.0", "id": rid, "result": self.get_prompt(params.get("name", ""), params.get("arguments") or {})}
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_stdio(data_dir: str | Path) -> None:
    server = MCPServer(data_dir)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = server.handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser("cmr-mcp", description="CMR Frontier Insights MCP Server (stdio)")
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    args = parser.parse_args()
    serve_stdio(args.data_dir)


if __name__ == "__main__":
    main()
