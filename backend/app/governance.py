import hashlib
import json
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from app.domain import Contract, Rejected, Source


def digest(value: dict):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


IDS = [f"AI-{i:03}" for i in range(1, 9)]
GAPS = {"Not Satisfied", "Partially Satisfied"}
DECISIONS = ["Approve", "Approve with Conditions", "Additional Review Required", "Reject"]
PROMPT = "acme-v3.1"
RETRIEVAL = {
    "semantic": "cosine",
    "keyword": "english",
    "rrf_k": 60,
    "candidates": 20,
    "limit": 6,
    "reranker": "ms-marco-MiniLM-L6-v2@233902d",
}
FLOW = [
    "categories",
    "sensitivity",
    "location",
    "provider",
    "storage",
    "retention",
    "human_decision",
]


class Rules(Contract):
    version: str = Field(min_length=1)
    mandatory_review_terms: list[str]
    critical_score: int = Field(ge=1, le=25)
    review_score: int = Field(ge=1, le=25)
    review_statuses: list[str]
    controls: dict[str, str]

    @model_validator(mode="after")
    def coverage(self):
        if sorted(self.controls) != IDS or self.review_score > self.critical_score:
            raise ValueError("Invalid governance rules")
        return self

    def mandatory(self, text):
        words = " ".join(re.findall(r"\w+", text.casefold()))
        return any(
            re.search(r"\b" + re.escape(term.casefold()) + r"\w*\b", words)
            for term in self.mandatory_review_terms
        ) or bool(
            re.search(
                r"\b(promot\w*|hir(?:e|ing)|fir(?:e|ing)|dismissal|layoffs?|recruitment|employee termination|terminat\w* (?:an? |the )?employees?)\b",
                words,
            )
        )

    def decide(self, rows, high):
        if sorted(r["control_id"] for r in rows) != IDS:
            raise Rejected("control_coverage")
        statuses = {r["status"] for r in rows}
        peak = max(r.get("score") or 0 for r in rows)
        if peak >= self.critical_score:
            return DECISIONS[3]
        if high or peak >= self.review_score or statuses.intersection(self.review_statuses):
            return DECISIONS[2]
        return DECISIONS[1] if "Partially Satisfied" in statuses else DECISIONS[0]


def rules():
    return Rules.model_validate(
        yaml.safe_load(Path(__file__).with_name("policy.yaml").read_text(encoding="utf8"))
    )


class FlowFact(Contract):
    field: Literal[
        "categories",
        "sensitivity",
        "location",
        "provider",
        "storage",
        "retention",
        "human_decision",
    ]
    source_id: str
    excerpt: str = Field(min_length=2, max_length=300)


def locate(source: Source, quote: str):
    start = source.text.find(quote)
    if start < 0:
        raise Rejected("invalid_citation")
    return {
        "source_id": source.id,
        "version": source.version,
        "quote": quote,
        "start": start,
        "end": start + len(quote),
    }


def flows(observations, sources):
    out = {key: [] for key in FLOW}
    case = {s.id: s for s in sources if s.kind in ("scenario", "evidence")}
    for obs in observations:
        fact = FlowFact.model_validate(obs)
        if fact.source_id not in case:
            raise Rejected("invalid_flow_source")
        out[fact.field].append(locate(case[fact.source_id], fact.excerpt))
    return out


def evaluate(report, sources, policy):
    rows = report["controls"]
    index = {s.id: s for s in sources}
    if report["recommendation"] != policy.decide(rows, report["high_risk"]):
        raise Rejected("policy_conflict")
    for r in rows:
        code = r["control_id"]
        if (
            not r["citations"]
            or index[code].text != r["requirement"]
            or r["citations"][0]["source_id"] != code
            or r["citations"][0]["quote"] != r["requirement"]
        ):
            raise Rejected("control_mapping")
        if r["status"] == "Satisfied" and r["gap"]:
            raise Rejected("contradictory_finding")
        if r["score"] is not None:
            if not all(type(x) is int and 1 <= x <= 5 for x in [r["likelihood"], r["impact"]]):
                raise Rejected("inconsistent_score")
            n = r["likelihood"] * r["impact"]
            expected = (
                "critical" if n >= 20 else "high" if n >= 12 else "medium" if n >= 5 else "low"
            )
            if n != r["score"] or expected != r["severity"] or r["status"] not in GAPS:
                raise Rejected("inconsistent_score")
        elif any(r[k] is not None for k in ("likelihood", "impact", "severity")):
            raise Rejected("inconsistent_score")
        for c in r["citations"]:
            if c["source_id"] not in index or locate(index[c["source_id"]], c["quote"]) != c:
                raise Rejected("invalid_citation")


def compare(previous, current):
    before = {r["control_id"]: r for r in previous["controls"]}
    changes = []
    for row in current["controls"]:
        old = before[row["control_id"]]
        risk = row["status"] in GAPS
        was = old["status"] in GAPS
        change = (
            "resolved"
            if was and row["status"] == "Satisfied"
            else "new risk"
            if risk and not was
            else "changed"
            if (old["status"], old["score"]) != (row["status"], row["score"])
            else "unchanged"
        )
        changes.append(
            {
                "id": row["control_id"],
                "before": old["status"],
                "after": row["status"],
                "previous": old["score"],
                "current": row["score"],
                "change": change,
            }
        )
    return changes


def provenance(cfg, policy, refs):
    return {
        "policy": policy.model_dump(),
        "policy_hash": digest(policy.model_dump()),
        "model": cfg.model_name,
        "provider": cfg.model_provider,
        "embedding": cfg.embedding_id,
        "retrieval": RETRIEVAL,
        "prompt": PROMPT,
        "baseline_hash": digest({s.id: s.text for s in refs}),
    }
