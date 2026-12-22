import re
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.gemini_client import GeminiService

SCHEMA_SPECIFICATION = """
PostgreSQL Tables:
1. campaigns (
    id INTEGER,
    name VARCHAR,
    channel VARCHAR,        -- e.g. 'LinkedIn', 'Google Ads', 'Email', 'Events'
    spend FLOAT,
    revenue FLOAT,
    conversions INTEGER,
    status VARCHAR,         -- 'active', 'paused', 'completed'
    start_date TIMESTAMPTZ
)
2. leads (
    id INTEGER,
    company VARCHAR,
    industry VARCHAR,
    website_visits INTEGER,
    email_opens INTEGER,
    estimated_value FLOAT,
    lead_score FLOAT,       -- 0 to 100
    segment VARCHAR,        -- 'Enterprise Hot', 'Mid-Market Growth', 'Nurture'
    created_at TIMESTAMPTZ
)
3. plant_capacity (
    id INTEGER,
    line_id VARCHAR,
    product_sku VARCHAR,
    available_capacity_pct FLOAT, -- 0 to 100
    status VARCHAR,               -- 'optimal', 'moderate', 'constrained'
    updated_at TIMESTAMPTZ
)
"""

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|GRANT|REVOKE|CREATE|EXEC|COPY)\b",
    re.IGNORECASE,
)


class SQLQueryPlan(BaseModel):
    sql_query: str = Field(description="Valid PostgreSQL read-only SELECT statement.")
    chart_type: str = Field(description="Recommended visualization: bar, line, pie, kpi, or table.")
    x_axis: str = Field(description="Column alias for category or time axis.")
    y_axis: str = Field(description="Column alias for numeric value axis.")
    executive_summary: str = Field(description="Concise insight explaining what the query measures.")


class AnalyticsQueryResult(BaseModel):
    sql_query: str
    chart_type: str
    x_axis: str
    y_axis: str
    executive_summary: str
    rows: list[dict[str, Any]]


def validate_read_only_sql(sql: str) -> str:
    cleaned = sql.strip().rstrip(";")
    upper = cleaned.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        raise ValueError("Only SELECT or CTE queries are permitted.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not allowed.")
    if FORBIDDEN_KEYWORDS.search(cleaned):
        raise ValueError("Mutating or DDL SQL keyword blocked by security policy.")
    return cleaned


async def run_text_to_sql(
    question: str,
    db: AsyncSession,
    gemini: GeminiService,
) -> AnalyticsQueryResult:
    """Translates natural language to safe PostgreSQL, executes it, and self-corrects once on error."""
    system_prompt = (
        "You are a senior marketing and industrial BI analyst. Write one clean, read-only "
        "PostgreSQL SELECT query using only the provided schema. Always use explicit column aliases "
        "and NULLIF(spend, 0) when computing ROAS or ratios. Never modify data."
    )

    plan = await gemini.generate_structured(
        prompt=f"{SCHEMA_SPECIFICATION}\n\nUser Question: {question}",
        schema=SQLQueryPlan,
        system_instruction=system_prompt,
    )

    safe_sql = validate_read_only_sql(plan.sql_query)

    try:
        result = await db.execute(text(safe_sql))
    except Exception as db_err:
        # Self-correction pass if PostgreSQL reports a column/syntax issue
        repaired_plan = await gemini.generate_structured(
            prompt=(
                f"{SCHEMA_SPECIFICATION}\n\nOriginal Question: {question}\n"
                f"Failed SQL: {safe_sql}\nPostgreSQL Error: {db_err}\nFix the SQL query."
            ),
            schema=SQLQueryPlan,
            system_instruction=system_prompt,
        )
        safe_sql = validate_read_only_sql(repaired_plan.sql_query)
        plan = repaired_plan
        result = await db.execute(text(safe_sql))

    raw_rows = [dict(row._mapping) for row in result.fetchall()]
    serialized_rows = [
        {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}
        for row in raw_rows
    ]

    return AnalyticsQueryResult(
        sql_query=safe_sql,
        chart_type=plan.chart_type,
        x_axis=plan.x_axis,
        y_axis=plan.y_axis,
        executive_summary=plan.executive_summary,
        rows=serialized_rows,
    )
