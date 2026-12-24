"""通用工具：零外部依赖的 YAML 子集解析、HTTP、RSS/Atom、日期与文本清洗。"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

UTC = dt.timezone.utc


def load_dotenv(path: str | Path | None = None) -> None:
    """加载项目 .env（不覆盖已有环境变量），零依赖。"""
    p = Path(path) if path else Path(__file__).resolve().parents[1] / ".env"
    if not p.exists():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def now_utc() -> dt.datetime:
    return dt.datetime.now(UTC)


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()


def clean_html(text: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        d = email.utils.parsedate_to_datetime(value)
        return d.astimezone(UTC) if d.tzinfo else d.replace(tzinfo=UTC)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            d = dt.datetime.strptime(value[: len(fmt) + 6], fmt)
            return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
        except Exception:
            try:
                d = dt.datetime.strptime(value, fmt)
                return d.replace(tzinfo=UTC)
            except Exception:
                continue
    return None


def http_get(url: str, params: dict | None = None, timeout: int = 20,
             headers: dict | None = None, data: bytes | None = None,
             method: str | None = None) -> bytes:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req_headers = {"Accept": "*/*", "User-Agent": "CMR-Frontier-Insights/0.1"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers,
                                 method=method or ("POST" if data is not None else "GET"))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503) and attempt < 2:
                import time
                wait = min(5.0, float(exc.headers.get("Retry-After", 2 ** attempt)))
                time.sleep(wait)
                continue
            raise


def http_get_json(url: str, **kwargs) -> Any:
    return json.loads(http_get(url, **kwargs).decode("utf-8", "replace"))


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def parse_rss(content: bytes) -> list[dict[str, Any]]:
    """解析 RSS 2.0 / RSS 1.0 (RDF) / Atom，返回 [{title, link, summary, published}]。"""
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return []
    items: list[dict[str, Any]] = []
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue

        def pick(*names: str) -> str:
            for child in node:
                if _local(child.tag) in names:
                    if child.text and child.text.strip():
                        return child.text.strip()
                    href = child.attrib.get("href")
                    if href:
                        return href
            for k, v in node.attrib.items():
                if _local(k) in ("about", "id") and v:
                    return v
            return ""

        items.append({
            "title": clean_html(pick("title")),
            "link": pick("link", "guid", "id"),
            "summary": clean_html(pick("description", "summary", "content", "encoded")),
            "published": pick("pubDate", "published", "updated", "date"),
            "author": clean_html(pick("author", "creator", "name")),
        })
    return items


# ---------- 极简 YAML 子集解析（支持本项目的映射、列表、行内流映射/流列表） ----------

def _strip_comment(line: str) -> str:
    single = double = False
    out = []
    for ch in line:
        if ch == "'" and not double:
            single = not single
        elif ch == '"' and not single:
            double = not double
        elif ch == "#" and not single and not double:
            break
        out.append(ch)
    return "".join(out).rstrip()


def _split_kv(text: str) -> tuple[str | None, str]:
    single = double = False
    for i, ch in enumerate(text):
        if ch == "'" and not double:
            single = not single
        elif ch == '"' and not single:
            double = not double
        elif ch == ":" and not single and not double and (i + 1 == len(text) or text[i + 1] in " \t"):
            return text[:i].strip(), text[i + 1:].strip()
    return None, ""


def _split_flow(text: str) -> list[str]:
    parts, buf, depth, single, double = [], [], 0, False, False
    for ch in text:
        if ch == "'" and not double:
            single = not single
        elif ch == '"' and not single:
            double = not double
        elif not single and not double and ch in "[{":
            depth += 1
        elif not single and not double and ch in "]}":
            depth -= 1
        elif not single and not double and ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def _scalar(text: str) -> Any:
    s = text.strip()
    if s.startswith("{") and s.endswith("}"):
        result = {}
        for part in _split_flow(s[1:-1]):
            k, v = _split_kv(part)
            if k is not None:
                result[_scalar(k)] = _scalar(v)
        return result
    if s.startswith("[") and s.endswith("]"):
        return [_scalar(p) for p in _split_flow(s[1:-1])]
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s


def _tokenize(text: str) -> list[tuple[int, str]]:
    out = []
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        out.append((indent, line.strip()))
    return out


def _parse_block(tokens: list[tuple[int, str]], pos: int, indent: int) -> tuple[Any, int]:
    if pos >= len(tokens):
        return None, pos
    if tokens[pos][1].startswith("- "):
        return _parse_list(tokens, pos, indent)
    return _parse_map(tokens, pos, indent)


def _parse_map(tokens: list[tuple[int, str]], pos: int, indent: int) -> tuple[dict, int]:
    result: dict = {}
    while pos < len(tokens) and tokens[pos][0] == indent and not tokens[pos][1].startswith("- "):
        key, val = _split_kv(tokens[pos][1])
        if key is None:
            pos += 1
            continue
        pos += 1
        if val != "":
            result[key] = _scalar(val)
        elif pos < len(tokens) and tokens[pos][0] > indent:
            child, pos = _parse_block(tokens, pos, tokens[pos][0])
            result[key] = child
        else:
            result[key] = None
    return result, pos


def _parse_list(tokens: list[tuple[int, str]], pos: int, indent: int) -> tuple[list, int]:
    result: list = []
    while pos < len(tokens) and tokens[pos][0] == indent and tokens[pos][1].startswith("- "):
        body = tokens[pos][1][2:].strip()
        pos += 1
        if body.startswith("{"):
            result.append(_scalar(body))
            continue
        key, val = _split_kv(body)
        if key is None:
            result.append(_scalar(body))
            continue
        item: dict = {}
        if val != "":
            item[key] = _scalar(val)
        elif pos < len(tokens) and tokens[pos][0] > indent:
            child, pos = _parse_block(tokens, pos, tokens[pos][0])
            item[key] = child
        if pos < len(tokens) and tokens[pos][0] > indent:
            extra, pos = _parse_block(tokens, pos, tokens[pos][0])
            if isinstance(extra, dict):
                item.update(extra)
            else:
                item["_value"] = extra
        result.append(item)
    return result, pos


def load_yaml(path: str | Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except ImportError:
        tokens = _tokenize(text)
        if not tokens:
            return {}
        value, _ = _parse_block(tokens, 0, tokens[0][0])
        return value
