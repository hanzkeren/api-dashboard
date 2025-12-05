from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies import get_db_session
from ..models import Campaign, ClientAccount, MetricSnapshot

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{client_id}/daily")
def daily_report(
    client_id: str,
    start_date: date = Query(default_factory=lambda: date.today() - timedelta(days=30)),
    end_date: date = Query(default_factory=date.today),
    session: Session = Depends(get_db_session),
):
    client = session.get(ClientAccount, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    rows = session.execute(
        select(
            MetricSnapshot.date,
            func.sum(MetricSnapshot.spend),
            func.sum(MetricSnapshot.clicks),
            func.sum(MetricSnapshot.impressions),
            func.sum(MetricSnapshot.conversions),
            func.sum(MetricSnapshot.revenue),
        )
        .join(Campaign, Campaign.id == MetricSnapshot.campaign_id)
        .where(
            Campaign.client_account_id == client_id,
            MetricSnapshot.date >= start_date,
            MetricSnapshot.date <= end_date,
        )
        .group_by(MetricSnapshot.date)
        .order_by(MetricSnapshot.date)
    ).all()
    return [
        {
            "date": r[0],
            "spend": float(r[1] or 0),
            "clicks": int(r[2] or 0),
            "impressions": int(r[3] or 0),
            "conversions": float(r[4] or 0),
            "revenue": float(r[5] or 0) if r[5] is not None else None,
        }
        for r in rows
    ]
