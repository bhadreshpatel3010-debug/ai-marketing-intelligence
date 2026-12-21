import io
from pathlib import Path

import pandas as pd
from docx import Document as DocxDocument
from pypdf import PdfReader
from sqlalchemy import delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService
from app.db.models import DocumentChunk


def extract_text_from_bytes(filename: str, file_bytes: bytes) -> str:
    """Extracts clean text and Markdown tables from PDF, DOCX, CSV, and Excel files."""
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(file_bytes))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(f"[Page {idx}]\n{text.strip()}")
        return "\n\n".join(pages)

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(file_bytes))
        blocks = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            if rows:
                blocks.append("\n".join(rows))
        return "\n\n".join(blocks)

    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(file_bytes))
        return f"CSV Data ({filename}):\n{df.to_markdown(index=False)}"

    if ext in {".xlsx", ".xls"}:
        sheets = pd.read_excel(io.BytesIO(file_bytes), sheet_name=None)
        sections = []
        for sheet_name, df in sheets.items():
            sections.append(f"### Sheet: {sheet_name}\n{df.to_markdown(index=False)}")
        return "\n\n".join(sections)

    # Fallback for .txt / .md
    return file_bytes.decode("utf-8", errors="ignore")


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> list[str]:
    """Splits text into overlapping chunks while respecting paragraph boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []

    chunks: list[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            newline_pos = cleaned.rfind("\n", start + chunk_size // 2, end)
            if newline_pos != -1:
                end = newline_pos

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(end - overlap, start + 1)

    return chunks


async def ingest_document(
    filename: str,
    file_bytes: bytes,
    db: AsyncSession,
    gemini: GeminiService,
) -> int:
    """Parses, chunks, embeds, and indexes a document for Hybrid Search."""
    raw_text = extract_text_from_bytes(filename, file_bytes)
    chunks = chunk_text(raw_text)
    if not chunks:
        return 0

    # Replace any existing chunks for the same filename so re-uploads stay clean
    await db.execute(delete(DocumentChunk).where(DocumentChunk.filename == filename))

    # Batch embed in groups of 20 to respect free-tier payload limits
    all_embeddings: list[list[float]] = []
    batch_size = 20
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        vectors = await gemini.embed_texts(batch)
        all_embeddings.extend(vectors)

    for idx, (chunk_str, vector) in enumerate(zip(chunks, all_embeddings)):
        record = DocumentChunk(
            filename=filename,
            chunk_index=idx,
            content=chunk_str,
            embedding=vector,
            search_vector=func.to_tsvector("english", chunk_str),
        )
        db.add(record)

    await db.commit()
    return len(chunks)

