"""精选打分：规则预筛 + 五维启发式评分；配置 LLM 后执行双次独立打分与分歧仲裁。"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from ..models import Item
from ..util import http_get, load_dotenv, load_yaml

ROOT = Path(__file__).resolve().parents[2]
load_dotenv()
SCORING = load_yaml(ROOT / "config" / "scoring.yaml")
PROMPT = (ROOT / "prompts" / "select_score.md").read_text(encoding="utf-8")
ARBITRATION_PROMPT = (ROOT / "prompts" / "arbitration.md").read_text(encoding="utf-8")
log = logging.getLogger("cmr.score")

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|倍|℃|K|MPa|GPa|mAh/g|Wh/kg|ppm|吨|亿元)")
VERIFY_HINTS = ["待核查", "尚待", "未公开", "尚未", "付费墙", "未经同行评审", "口径"]
EVIDENCE_LEVELS = {
    "peer_reviewed_experiment", "preprint", "conference_abstract",
    "company_claim", "policy_document", "market_data",
}
DIM_IDS = [d["id"] for d in SCORING["dimensions"]]
WEIGHTS = {d["id"]: float(d["weight"]) for d in SCORING["dimensions"]}


def prefilter(item: Item) -> tuple[bool, str]:
    pf = SCORING["prefilter"]
    text = f"{item.title} {item.summary}"
    if item.relevance < pf["min_relevance_score"]:
        return False, "相关性不足"
    if len(text) < pf["min_title_or_summary_chars"]:
        return False, "文本过短"
    for pat in pf["drop_title_patterns"]:
        if pat.lower() in item.title.lower():
            return False, f"命中标题黑名单:{pat}"
    for pat in pf["drop_if_no_data_patterns"]:
        if pat in item.title and not NUMBER_RE.search(text):
            return False, f"无数据公告:{pat}"
    return True, "pass"


def heuristic_score(item: Item) -> dict[str, Any]:
    text = f"{item.title} {item.summary}"
    dims = {
        "substance": 45 + min(45, 12 * len(NUMBER_RE.findall(text))),
        "novelty": min(95, 40 + 10 * len(item.entities.get("materials", [])) + 8 * len(item.entities.get("mechanisms", []))),
        "evidence": 55,
        "mechanism": 35 + 12 * len(item.entities.get("mechanisms", [])),
        "transferability": 40 + 10 * len(item.entities.get("elements", [])) + 8 * len(item.entities.get("institutions", [])),
    }
    evidence_level = "company_claim"
    if item.category == "policy":
        evidence_level = "policy_document"
        dims["evidence"] = 88
        dims["substance"] = max(dims["substance"], 75)
    elif item.category == "preprint":
        evidence_level = "preprint"
        dims["evidence"] = 65
    elif item.doi and item.category == "paper":
        evidence_level = "peer_reviewed_experiment"
        dims["evidence"] = 85
    elif item.category == "industry":
        evidence_level = "company_claim"
        dims["evidence"] = 50
    bonus = SCORING["evidence_bonus"]
    if evidence_level in bonus:
        dims["evidence"] += bonus[evidence_level]
    if any(k in text for k in ("开源", "数据可用", "代码", "open source", "dataset")):
        dims["evidence"] += bonus["includes_raw_data_or_code"]
    if item.entities.get("elements") and ("Dy" in item.entities["elements"] or "Tb" in item.entities["elements"] or "Nd" in item.entities["elements"]):
        dims["transferability"] += bonus["strategic_element_trigger"]
    for k in dims:
        dims[k] = float(max(0, min(100, round(dims[k], 1))))
    weighted = weighted_sum(dims)
    needs_verification = any(h in text for h in VERIFY_HINTS) or item.category in ("preprint", "industry")
    reason = _recommendation_reason(item, dims, needs_verification)
    return {
        "dimensions": dims, "weighted_score": weighted, "evidence_level": evidence_level,
        "needs_verification": needs_verification, "recommendation_reason": reason,
    }


def weighted_sum(dims: dict[str, Any]) -> float:
    """以 config/scoring.yaml 的权重重算总分，避免 LLM 算术偏差。"""
    return round(sum(float(dims.get(k, 0)) * WEIGHTS[k] for k in DIM_IDS), 1)


def _recommendation_reason(item: Item, dims: dict, needs_verification: bool) -> str:
    nums = list(dict.fromkeys(NUMBER_RE.findall(f"{item.title} {item.summary}")))[:2]
    anchor = "、".join(nums) if nums else "核心机制与实验设计"
    tail = "相关口径与原始数据仍需回原文核验" if needs_verification else "证据链相对完整，可据此核对细节"
    return f"{anchor}是打开原文最值得核验的证据节点；{tail}。"


def llm_enabled() -> bool:
    return bool(os.getenv("CMR_LLM_URL") and os.getenv("CMR_LLM_KEY"))


def _extract_json(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None


def _llm_call(system: str, user: str, temperature: float,
              model: str | None = None) -> dict | None:
    url = os.getenv("CMR_LLM_URL", "")
    key = os.getenv("CMR_LLM_KEY", "")
    if not url or not key:
        return None
    use_model = model or os.getenv("CMR_LLM_MODEL", "gpt-4o-mini")
    timeout = int(os.getenv("CMR_LLM_TIMEOUT", "60"))
    body = json.dumps({
        "model": use_model, "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }).encode("utf-8")
    try:
        resp = http_get(url, data=body, timeout=timeout,
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        content = json.loads(resp.decode("utf-8"))["choices"][0]["message"]["content"]
        return _extract_json(content)
    except Exception as exc:
        log.warning("LLM 调用失败 (%s): %s", use_model, exc)
        return None


def _normalize_score(raw: dict, fallback: dict[str, Any]) -> dict[str, Any]:
    """校验 LLM 输出并按需补齐，按配置权重重算加权分。"""
    dims = raw.get("dimensions") or {}
    if not isinstance(dims, dict):
        dims = {}
    merged: dict[str, float] = {}
    for k in DIM_IDS:
        try:
            merged[k] = float(max(0, min(100, float(dims.get(k, fallback["dimensions"][k])))))
        except (TypeError, ValueError):
            merged[k] = float(fallback["dimensions"][k])
    evidence = raw.get("evidence_level")
    if evidence not in EVIDENCE_LEVELS:
        evidence = fallback["evidence_level"]
    reason = str(raw.get("recommendation_reason") or "").strip()
    if not reason:
        reason = fallback["recommendation_reason"]
    needs_verify = bool(raw.get("needs_verification", False)) or fallback["needs_verification"]
    return {
        "dimensions": merged,
        "weighted_score": weighted_sum(merged),
        "evidence_level": evidence,
        "needs_verification": needs_verify,
        "recommendation_reason": reason,
    }


def arbitrate(item: Item, a: dict, b: dict, payload: str) -> dict[str, Any]:
    """仅复核分歧最大的两个维度，其余维度取均值，按配置权重重算总分。"""
    diffs = sorted(((abs(a["dimensions"][k] - b["dimensions"][k]), k) for k in DIM_IDS), reverse=True)
    disputed = [k for _, k in diffs[:2]]
    user = (
        f"{payload}\n\n"
        f"视角 A（严谨审稿人）：{json.dumps({k: a['dimensions'][k] for k in disputed}, ensure_ascii=False)}\n"
        f"视角 B（产业分析员）：{json.dumps({k: b['dimensions'][k] for k in disputed}, ensure_ascii=False)}\n"
        f"待仲裁维度：{','.join(disputed)}"
    )
    raw = _llm_call(ARBITRATION_PROMPT, user, 0.0)
    result = dict(a)
    result["dimensions"] = {k: (a["dimensions"][k] + b["dimensions"][k]) / 2 for k in DIM_IDS}
    if raw and isinstance(raw.get("dimensions"), dict):
        for k in disputed:
            val = raw["dimensions"].get(k)
            if val is None:
                continue
            try:
                result["dimensions"][k] = float(max(0, min(100, float(val))))
            except (TypeError, ValueError):
                pass
        if raw.get("recommendation_reason"):
            result["recommendation_reason"] = str(raw["recommendation_reason"]).strip()
        if raw.get("rationale"):
            result["arbitration_rationale"] = str(raw["rationale"]).strip()
    result["dimensions"] = {k: round(v, 1) for k, v in result["dimensions"].items()}
    result["weighted_score"] = weighted_sum(result["dimensions"])
    result["needs_verification"] = True
    result["arbitrated_dimensions"] = disputed
    return result


def _payload(item: Item) -> str:
    return (
        f"标题：{item.title}\n摘要：{item.summary}\n来源：{item.source}\n"
        f"类别：{item.category}\n实体：{json.dumps(item.entities, ensure_ascii=False)}"
    )


def score_item(item: Item) -> Item:
    ok, reason = prefilter(item)
    if not ok:
        item.selected = False
        item.score = 0
        item.score_details = {"method": "prefilter_rejected", "reason": reason}
        return item

    base = heuristic_score(item)
    primary = base
    details: dict[str, Any] = {"method": "heuristic", "dimensions": base["dimensions"]}
    if llm_enabled():
        payload = _payload(item)
        model_a = os.getenv("CMR_LLM_MODEL", "gpt-4o-mini")
        model_b = os.getenv("CMR_LLM_SECOND_MODEL") or model_a
        raw_a = _llm_call(PROMPT, payload + "\n请以严谨审稿人视角打分。", 0.1, model_a)
        raw_b = _llm_call(PROMPT, payload + "\n请以产业分析员视角打分。", 0.4, model_b)
        a = _normalize_score(raw_a, base) if raw_a else None
        b = _normalize_score(raw_b, base) if raw_b else None
        if a and b:
            details["pass_a"] = a["weighted_score"]
            details["pass_b"] = b["weighted_score"]
            delta = abs(a["weighted_score"] - b["weighted_score"])
            details["delta"] = delta
            if delta > float(SCORING["thresholds"]["arbitration_delta"]):
                primary = arbitrate(item, a, b, payload)
                details["method"] = "llm_dual_arbitrated"
                details["arbitrated_dimensions"] = primary.get("arbitrated_dimensions", [])
                if primary.get("arbitration_rationale"):
                    details["arbitration_rationale"] = primary["arbitration_rationale"]
            else:
                primary = a if a["weighted_score"] >= b["weighted_score"] else b
                primary["needs_verification"] = a["needs_verification"] or b["needs_verification"]
                details["method"] = "llm_dual"
            details["models"] = [model_a, model_b]
        elif a or b:
            primary = a or b
            primary["needs_verification"] = True
            details["method"] = "llm_single"
            details["models"] = [model_a if a else model_b]
        else:
            details["method"] = "llm_fallback_heuristic"
        details["dimensions"] = primary["dimensions"]

    item.score = round(float(primary["weighted_score"]), 1)
    min_rel = float(SCORING["thresholds"].get("min_selected_relevance", 0))
    item.selected = (item.category != "social"
                     and item.score >= float(SCORING["thresholds"]["selected"])
                     and item.relevance >= min_rel)
    item.evidence_level = primary.get("evidence_level", "")
    item.needs_verification = bool(primary.get("needs_verification", False))
    item.recommendation_reason = primary.get("recommendation_reason", "")
    item.score_details = details
    return item
