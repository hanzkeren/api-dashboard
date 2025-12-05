from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..dependencies import get_db_session
from ..models import Campaign

router = APIRouter(prefix="/clients/{client_id}/campaigns", tags=["campaigns"])


@router.get("", response_model=list[schemas.CampaignOut])
def list_campaigns(client_id: str, session: Session = Depends(get_db_session)):
    rows = session.execute(select(Campaign).where(Campaign.client_account_id == client_id)).scalars().all()
    return rows


@router.get("/{campaign_id}", response_model=schemas.CampaignOut)
def get_campaign(client_id: str, campaign_id: str, session: Session = Depends(get_db_session)):
    campaign = session.get(Campaign, campaign_id)
    if not campaign or str(campaign.client_account_id) != client_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    return campaign
