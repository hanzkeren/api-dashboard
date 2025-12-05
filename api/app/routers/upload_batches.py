from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from .. import schemas
from ..dependencies import CurrentUser, get_admin_session, get_current_user, get_db_session
from ..models import Campaign, MetricSnapshot, UploadBatch, UploadBatchItem, ROLE_ADMIN

router = APIRouter(tags=["ingestion"])


@router.post("/clients/{client_id}/campaigns/{campaign_id}/metrics", response_model=schemas.UploadBatchSummary)
def stage_metric(
    client_id: str,
    campaign_id: str,
    payload: schemas.MetricInput,
    session: Session = Depends(get_admin_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    # Confirm campaign belongs to client
    campaign = session.get(Campaign, campaign_id)
    if not campaign or str(campaign.client_account_id) != client_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

    batch = UploadBatch(
        user_id=current_user.user_id,
        client_account_id=client_id,
        type="manual_form",
        status="draft",
    )
    session.add(batch)
    session.flush()

    item = UploadBatchItem(
        batch_id=batch.id,
        campaign_id=campaign_id,
        date=payload.date,
        spend=payload.spend,
        clicks=payload.clicks,
        impressions=payload.impressions,
        conversions=payload.conversions,
        revenue=payload.revenue,
        custom_metrics=payload.custom_metrics,
    )
    session.add(item)
    session.commit()
    session.refresh(batch)
    return batch


def _validate_item(session: Session, item: UploadBatchItem) -> dict:
    errors = {}

    campaign = session.get(Campaign, item.campaign_id)
    if campaign:
        if campaign.start_date and item.date < campaign.start_date:
            errors["date"] = "before campaign start"
        if campaign.end_date and item.date > campaign.end_date:
            errors["date"] = "after campaign end"
    exists = session.execute(
        select(MetricSnapshot.id).where(
            and_(MetricSnapshot.campaign_id == item.campaign_id, MetricSnapshot.date == item.date)
        )
    ).scalar_one_or_none()
    if exists:
        errors["duplicate"] = "metric already exists for date"
    return errors


@router.post("/upload-batches/{batch_id}/validate", response_model=schemas.BatchValidationResult)
def validate_batch(batch_id: int, session: Session = Depends(get_admin_session)):
    batch = session.get(UploadBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    items = session.execute(
        select(UploadBatchItem).where(UploadBatchItem.batch_id == batch_id)
    ).scalars().all()
    if not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No rows to validate")

    errors: List[dict] = []
    for item in items:
        item_errors = _validate_item(session, item)
        item.errors = item_errors
        if item_errors:
            item.status = "invalid"
            errors.append({"item_id": item.id, "errors": item_errors})
        else:
            item.status = "valid"
    batch.status = "validated" if not errors else "failed"
    batch.error_log = errors
    session.commit()
    return schemas.BatchValidationResult(batch_id=batch.id, status=batch.status, errors=errors)


@router.post("/upload-batches/{batch_id}/publish", response_model=list[schemas.MetricSnapshotOut])
def publish_batch(batch_id: int, session: Session = Depends(get_admin_session), current_user: CurrentUser = Depends(get_current_user)):
    batch = session.get(UploadBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    if batch.status not in ("validated", "draft"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Batch not ready to publish")

    items = session.execute(
        select(UploadBatchItem).where(UploadBatchItem.batch_id == batch_id, UploadBatchItem.status != "invalid")
    ).scalars().all()
    if not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid rows to publish")

    published_rows = []
    for item in items:
        # upsert into metric_snapshot
        stmt = text(
            """
            INSERT INTO metric_snapshot (
                campaign_id, date, spend, clicks, impressions, conversions, revenue, custom_metrics, source, batch_id, created_by
            ) VALUES (:campaign_id, :date, :spend, :clicks, :impressions, :conversions, :revenue, :custom_metrics, 'manual', :batch_id, :created_by)
            ON CONFLICT (campaign_id, date) DO UPDATE SET
              spend = EXCLUDED.spend,
              clicks = EXCLUDED.clicks,
              impressions = EXCLUDED.impressions,
              conversions = EXCLUDED.conversions,
              revenue = EXCLUDED.revenue,
              custom_metrics = EXCLUDED.custom_metrics,
              batch_id = EXCLUDED.batch_id,
              created_by = EXCLUDED.created_by,
              updated_at = now()
            RETURNING id, campaign_id, date, spend, clicks, impressions, conversions, revenue, custom_metrics, source, batch_id
            """
        )
        result = session.execute(
            stmt,
            {
                "campaign_id": item.campaign_id,
                "date": item.date,
                "spend": item.spend,
                "clicks": item.clicks,
                "impressions": item.impressions,
                "conversions": item.conversions,
                "revenue": item.revenue,
                "custom_metrics": item.custom_metrics,
                "batch_id": batch_id,
                "created_by": current_user.user_id,
            },
        )
        published_rows.append(result.mappings().one())
    batch.status = "published"
    session.commit()
    return [schemas.MetricSnapshotOut(**row) for row in published_rows]
