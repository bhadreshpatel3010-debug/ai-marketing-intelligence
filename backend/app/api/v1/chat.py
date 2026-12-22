import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService, get_gemini_service
from app.core.security import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services.agents.supervisor import build_supervisor_graph

router = APIRouter(prefix="/chat", tags=["AI Copilot"])


class ChatStreamRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


def _format_sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.post("/stream")
async def stream_copilot_response(
    request: ChatStreamRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    current_user: User = Depends(get_current_user),
):
    """
    Streams LangGraph Copilot execution over Server-Sent Events (SSE):
      1. `metadata` event -> route intent, SQL chart payload, RAG citations, plant status
      2. `token` events   -> incremental executive synthesis text
      3. `done` event     -> completion marker
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            graph = build_supervisor_graph(db=db, gemini=gemini)
            final_state = await graph.ainvoke(
                {
                    "question": request.question,
                    "intent": "general_chat",
                    "sql_payload": None,
                    "rag_citations": [],
                    "rag_context": "",
                    "plant_status": [],
                    "final_answer": "",
                }
            )

            # Emit structured visual metadata first so the UI canvas renders charts immediately
            yield _format_sse(
                "metadata",
                {
                    "intent": final_state.get("intent"),
                    "sql_payload": final_state.get("sql_payload"),
                    "rag_citations": final_state.get("rag_citations", []),
                    "plant_status": final_state.get("plant_status", []),
                },
            )

            # Stream the synthesized narrative in clean word-group chunks for smooth UI rendering
            answer_text: str = final_state.get("final_answer", "")
            words = answer_text.split(" ")
            batch_size = 4
            for i in range(0, len(words), batch_size):
                chunk = " ".join(words[i : i + batch_size])
                if i + batch_size < len(words):
                    chunk += " "
                yield _format_sse("token", {"text": chunk})

            yield _format_sse("done", {"status": "completed"})

        except Exception as err:
            yield _format_sse("error", {"detail": str(err)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
