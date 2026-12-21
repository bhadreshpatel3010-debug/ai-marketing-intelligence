import asyncio
import json
import logging

import aiomqtt
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import PlantCapacity
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
settings = get_settings()

MQTT_TOPIC = "factory/+/capacity"


def derive_capacity_status(capacity_pct: float) -> str:
    if capacity_pct < 25.0:
        return "constrained"
    if capacity_pct < 50.0:
        return "moderate"
    return "optimal"


async def upsert_plant_capacity(
    db: AsyncSession,
    line_id: str,
    product_sku: str,
    available_capacity_pct: float,
    status: str | None = None,
) -> PlantCapacity:
    """Upserts real-time PLC/SCADA line capacity into PostgreSQL."""
    clamped_pct = max(0.0, min(100.0, float(available_capacity_pct)))
    resolved_status = status or derive_capacity_status(clamped_pct)

    stmt = (
        pg_insert(PlantCapacity)
        .values(
            line_id=line_id,
            product_sku=product_sku,
            available_capacity_pct=clamped_pct,
            status=resolved_status,
        )
        .on_conflict_do_update(
            index_elements=[PlantCapacity.line_id],
            set_={
                "product_sku": product_sku,
                "available_capacity_pct": clamped_pct,
                "status": resolved_status,
            },
        )
        .returning(PlantCapacity)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.scalar_one()


async def run_mqtt_telemetry_listener() -> None:
    """
    Background worker subscribing to industrial MQTT/Sparkplug telemetry.
    Expected JSON payload on topic `factory/<line_id>/capacity`:
      {"line_id": "LINE-A1", "product_sku": "SKU-402", "available_capacity_pct": 82.5}
    """
    reconnect_delay = 5
    while True:
        try:
            async with aiomqtt.Client(
                hostname=settings.MQTT_BROKER,
                port=settings.MQTT_PORT,
            ) as client:
                await client.subscribe(MQTT_TOPIC)
                logger.info(
                    "Connected to MQTT broker %s:%s (subscribed to %s)",
                    settings.MQTT_BROKER,
                    settings.MQTT_PORT,
                    MQTT_TOPIC,
                )
                async for message in client.messages:
                    try:
                        payload = json.loads(message.payload.decode("utf-8"))
                        topic_parts = str(message.topic).split("/")
                        fallback_line = topic_parts[1] if len(topic_parts) > 1 else "LINE-DEFAULT"

                        line_id = str(payload.get("line_id") or fallback_line)
                        product_sku = str(payload.get("product_sku") or "SKU-GENERAL")
                        capacity_pct = float(payload.get("available_capacity_pct", 100.0))
                        status = payload.get("status")

                        async with AsyncSessionLocal() as db:
                            await upsert_plant_capacity(
                                db=db,
                                line_id=line_id,
                                product_sku=product_sku,
                                available_capacity_pct=capacity_pct,
                                status=status,
                            )
                    except Exception as msg_err:
                        logger.warning("Skipped malformed MQTT telemetry message: %s", msg_err)

        except asyncio.CancelledError:
            logger.info("MQTT telemetry listener shutting down cleanly.")
            break
        except aiomqtt.MqttError as conn_err:
            logger.warning(
                "MQTT broker unavailable (%s). Retrying in %ss...",
                conn_err,
                reconnect_delay,
            )
            await asyncio.sleep(reconnect_delay)
