from collections.abc import Awaitable, Callable
from typing import TypedDict

from langchain.tools import tool
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.domain import Plan, Report, Source, Submission
from app.governance import digest as digest
from app.guardrails import intake, screen, user_sources, validate_report
from app.providers import Analyst
from app.retrieval import Retriever


class State(TypedDict, total=False):
    data: Submission
    plan: Plan
    sources: list[Source]
    report: Report


async def run(
    data: Submission, analyst: Analyst, retriever: Retriever, emit: Callable[..., Awaitable[None]]
) -> Report:
    @tool
    async def search_controls(plan: Plan) -> list[Source]:
        """Retrieve domain-scoped framework controls and optionally approved local policies."""
        return await retriever.search(plan)

    async def plan(state: State):
        intake(state["data"])
        decision = await analyst.plan(state["data"])
        screen(decision.model_dump_json())
        await emit(
            "planned",
            plan=decision.model_dump(),
            domains=decision.domains,
            policy=decision.use_policy,
            plan_hash=digest(decision.model_dump()),
        )
        return {"plan": decision}

    async def retrieve(state: State):
        refs = await search_controls.ainvoke({"plan": state["plan"].model_dump()})
        sources = user_sources(state["data"]) + refs
        for ref in refs:
            screen(ref.text)
        await emit(
            "retrieved",
            sources=[s.model_dump() for s in sources],
            versions={s.id: s.version for s in sources},
            source_hashes={s.id: digest(s.model_dump()) for s in sources},
        )
        return {"sources": sources}

    async def generate(state: State):
        await emit("analyzing")
        return {"report": await analyst.assess(state["plan"], state["sources"])}

    async def validate(state: State):
        report = validate_report(state["report"], state["sources"])
        await emit(
            "awaiting_review", report=report.model_dump(), report_hash=digest(report.model_dump())
        )
        return {"report": report}

    graph = StateGraph(State)
    graph.add_sequence([plan, retrieve, generate, validate])
    graph.add_edge(START, "plan")
    graph.add_edge("validate", END)
    with tracing_context(enabled=False):
        result = await graph.compile().ainvoke({"data": data})
    return result["report"]
