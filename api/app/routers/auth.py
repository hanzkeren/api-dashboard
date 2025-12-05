from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from .. import schemas
from ..config import settings
from ..db import SessionLocal
from ..dependencies import CurrentUser, get_current_user, load_user_client_ids
from ..models import AppUser, ROLE_ADMIN, ROLE_CLIENT
from ..security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=schemas.Token)
def login(payload: schemas.LoginRequest):
    session = SessionLocal()
    try:
        user = session.execute(select(AppUser).where(AppUser.email == payload.email)).scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        if not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        if user.status != "active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User disabled")

        client_ids = []
        if user.role == ROLE_CLIENT:
            client_ids = [str(cid) for cid in load_user_client_ids(session, user.id)]
        token, expires_at = create_access_token(user.id, user.role, client_ids)
        return schemas.Token(access_token=token, expires_at=expires_at)
    finally:
        session.close()


@router.get("/me", response_model=schemas.UserOut)
def me(current_user: CurrentUser = Depends(get_current_user)):
    session = SessionLocal()
    try:
        user = session.get(AppUser, current_user.user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user
    finally:
        session.close()
