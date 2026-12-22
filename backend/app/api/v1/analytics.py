from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService, get_gemini_service
from app.core.security import get_current_user, require_role
from app.db.models import Campaign, Lead, PlantCapacity, User
from app.db.session import get_db
from app.services.analytics.ml_scoring import ScoringSummary, score_and_segment_leads
from app.services.analytics.text_to_sql import AnalyticsQueryResult, run_text_to_sql
from app.services.ingestion.industrial_sync import upsert_plant_capacity

router = APIRouter(prefix="/analytics", tags=["Marketing & Industrial Analytics"])


class OverviewKPIs(BaseModel):
    total_spend: float
    total_revenue: float
    blended_roas: float
    total_conversions: int
    total_leads: int
    hot_leads_count: int
    avg_plant_capacity_pct: float
    channel_breakdown: list[dict]


class LeadOut(BaseModel):
    id: int
    company: str
    industry: str
    website_visits: int
    email_opens: int
    estimated_value: float
    lead_score: float
    segment: str


class NaturalLanguageSQLRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class PlantCapacityUpdateRequest(BaseModel):
    line_id: str = Field(min_length=2, max_length=100)
    product_sku: str = Field(min_length=2, max_length=100)
    available_capacity_pct: float = Field(ge=0.0, le=100.0)


@router.get("/overview", response_model=OverviewKPIs)
async def get_executive_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Aggregates top-level campaign ROAS, lead pipeline, and factory capacity KPIs."""
    camp_agg = (
        await db.execute(
            select(
                func.coalesce(func.sum(Campaign.spend), 0.0),
                func.coalesce(func.sum(Campaign.revenue), 0.0),
                func.coalesce(func.sum(Campaign.conversions), 0),
            )
        )
    ).one()

    total_spend = float(camp_agg[0])
    total_revenue = float(camp_agg[1])
    total_conversions = int(camp_agg[2])
    blended_roas = round(total_revenue / total_spend, 2) if total_spend > 0 else 0.0

    channel_rows = (
        await db.execute(
            select(
                Campaign.channel,
                func.sum(Campaign.spend).label("spend"),
                func.sum(Campaign.revenue).label("revenue"),
                func.sum(Campaign.conversions).label("conversions"),
            ).group_by(Campaign.channel)
        )
    ).fetchall()

    lead_agg = (
        await db.execute(
            select(
                func.count(Lead.id),
                func.count(Lead.id).filter(Lead.segment == "Enterprise Hot"),
            )
        )
    ).one()

    avg_capacity = (
        await db.execute(select(func.coalesce(func.avg(PlantCapacity.available_capacity_pct), 100.0)))
    ).scalar_one()

    return OverviewKPIs(
        total_spend=round(total_spend, 2),
        total_revenue=round(total_revenue, 2),
        blended_roas=blended_roas,
        total_conversions=total_conversions,
        total_leads=int(lead_agg[0]),
        hot_leads_count=int(lead_agg[1]),
        avg_plant_capacity_pct=round(float(avg_capacity), 1),
        channel_breakdown=[
            {
                "channel": r.channel,
                "spend": round(float(r.spend or 0), 2),
                "revenue": round(float(r.revenue or 0), 2),
                "conversions": int(r.conversions or 0),
            }
            for r in channel_rows
        ],
    )


@router.get("/leads", response_model=list[LeadOut])
async def list_leads(
    segment: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lists scored leads sorted by conversion probability, optionally filtered by segment."""
    stmt = select(Lead).order_by(Lead.lead_score.desc(), Lead.estimated_value.desc())
    if segment:
        stmt = stmt.where(Lead.segment == segment)
    leads = (await db.execute(stmt)).scalars().all()
    return [
        LeadOut(
            id=l.id,
            company=l.company,
            industry=l.industry,
            website_visits=l.website_visits,
            email_opens=l.email_opens,
            estimated_value=l.estimated_value,
            lead_score=l.lead_score,
            segment=l.segment,
        )
        for l in leads
    ]


@router.post("/leads/rescore", response_model=ScoringSummary)
async def trigger_lead_rescoring(
    include_ai_insights: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    current_user: User = Depends(require_role("admin", "marketer")),
):
    """Runs deterministic LightGBM lead scoring & segmentation across all CRM leads."""
    return await score_and_segment_leads(
        db=db,
        gemini=gemini if include_ai_insights else None,
    )


@router.post("/query", response_model=AnalyticsQueryResult)
async def execute_nl_sql_analytics(
    payload: NaturalLanguageSQLRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    current_user: User = Depends(get_current_user),
):
    """Converts natural-language questions into read-only PostgreSQL queries and chart specs."""
    try:
        return await run_text_to_sql(question=payload.question, db=db, gemini=gemini)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.get("/plant-capacity")
async def get_plant_capacity(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns real-time OPC UA / MQTT factory line capacity metrics."""
    rows = (await db.execute(select(PlantCapacity).order_by(PlantCapacity.line_id))).scalars().all()
    return [
        {
            "id": r.id,
            "line_id": r.line_id,
            "product_sku": r.product_sku,
            "available_capacity_pct": r.available_capacity_pct,
            "status": r.status,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


@router.post("/plant-capacity")
async def simulate_plant_telemetry(
    payload: PlantCapacityUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "marketer")),
):
    """Allows live simulation or webhook ingestion of PLC/SCADA line capacity."""
    record = await upsert_plant_capacity(
        db=db,
        line_id=payload.line_id,
        product_sku=payload.product_sku,
        available_capacity_pct=payload.available_capacity_pct,
    )
    return {
        "line_id": record.line_id,
        "product_sku": record.product_sku,
        "available_capacity_pct": record.available_capacity_pct,
        "status": record.status,
    }
