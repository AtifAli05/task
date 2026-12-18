from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Domain = Literal["identity", "data", "network", "monitoring", "resilience", "governance"]
Kind = Literal["policy", "control", "evidence", "scenario"]
Severity = Literal["critical", "high", "medium", "low"]
TERMINAL = {"awaiting_clarification", "approved", "rejected", "failed", "awaiting_review"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Submission(Contract):
    title: str = Field(min_length=3, max_length=120)
    scenario: str = Field(min_length=20, max_length=6000)
    evidence_name: str | None = Field(default=None, max_length=120)
    evidence: str | None = Field(default=None, min_length=10, max_length=16000)


class Review(Contract):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=10, max_length=1000)


class Source(Contract):
    id: str
    name: str
    kind: Kind
    text: str
    version: str
    uri: str | None = None


class Reference(Source):
    id: str = Field(pattern=r"^[A-Za-z0-9._-]{1,80}$")
    text: str = Field(min_length=12, max_length=4000)
    domain: Domain
    kind: Literal["policy", "control"]


class Plan(Contract):
    domains: list[Domain] = Field(min_length=1, max_length=4)
    query: str = Field(min_length=3, max_length=400)
    use_policy: bool
    rationale: str = Field(min_length=5, max_length=400)


class Citation(Contract):
    source_id: str
    quote: str = Field(min_length=12, max_length=400)


class Finding(Contract):
    severity: Severity
    risk: str = Field(min_length=5, max_length=500)
    gap: str = Field(min_length=5, max_length=500)
    rationale: str = Field(min_length=5, max_length=600)
    remediation: str = Field(min_length=5, max_length=600)
    citations: list[Citation] = Field(min_length=2, max_length=6)


class Report(Contract):
    summary: str = Field(min_length=8, max_length=900)
    findings: list[Finding] = Field(max_length=8)
    missing_information: list[str] = Field(max_length=12)
    uncertainty: str = Field(min_length=5, max_length=600)


class Rejected(Exception):
    """A safe, public error code, without user or provider data."""
