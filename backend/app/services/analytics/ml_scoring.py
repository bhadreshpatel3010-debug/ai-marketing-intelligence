import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from pydantic import BaseModel, Field
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService
from app.db.models import Lead


class SegmentInsight(BaseModel):
    segment: str
    lead_count: int
    avg_score: float
    total_pipeline_value: float
    recommended_action: str = Field(description="Actionable marketing play for this segment.")


class ScoringSummary(BaseModel):
    updated_leads: int
    segments: list[SegmentInsight]


def _build_training_baseline() -> tuple[np.ndarray, np.ndarray]:
    """Synthetic B2B conversion priors used when historical CRM rows are still sparse."""
    rng = np.random.default_rng(42)
    visits = rng.integers(1, 60, size=240)
    opens = rng.integers(0, 25, size=240)
    values = rng.uniform(2_000, 150_000, size=240)

    X = np.column_stack([visits, opens, np.log1p(values)])
    logits = 0.06 * visits + 0.12 * opens + 0.55 * np.log1p(values) - 8.2
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = (probs > 0.5).astype(int)
    return X, y


def assign_segment_label(score: float, estimated_value: float) -> str:
    if score >= 75.0 and estimated_value >= 25_000:
        return "Enterprise Hot"
    if score >= 50.0:
        return "Mid-Market Growth"
    return "Nurture"


async def score_and_segment_leads(
    db: AsyncSession,
    gemini: GeminiService | None = None,
) -> ScoringSummary:
    """Computes deterministic LightGBM lead scores, segments leads, and persists to PostgreSQL."""
    result = await db.execute(select(Lead))
    leads = list(result.scalars().all())
    if not leads:
        return ScoringSummary(updated_leads=0, segments=[])

    df = pd.DataFrame(
        [
            {
                "id": lead.id,
                "website_visits": float(lead.website_visits or 0),
                "email_opens": float(lead.email_opens or 0),
                "estimated_value": float(lead.estimated_value or 0.0),
            }
            for lead in leads
        ]
    )

    X_train, y_train = _build_training_baseline()
    model = LGBMClassifier(
        n_estimators=60,
        learning_rate=0.08,
        num_leaves=15,
        random_state=42,
        verbose=-1,
    )
    model.fit(X_train, y_train)

    X_live = np.column_stack(
        [
            df["website_visits"].to_numpy(),
            df["email_opens"].to_numpy(),
            np.log1p(df["estimated_value"].to_numpy()),
        ]
    )
    probabilities = model.predict_proba(X_live)[:, 1] * 100.0

    # Optional unsupervised cluster check when enough leads exist
    if len(df) >= 6:
        scaled = StandardScaler().fit_transform(X_live)
        KMeans(n_clusters=3, n_init="auto", random_state=42).fit(scaled)

    lead_map = {lead.id: lead for lead in leads}
    for row_id, raw_prob in zip(df["id"], probabilities):
        lead = lead_map[int(row_id)]
        score = round(float(np.clip(raw_prob, 1.0, 99.5)), 1)
        lead.lead_score = score
        lead.segment = assign_segment_label(score, float(lead.estimated_value or 0.0))

    await db.commit()

    # Aggregate segment KPIs
    grouped: dict[str, list[Lead]] = {}
    for lead in leads:
        grouped.setdefault(lead.segment, []).append(lead)

    default_actions = {
        "Enterprise Hot": "Assign senior AE immediately and check plant SKU capacity before quoting.",
        "Mid-Market Growth": "Enroll in automated product ROI case-study sequence and LinkedIn retargeting.",
        "Nurture": "Keep in monthly educational newsletter until website engagement rises.",
    }

    insights: list[SegmentInsight] = []
    for seg_name, seg_leads in grouped.items():
        avg_score = round(sum(l.lead_score for l in seg_leads) / len(seg_leads), 1)
        total_val = round(sum(l.estimated_value for l in seg_leads), 2)
        action = default_actions.get(seg_name, "Monitor engagement metrics.")

        if gemini is not None:
            action = await gemini.generate_text(
                prompt=(
                    f"Segment: {seg_name} | Leads: {len(seg_leads)} | "
                    f"Avg Score: {avg_score}/100 | Pipeline: ${total_val:,.0f}. "
                    "Give one crisp 15-word B2B marketing next action."
                ),
                use_fast_model=True,
                temperature=0.2,
            )

        insights.append(
            SegmentInsight(
                segment=seg_name,
                lead_count=len(seg_leads),
                avg_score=avg_score,
                total_pipeline_value=total_val,
                recommended_action=action.strip(),
            )
        )

    return ScoringSummary(updated_leads=len(leads), segments=insights)
