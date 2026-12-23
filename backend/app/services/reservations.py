from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import logging
from sqlalchemy import text
from app.core.database_pool import db_pool

logger = logging.getLogger(__name__)

CENT = Decimal("0.01")


def quantize_currency(amount: Decimal) -> Decimal:
    """Round an aggregated Decimal monetary amount to 2 decimal places using HALF_UP."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def get_month_boundaries_in_timezone(year: int, month: int, tz_name: str) -> Tuple[datetime, datetime]:
    """
    Compute timezone-aware [start, end) boundaries for a calendar month
    in the property's local IANA timezone (correctly handling DST transitions).
    """
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except ZoneInfoNotFoundError:
        logger.warning(f"Unknown timezone '{tz_name}', falling back to UTC")
        tz = ZoneInfo("UTC")

    start_date = datetime(year, month, 1, 0, 0, 0, tzinfo=tz)
    if month < 12:
        end_date = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=tz)
    else:
        end_date = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=tz)
    return start_date, end_date


async def list_tenant_properties(tenant_id: str) -> List[Dict[str, Any]]:
    """List all properties belonging strictly to the given tenant."""
    async with db_pool.get_session() as session:
        query = text("""
            SELECT id, name, timezone
            FROM properties
            WHERE tenant_id = :tenant_id
            ORDER BY id ASC
        """)
        result = await session.execute(query, {"tenant_id": tenant_id})
        rows = result.fetchall()
        return [
            {
                "id": row.id,
                "name": row.name,
                "timezone": row.timezone,
            }
            for row in rows
        ]


async def calculate_monthly_revenue(
    property_id: str,
    month: int,
    year: int,
    tenant_id: str,
    db_session=None,
) -> Decimal:
    """
    Calculates exact revenue for a specific month in the property's local timezone.
    Uses Decimal throughout to avoid IEEE-754 floating-point drift.
    """
    async def _run(session) -> Decimal:
        prop_query = text("""
            SELECT timezone
            FROM properties
            WHERE id = :property_id AND tenant_id = :tenant_id
        """)
        prop_result = await session.execute(
            prop_query,
            {"property_id": property_id, "tenant_id": tenant_id},
        )
        prop_row = prop_result.fetchone()
        if not prop_row:
            return Decimal("0.00")

        start_date, end_date = get_month_boundaries_in_timezone(year, month, prop_row.timezone)

        rev_query = text("""
            SELECT COALESCE(SUM(total_amount), 0) AS total
            FROM reservations
            WHERE property_id = :property_id
              AND tenant_id = :tenant_id
              AND check_in_date >= :start_date
              AND check_in_date < :end_date
        """)
        rev_result = await session.execute(
            rev_query,
            {
                "property_id": property_id,
                "tenant_id": tenant_id,
                "start_date": start_date,
                "end_date": end_date,
            },
        )
        total = rev_result.scalar()
        return quantize_currency(Decimal(str(total or "0")))

    if db_session is not None:
        return await _run(db_session)

    async with db_pool.get_session() as session:
        return await _run(session)


async def calculate_total_revenue(
    property_id: str,
    tenant_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Aggregates exact revenue from PostgreSQL strictly scoped by tenant_id.
    When month and year are provided, boundaries are calculated in the property's
    local timezone so reservations near midnight UTC are attributed to the right month.
    """
    async with db_pool.get_session() as session:
        # Verify property belongs to this tenant and get its timezone
        prop_query = text("""
            SELECT id, name, timezone
            FROM properties
            WHERE id = :property_id AND tenant_id = :tenant_id
        """)
        prop_result = await session.execute(
            prop_query,
            {"property_id": property_id, "tenant_id": tenant_id},
        )
        prop_row = prop_result.fetchone()
        if not prop_row:
            raise LookupError(f"Property '{property_id}' not found for tenant '{tenant_id}'")

        params: Dict[str, Any] = {
            "property_id": property_id,
            "tenant_id": tenant_id,
        }

        if month is not None and year is not None:
            start_date, end_date = get_month_boundaries_in_timezone(year, month, prop_row.timezone)
            params["start_date"] = start_date
            params["end_date"] = end_date
            query = text("""
                SELECT
                    COALESCE(SUM(total_amount), 0) AS total_revenue,
                    COUNT(*) AS reservation_count,
                    COALESCE(MAX(currency), 'USD') AS currency
                FROM reservations
                WHERE property_id = :property_id
                  AND tenant_id = :tenant_id
                  AND check_in_date >= :start_date
                  AND check_in_date < :end_date
            """)
        else:
            query = text("""
                SELECT
                    COALESCE(SUM(total_amount), 0) AS total_revenue,
                    COUNT(*) AS reservation_count,
                    COALESCE(MAX(currency), 'USD') AS currency
                FROM reservations
                WHERE property_id = :property_id
                  AND tenant_id = :tenant_id
            """)

        result = await session.execute(query, params)
        row = result.fetchone()

        raw_total = Decimal(str(row.total_revenue)) if row and row.total_revenue is not None else Decimal("0")
        exact_total = quantize_currency(raw_total)
        count = int(row.reservation_count) if row and row.reservation_count is not None else 0
        currency = row.currency if row and row.currency else "USD"

        return {
            "property_id": prop_row.id,
            "property_name": prop_row.name,
            "timezone": prop_row.timezone,
            "tenant_id": tenant_id,
            "total": f"{exact_total:.2f}",
            "currency": currency,
            "count": count,
        }
