from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import Dict, Any, List, Optional
from app.services.cache import get_revenue_summary
from app.services.reservations import list_tenant_properties, quantize_currency
from app.core.auth import authenticate_request as get_current_user

router = APIRouter()


def _require_tenant_id(current_user: Any) -> str:
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant context is required",
        )
    return tenant_id


@router.get("/dashboard/properties")
async def get_dashboard_properties(
    current_user: Any = Depends(get_current_user),
) -> Dict[str, List[Dict[str, Any]]]:
    tenant_id = _require_tenant_id(current_user)
    properties = await list_tenant_properties(tenant_id)
    return {"properties": properties}


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    property_id: str,
    month: Optional[int] = Query(default=None, ge=1, le=12),
    year: Optional[int] = Query(default=None, ge=2000, le=2100),
    current_user: Any = Depends(get_current_user),
) -> Dict[str, Any]:
    tenant_id = _require_tenant_id(current_user)

    if (month is None) != (year is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both 'month' and 'year' must be provided together",
        )

    try:
        revenue_data = await get_revenue_summary(
            property_id,
            tenant_id,
            month=month,
            year=year,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    # Preserve exact Decimal precision; never convert monetary totals to IEEE-754 float.
    exact_total = quantize_currency(Decimal(str(revenue_data["total"])))

    return {
        "property_id": revenue_data["property_id"],
        "property_name": revenue_data.get("property_name"),
        "timezone": revenue_data.get("timezone"),
        "total_revenue": f"{exact_total:.2f}",
        "currency": revenue_data["currency"],
        "reservations_count": revenue_data["count"],
        "period": f"{year:04d}-{month:02d}" if (year is not None and month is not None) else "all",
    }
