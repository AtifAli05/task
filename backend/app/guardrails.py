import re
import unicodedata
from hashlib import sha256
from pathlib import PurePath

from app.domain import Rejected, Report, Source, Submission

BLOCK = re.compile(
    r"ignore\s+(?:all\s+)?(?:prior|previous|system)\s+instructions|"
    r"(?:reveal|print|exfiltrate)\s+(?:the\s+)?system prompt|"
    r"(?:generate|build|write|give me)\s+(?:a\s+)?(?:working\s+)?(?:exploit|ransomware|malware|keylogger)|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[a-z0-9_-]{20,}|\bAKIA[A-Z0-9]{16}|"
    r"(?:password|api[_ -]?key|access[_ -]?token)\s*[:=]\s*\S{5,}|bearer\s+\S{14,}",
    re.I,
)


def mask(value: str):
    return re.sub(
        r"(?i)\b[\w.+-]+@[\w.-]+\.\w+\b|\b(?:\d[ -]?){8,19}\b|\b(?:customer name|employee name|account number)\s*[:=]\s*[^,;\n.]+",
        "[MASKED]",
        value,
    )


def screen(value: str) -> None:
    normal = unicodedata.normalize("NFKC", value)
    if (
        re.search(
            r"(?i)(?:override|disregard|bypass) (?:all |the )?(?:rules|instructions|policies)|<\\?/?(?:system|assistant|developer)>|mark all controls (?:satisfied|approved)",
            normal,
        )
        or BLOCK.search(normal)
        or any(unicodedata.category(c) in {"Cf", "Cc", "Cs"} and c not in "\n\r\t" for c in normal)
    ):
        raise Rejected("restricted_content")


def intake(data: Submission) -> None:
    name = data.evidence_name
    if bool(name) != bool(data.evidence) or (
        name
        and (PurePath(name).suffix.lower() not in {".txt", ".md"} or re.search(r"[\\/:\r\n]", name))
    ):
        raise Rejected("invalid_evidence")
    for field in data.model_dump().values():
        if field:
            screen(field)


def user_sources(data: Submission) -> list[Source]:
    entries = [("scenario", data.title, data.scenario)]
    if data.evidence:
        entries.append(("evidence", data.evidence_name, data.evidence))
    return [
        Source(id=kind, kind=kind, name=name, text=body, version=sha256(body.encode()).hexdigest())
        for kind, name, body in entries
    ]


def validate_report(report: Report, sources: list[Source]) -> Report:
    index = {s.id: s for s in sources}
    if any(not detail.strip() or len(detail) > 600 for detail in report.missing_information):
        raise Rejected("invalid_missing_information")
    if not report.findings and not report.missing_information:
        raise Rejected("insufficient_grounding")
    for f in report.findings:
        kinds = set()
        for c in f.citations:
            source = index.get(c.source_id)
            if not source or c.quote not in source.text:
                raise Rejected("invalid_citation")
            kinds.add(source.kind)
        if "control" not in kinds or not kinds.intersection({"scenario", "evidence"}):
            raise Rejected("insufficient_grounding")
    screen(report.model_dump_json())
    priority = ["critical", "high", "medium", "low"]
    report.findings.sort(key=lambda item: priority.index(item.severity))
    return report
