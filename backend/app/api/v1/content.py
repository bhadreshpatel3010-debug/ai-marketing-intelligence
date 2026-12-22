from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService, get_gemini_service
from app.core.security import require_role
from app.db.models import PlantCapacity, User
from app.db.session import get_db
from app.services.rag.hybrid_search import hybrid_search

router = APIRouter(prefix="/content", tags=["Content Studio"])


class ContentGenerateRequest(BaseModel):
    product_brief: str = Field(min_length=5, max_length=2000)
    target_segment: str = Field(default="Enterprise Hot")
    tone: str = Field(default="Executive & Data-Driven")
    product_sku: str | None = Field(default=None, description="Optional SKU to check plant stock")


class MultiChannelCopy(BaseModel):
    email_subject: str = Field(description="High-converting B2B email subject line.")
    email_body: str = Field(description="Concise personalized outbound email body.")
    linkedin_post: str = Field(description="Thought-leadership LinkedIn post with clear CTA.")
    ad_headline: str = Field(description="Paid search / social ad headline (max 60 chars).")
    ad_description: str = Field(description="Paid ad primary text.")
    brand_compliance_score: int = Field(ge=1, le=100, description="Alignment score with brand docs.")
    supply_warning: str | None = Field(
        default=None,
        description="Alert if linked factory SKU capacity is constrained.",
    )


@router.post("/generate", response_model=MultiChannelCopy)
async def generate_campaign_content(
    payload: ContentGenerateRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    current_user: User = Depends(require_role("admin", "marketer")),
):
    """Generates brand-grounded multi-channel marketing copy aware of live factory capacity."""
    # 1. Retrieve relevant brand & product positioning from Hybrid RAG
    rag_chunks = await hybrid_search(
        query=f"{payload.product_brief} {payload.target_segment}",
        db=db,
        gemini=gemini,
        top_k=3,
    )
    brand_context = (
        "\n".join(f"[{c.filename}]: {c.content}" for c in rag_chunks)
        if rag_chunks
        else "No specific brand guideline documents uploaded yet; follow crisp B2B best practices."
    )

    # 2. Check live OPC UA / MQTT plant capacity if a SKU is specified
    capacity_note = "No specific SKU capacity constraint detected."
    if payload.product_sku:
        cap_row = (
            await db.execute(
                select(PlantCapacity).where(PlantCapacity.product_sku == payload.product_sku)
            )
        ).scalar_one_or_none()
        if cap_row:
            capacity_note = (
                f"SKU {cap_row.product_sku} on {cap_row.line_id} has "
                f"{cap_row.available_capacity_pct}% capacity (status: {cap_row.status})."
            )

    prompt = (
        f"Product Brief: {payload.product_brief}\n"
        f"Target Segment: {payload.target_segment}\n"
        f"Desired Tone: {payload.tone}\n"
        f"Factory Supply Status: {capacity_note}\n\n"
        f"Brand Knowledge Context:\n{brand_context}"
    )

    return await gemini.generate_structured(
        prompt=prompt,
        schema=MultiChannelCopy,
        system_instruction=(
            "You are an enterprise B2B marketing copywriter. Generate ready-to-launch copy "
            "across Email, LinkedIn, and Paid Ads grounded in the provided brand context. "
            "If Factory Supply Status shows constrained capacity (<25%), populate supply_warning "
            "and focus copy on pre-orders or waitlist registration rather than immediate delivery."
        ),
        temperature=0.35,
    )
