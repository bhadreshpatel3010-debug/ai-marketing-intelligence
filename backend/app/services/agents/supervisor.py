from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService
from app.db.models import PlantCapacity
from app.services.analytics.text_to_sql import run_text_to_sql
from app.services.rag.hybrid_search import answer_with_rag


class RouteDecision(BaseModel):
    intent: Literal["sql_analytics", "document_rag", "hybrid_all", "general_chat"] = Field(
        description=(
            "Use 'sql_analytics' for metrics, ROI, spend, leads, or plant capacity; "
            "'document_rag' for brochures, brand guidelines, or uploaded PDFs/spreadsheets; "
            "'hybrid_all' when both live metrics/capacity AND documents are needed; "
            "'general_chat' for general marketing strategy."
        )
    )


class CopilotState(TypedDict):
    question: str
    intent: str
    sql_payload: dict[str, Any] | None
    rag_citations: list[str]
    rag_context: str
    plant_status: list[dict[str, Any]]
    final_answer: str


def build_supervisor_graph(db: AsyncSession, gemini: GeminiService):
    """Compiles a LangGraph StateGraph routing across SQL, Hybrid RAG, and PLC telemetry."""

    async def route_intent(state: CopilotState) -> dict[str, Any]:
        decision = await gemini.generate_structured(
            prompt=f"User query: {state['question']}",
            schema=RouteDecision,
            system_instruction="Classify the marketing intelligence request into the best data route.",
            use_fast_model=True,
        )
        return {"intent": decision.intent}

    async def fetch_sql_and_plant(state: CopilotState) -> dict[str, Any]:
        sql_res = await run_text_to_sql(question=state["question"], db=db, gemini=gemini)
        plant_rows = (await db.execute(select(PlantCapacity))).scalars().all()
        plant_data = [
            {
                "line_id": p.line_id,
                "product_sku": p.product_sku,
                "available_capacity_pct": p.available_capacity_pct,
                "status": p.status,
            }
            for p in plant_rows
        ]
        return {
            "sql_payload": sql_res.model_dump(),
            "plant_status": plant_data,
        }

    async def fetch_rag(state: CopilotState) -> dict[str, Any]:
        rag_ans, chunks = await answer_with_rag(question=state["question"], db=db, gemini=gemini)
        snippet_text = "\n".join(f"- [{c.filename}]: {c.content[:300]}..." for c in chunks)
        return {
            "rag_citations": rag_ans.citations,
            "rag_context": f"{rag_ans.answer}\n\nSupporting Excerpts:\n{snippet_text}",
        }

    async def synthesize_response(state: CopilotState) -> dict[str, Any]:
        parts: list[str] = []
        if state.get("sql_payload"):
            sql_info = state["sql_payload"]
            parts.append(
                f"SQL Analytics Summary: {sql_info['executive_summary']}\n"
                f"Data Rows: {sql_info['rows'][:15]}"
            )
        if state.get("plant_status"):
            parts.append(f"Live Industrial Plant Capacity: {state['plant_status']}")
        if state.get("rag_context"):
            parts.append(f"Document Knowledge Base:\n{state['rag_context']}")

        evidence = "\n\n".join(parts) if parts else "No external database context required."
        answer = await gemini.generate_text(
            prompt=f"Question: {state['question']}\n\nVerified Platform Data:\n{evidence}",
            system_instruction=(
                "You are an executive AI Marketing Intelligence Copilot. Synthesize a crisp, "
                "data-backed answer using the verified numbers and document citations provided. "
                "If plant capacity for a SKU is constrained (<25%), proactively warn against scaling ad spend."
            ),
            temperature=0.25,
        )
        return {"final_answer": answer}

    def select_branch(state: CopilotState) -> str:
        intent = state.get("intent", "general_chat")
        if intent == "sql_analytics":
            return "sql_node"
        if intent == "document_rag":
            return "rag_node"
        if intent == "hybrid_all":
            return "hybrid_sql_node"
        return "synthesize"

    builder = StateGraph(CopilotState)
    builder.add_node("router", route_intent)
    builder.add_node("sql_node", fetch_sql_and_plant)
    builder.add_node("rag_node", fetch_rag)
    builder.add_node("hybrid_sql_node", fetch_sql_and_plant)
    builder.add_node("hybrid_rag_node", fetch_rag)
    builder.add_node("synthesize", synthesize_response)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        select_branch,
        {
            "sql_node": "sql_node",
            "rag_node": "rag_node",
            "hybrid_sql_node": "hybrid_sql_node",
            "synthesize": "synthesize",
        },
    )
    builder.add_edge("sql_node", "synthesize")
    builder.add_edge("rag_node", "synthesize")
    builder.add_edge("hybrid_sql_node", "hybrid_rag_node")
    builder.add_edge("hybrid_rag_node", "synthesize")
    builder.add_edge("synthesize", END)

    return builder.compile()
