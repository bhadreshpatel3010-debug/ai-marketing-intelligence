from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService, get_gemini_service
from app.core.security import get_current_user, require_role
from app.db.models import DocumentChunk, User
from app.db.session import get_db
from app.services.ingestion.doc_parser import ingest_document

router = APIRouter(prefix="/documents", tags=["Knowledge Base"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".csv", ".xlsx", ".xls"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB safeguard


class DocumentSummary(BaseModel):
    filename: str
    chunk_count: int
    last_indexed: str


class UploadResponse(BaseModel):
    filename: str
    chunks_indexed: int
    status: str = "indexed"


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_marketing_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    current_user: User = Depends(require_role("admin", "marketer")),
):
    """Parses, chunks, and embeds PDF/DOCX/CSV/Excel files into pgvector + FTS."""
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required.")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 15 MB upload limit.",
        )

    try:
        chunks_created = await ingest_document(
            filename=file.filename,
            file_bytes=file_bytes,
            db=db,
            gemini=gemini,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(val_err))

    return UploadResponse(filename=file.filename, chunks_indexed=chunks_created)


@router.get("", response_model=list[DocumentSummary])
async def list_indexed_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns all indexed marketing documents and their chunk counts."""
    stmt = (
        select(
            DocumentChunk.filename,
            func.count(DocumentChunk.id).label("chunk_count"),
            func.max(DocumentChunk.created_at).label("last_indexed"),
        )
        .group_by(DocumentChunk.filename)
        .order_by(func.max(DocumentChunk.created_at).desc())
    )
    result = await db.execute(stmt)
    return [
        DocumentSummary(
            filename=row.filename,
            chunk_count=int(row.chunk_count),
            last_indexed=row.last_indexed.isoformat() if row.last_indexed else "",
        )
        for row in result.fetchall()
    ]


@router.delete("/{filename}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_indexed_document(
    filename: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "marketer")),
):
    """Removes all vector and full-text chunks for a specific document."""
    await db.execute(delete(DocumentChunk).where(DocumentChunk.filename == filename))
    await db.commit()
