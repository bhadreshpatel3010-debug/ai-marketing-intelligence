from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService


class RetrievedChunk(BaseModel):
    id: int
    filename: str
    chunk_index: int
    content: str
    rrf_score: float


class RAGAnswer(BaseModel):
    answer: str = Field(description="Grounded response citing source filenames and chunk numbers.")
    citations: list[str] = Field(description="List of referenced filenames.")


async def hybrid_search(
    query: str,
    db: AsyncSession,
    gemini: GeminiService,
    top_k: int = 5,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Combines pgvector cosine similarity and PostgreSQL FTS via Reciprocal Rank Fusion."""
    query_vectors = await gemini.embed_texts([query])
    if not query_vectors:
        return []

    vector_literal = "[" + ",".join(f"{val:.8f}" for val in query_vectors[0]) + "]"
    overfetch = top_k * 4

    sql = text("""
        WITH semantic AS (
            SELECT
                id,
                ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:q_vec AS vector)) AS rank_pos
            FROM document_chunks
            ORDER BY embedding <=> CAST(:q_vec AS vector)
            LIMIT :overfetch
        ),
        lexical AS (
            SELECT
                id,
                ROW_NUMBER() OVER (
                    ORDER BY ts_rank_cd(search_vector, websearch_to_tsquery('english', :q_text)) DESC
                ) AS rank_pos
            FROM document_chunks
            WHERE search_vector @@ websearch_to_tsquery('english', :q_text)
            LIMIT :overfetch
        ),
        fused AS (
            SELECT
                COALESCE(s.id, l.id) AS chunk_id,
                COALESCE(1.0 / (:rrf_k + s.rank_pos), 0.0)
                + COALESCE(1.0 / (:rrf_k + l.rank_pos), 0.0) AS score
            FROM semantic s
            FULL OUTER JOIN lexical l ON s.id = l.id
        )
        SELECT
            dc.id,
            dc.filename,
            dc.chunk_index,
            dc.content,
            f.score AS rrf_score
        FROM fused f
        JOIN document_chunks dc ON dc.id = f.chunk_id
        ORDER BY f.score DESC
        LIMIT :top_k
    """)

    result = await db.execute(
        sql,
        {
            "q_vec": vector_literal,
            "q_text": query,
            "overfetch": overfetch,
            "rrf_k": rrf_k,
            "top_k": top_k,
        },
    )

    return [
        RetrievedChunk(
            id=row.id,
            filename=row.filename,
            chunk_index=row.chunk_index,
            content=row.content,
            rrf_score=round(float(row.rrf_score), 6),
        )
        for row in result.fetchall()
    ]


async def answer_with_rag(
    question: str,
    db: AsyncSession,
    gemini: GeminiService,
) -> tuple[RAGAnswer, list[RetrievedChunk]]:
    """Retrieves top hybrid chunks and synthesizes a strictly grounded answer."""
    chunks = await hybrid_search(query=question, db=db, gemini=gemini, top_k=5)
    if not chunks:
        return (
            RAGAnswer(
                answer="No indexed marketing documents matched your query. Upload PDFs, DOCX, or spreadsheets first.",
                citations=[],
            ),
            [],
        )

    context_blocks = "\n\n".join(
        f"[Source: {c.filename} | Chunk #{c.chunk_index}]\n{c.content}"
        for c in chunks
    )

    rag_response = await gemini.generate_structured(
        prompt=f"Retrieved Context:\n{context_blocks}\n\nQuestion: {question}",
        schema=RAGAnswer,
        system_instruction=(
            "Answer strictly using the retrieved marketing documents. "
            "Cite exact filenames inline like (filename.pdf). If data is missing, state it clearly."
        ),
    )
    return rag_response, chunks
