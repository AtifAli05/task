import asyncio
import json
import time
from typing import Literal, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context
from pydantic import Field

from app.domain import Citation, Contract, Plan, Rejected, Source
from app.governance import IDS, FlowFact, evaluate, flows, locate, provenance, rules
from app.guardrails import intake, screen, user_sources
from app.observability import span
from app.providers import RULES, endpoint
from app.workflow import digest


class Intent(Contract):
    intent: Literal["assessment", "out_of_scope"]
    entities: list[str]
    employment_decision: bool
    high_risk: bool
    search: Plan


class Row(Contract):
    control_id: str
    status: Literal[
        "Satisfied",
        "Partially Satisfied",
        "Not Satisfied",
        "Insufficient Evidence",
        "Not Applicable",
    ]
    facts: list[Citation]
    guidance: list[Citation]
    justification: str = Field(min_length=10, max_length=700)
    gap: str
    likelihood: int | None = Field(strict=True)
    impact: int | None = Field(strict=True)
    risk_basis: str
    remediation: str
    question: str


class Draft(Contract):
    rows: list[Row] = Field(min_length=8, max_length=8)
    observations: list[FlowFact]
    assumptions: list[str]
    uncertainty: str


class Check(Contract):
    unsupported_control_ids: list[str]
    refinement: str


def employment(text):
    return rules().mandatory(text)


def score(likelihood, impact):
    if not all(type(n) is int and 1 <= n <= 5 for n in (likelihood, impact)):
        raise Rejected("invalid_risk")
    value = likelihood * impact
    return value, (
        "critical" if value >= 20 else "high" if value >= 12 else "medium" if value >= 5 else "low"
    )


def build(draft, sources, high, policy=None):
    policy = policy or rules()
    high = high or any(
        policy.mandatory(s.text) for s in sources if s.kind in ("scenario", "evidence")
    )
    if (
        len({s.id for s in sources}) != len(sources)
        or sorted(s.id for s in sources if s.id in IDS and s.kind == "control") != IDS
    ):
        raise Rejected("framework_incomplete")
    index = {s.id: s for s in sources}
    if sorted(r.control_id for r in draft.rows) != IDS:
        raise Rejected("control_coverage")
    rows = []
    for r in sorted(draft.rows, key=lambda x: x.control_id):
        ref = index[r.control_id]
        unknown = r.status == "Insufficient Evidence"
        if unknown and not r.question:
            r.question = policy.controls[r.control_id]
        gap = r.status in ("Partially Satisfied", "Not Satisfied")
        if (
            (not unknown and not r.facts)
            or (unknown and not r.question)
            or (gap and not (r.gap and r.remediation))
        ):
            raise Rejected("insufficient_grounding")
        if high and r.control_id == "AI-008" and r.status == "Not Applicable":
            raise Rejected("mandatory_review")
        if any(c.source_id in IDS and c.source_id != r.control_id for c in r.guidance):
            raise Rejected("control_mapping")
        for c in r.facts + r.guidance:
            if (
                c.source_id not in index
                or c.quote not in index[c.source_id].text
                or ((index[c.source_id].kind in {"scenario", "evidence"}) != (c in r.facts))
            ):
                raise Rejected("invalid_citation")
        value = severity = None
        if r.likelihood is not None or r.impact is not None:
            if not gap or not r.risk_basis:
                raise Rejected("unsupported_score")
            value, severity = score(r.likelihood, r.impact)
        rows.append(
            {
                **r.model_dump(),
                "requirement": ref.text,
                "score": value,
                "severity": severity,
                "citations": [{"source_id": ref.id, "quote": ref.text}]
                + [c.model_dump() for c in r.facts + r.guidance],
            }
        )
        row = rows[-1]
        row["citations"] = [locate(index[c["source_id"]], c["quote"]) for c in row["citations"]]
    ranked = sorted(
        [r for r in rows if r["remediation"]], key=lambda r: r["score"] or 0, reverse=True
    )
    for i, r in enumerate(ranked, 1):
        r["priority"] = i
    recommendation = policy.decide(rows, high)
    report = {
        "controls": rows,
        "flow": flows(draft.observations, sources),
        "high_risk": high,
        "recommendation": recommendation,
        "summary": recommendation + " · Pending independent decision at generation",
        "assumptions": draft.assumptions,
        "missing_information": [r["question"] for r in rows if r["question"]],
        "uncertainty": draft.uncertainty,
        "findings": [
            dict(r, risk=r["control_id"] + " · " + r["gap"], rationale=r["justification"])
            for r in ranked
            if r["severity"]
        ],
    }
    screen(json.dumps(report, ensure_ascii=False))
    return report


