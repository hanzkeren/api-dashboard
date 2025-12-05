from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas
from ..dependencies import CurrentUser, get_db_session
from ..models import ClientAccount

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=list[schemas.ClientOut])
def list_clients(session: Session = Depends(get_db_session)):
    rows = session.execute(select(ClientAccount)).scalars().all()
    return rows


@router.get("/{client_id}", response_model=schemas.ClientOut)
def get_client(client_id: str, session: Session = Depends(get_db_session)):
    client = session.get(ClientAccount, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client