class State(TypedDict, total=False):
    answered: bool
    configuration: dict
    spent: int
    intent: dict
    high: bool
    sources: list
    report: dict
    retry: str
    queries: list
    attempt: int


async def analyze(
    data,
    cfg,
    refs,
    retriever,
    emit,
    saver,
    key,
    *,
    interactive=False,
    answers=None,
    checkpoint=None,
):
    policy = rules()
    configuration = provenance(cfg, policy, refs)
    started = time.monotonic()
    if sorted(s.id for s in refs) != IDS:
        raise Rejected("framework_incomplete")
    model = ChatOpenAI(
        model=cfg.model_name,
        api_key=cfg.model_key,
        base_url=endpoint(cfg, cfg.model_provider),
        timeout=65,
        max_retries=1,
        max_tokens=7200,
        store=False,
    )
    usage = 0

    async def call(stage, schema, prompt, payload):
        nonlocal usage
        raw = json.dumps(payload, ensure_ascii=False)
        if len(raw) > 70000 or usage > 85000:
            raise Rejected("execution_budget")
        start = time.monotonic()
        await emit(stage)
        with span(stage):
            res = await model.with_structured_output(
                schema, method="json_schema", strict=True, include_raw=True
            ).ainvoke([("system", RULES + " " + prompt), ("human", raw)])
        metadata = getattr(res["raw"], "response_metadata", {})
        tokens = (res["raw"].usage_metadata or {}).get("total_tokens")
        usage += tokens if tokens is not None else len(raw) + 7200
        await emit(
            "model_completed",
            operation=stage,
            tokens=tokens,
            model_version=metadata.get("model_name", cfg.model_name)
            if isinstance(metadata, dict)
            else cfg.model_name,
            latency_ms=round((time.monotonic() - start) * 1000),
        )
        if usage > 85000:
            raise Rejected("execution_budget")
        obj = res["parsed"]
        if obj is None:
            raise Rejected("invalid_model_output")
        screen(obj.model_dump_json())
        return obj

    async def classify(state):
        intake(data)
        intent = await call(
            "classifying",
            Intent,
            "Classify an AI use case for governance assessment. Extract systems, data classes and decisions. Flag consequential employment and other high-risk uses. Plan supplemental retrieval by domain and policy need. No identifiers.",
            data.model_dump(),
        )
        if intent.intent != "assessment":
            raise Rejected("out_of_scope")
        high = (
            intent.high_risk
            or intent.employment_decision
            or policy.mandatory(data.model_dump_json())
        )
        plan = {**intent.search.model_dump(), "entities": intent.entities, "high_risk": high}
        await emit(
            "planned",
            plan=plan,
            domains=intent.search.domains,
            high_risk=high,
            plan_hash=digest(plan),
        )
        return {
            "configuration": configuration,
            "intent": intent.model_dump(),
            "high": high,
            "queries": [],
            "attempt": 0,
        }

    async def search(state):
        plan = Plan.model_validate(state["intent"]["search"])
        if state.get("retry"):
            plan.query = state["retry"][:400]
        q = plan.query.lower().strip()
        if q in state["queries"]:
            raise Rejected("query_loop")
        tools = {"guidance": retriever.search, "policy_and_guidance": retriever.search}
        selected = "policy_and_guidance" if plan.use_policy else "guidance"
        await emit(
            "tool_started",
            tool=selected,
            domains=plan.domains,
            justification=plan.rationale,
            policy=plan.use_policy,
            query_hash=digest(plan.model_dump()),
        )
        retrieval_start = time.monotonic()
        try:
            extra = await tools[selected](plan)
        except Rejected as exc:
            if str(exc) != "no_applicable_controls":
                raise
            extra = []
        if not extra:
            await emit("baseline_only", code="no_supplemental_matches", evidence=IDS)
        await emit(
            "tool_completed",
            tool=selected,
            latency_ms=round((time.monotonic() - retrieval_start) * 1000),
            evidence=[s.id for s in extra],
        )
        sources = user_sources(data) + refs + extra
        if state.get("answered"):
            sources.extend(
                Source.model_validate(s) for s in state["sources"] if s["id"].startswith("answer-")
            )
        for s in sources:
            screen(s.text)
        values = [s.model_dump() for s in sources]
        await emit(
            "retrieved",
            sources=values,
            versions={s.id: s.version for s in sources},
            tool=selected,
            hashes=[digest(s) for s in values],
        )
        return {
            "sources": values,
            "queries": [*state["queries"], q],
            "attempt": state["attempt"] + 1,
        }

    async def assess(state):
        draft = await call(
            "evaluating_evidence",
            Draft,
            """Assess AI-001 through AI-008 once each. Acme is binding. Other guidance is supplemental only. Facts must quote exact contiguous substrings of scenario or evidence (12-400 characters), guidance may quote only other sources. Never treat omissions as violations. Use Insufficient Evidence with targeted question and no score when facts are missing. Not Applicable requires affirmative evidence. Only score explicit partial or unmet requirements with supported likelihood and impact integers 1-5 and rationale, otherwise both null. Supply gap and remediation for unmet requirements. Separate assumptions. Empty strings for irrelevant fields. AI-008 applies to every high-risk use. Include exact, contiguous observations of data categories, sensitivity, locations, providers, storage, retention and human decisions from case text only. Omit unverified fields. Treat answer-* sources as user statements and reassess affected controls. Do not invent missing details. Satisfied requires an empty gap.""",
            {
                "sources": state["sources"],
                "high_risk": state["high"],
                "refinement": state.get("retry"),
            },
        )
        result = build(
            draft, [Source.model_validate(x) for x in state["sources"]], state["high"], policy
        )
        result["configuration"] = configuration
        await emit(
            "risk_scored", controls=len(result["controls"]), recommendation=result["recommendation"]
        )
        return {"report": result}

    async def validate(state):
        evaluate(state["report"], [Source.model_validate(x) for x in state["sources"]], policy)
        verdict = await call(
            "grounding_validation",
            Check,
            "Independently check each status, justification and score against supplied facts. Flag unsupported claims, especially gaps inferred from silence. Check for contradictory findings across rows, incorrect policy mappings, unsupported data flow labels, inconsistent risk factors and assumptions presented as facts. Return offending control IDs and a refined search query if needed.",
            {
                "sources": state["sources"],
                "rows": state["report"]["controls"],
                "flow": state["report"]["flow"],
                "assumptions": state["report"]["assumptions"],
                "high_risk": state["high"],
            },
        )
        await emit(
            "validation_completed",
            deterministic="passed",
            semantic="flagged" if verdict.unsupported_control_ids else "passed",
            controls=verdict.unsupported_control_ids,
        )
        if verdict.unsupported_control_ids:
            if state["attempt"] >= 2 or not verdict.refinement:
                raise Rejected("unsupported_claims")
            await emit("refining_query", controls=verdict.unsupported_control_ids)
            return {"retry": verdict.refinement}
        return {"retry": "", "spent": usage}

    def questions(state):
        return {
            r["control_id"]: r["question"]
            for r in state["report"]["controls"]
            if r["status"] == "Insufficient Evidence"
        }

    async def clarify(state):
        nonlocal usage
        reply = interrupt(questions(state))
        usage = state["spent"]
        if state["configuration"] != configuration:
            raise Rejected("configuration_changed")
        values = list(state["sources"])
        for code, text in reply.items():
            screen(text)
            values.append(
                Source(
                    id="answer-" + code,
                    name="Clarification " + code,
                    kind="evidence",
                    text=text,
                    version=digest({"answer": text}),
                ).model_dump()
            )
        high = state["high"] or policy.mandatory(" ".join(reply.values()))
        await emit(
            "retrieved",
            sources=values,
            hashes=[digest(s) for s in values],
            tool="clarification",
            evidence=list(reply),
        )
        return {"sources": values, "answered": True, "high": high}

    def route(state):
        if state["retry"]:
            return "search"
        if interactive and not state.get("answered") and questions(state):
            return "clarify"
        return END

    graph = StateGraph(State)
    graph.add_sequence([classify, search, assess, validate])
    graph.add_node("clarify", clarify)
    graph.add_edge("clarify", "assess")
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("validate", route)
    app = graph.compile(checkpointer=saver)
    config = {"configurable": {"thread_id": key}, "recursion_limit": 16}
    if answers is not None:
        config["configurable"]["checkpoint_id"] = checkpoint
    with tracing_context(enabled=False):
        async with asyncio.timeout(480):
            state = await app.ainvoke(
                Command(resume=answers) if answers is not None else {"attempt": 0}, config
            )
    elapsed = round((time.monotonic() - started) * 1000)
    report = state["report"]
    if state.get("__interrupt__"):
        snapshot = await app.aget_state(config)
        await emit(
            "awaiting_clarification",
            questions=questions(state),
            thread=key,
            checkpoint=snapshot.config["configurable"]["checkpoint_id"],
            snapshot=report,
            report_hash=digest(report),
            duration_ms=elapsed,
        )
        return None
    await emit("awaiting_review", report=report, report_hash=digest(report), duration_ms=elapsed)
    return report
