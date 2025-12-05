from typing import List
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select

from .db import get_scoped_session
from .models import AppUser, ROLE_ADMIN, ROLE_CLIENT, UserClientAccount
from .schemas import TokenData
from .security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


class CurrentUser(TokenData):
    pass


def get_current_user(token: str = Depends(oauth2_scheme)) -> CurrentUser:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        user_id = int(payload.get("sub"))
        role = payload.get("role")
        client_ids = payload.get("client_ids", [])
    except (JWTError, TypeError, ValueError):
        raise credentials_exception
    if role not in (ROLE_ADMIN, ROLE_CLIENT):
        raise credentials_exception
    return CurrentUser(user_id=user_id, role=role, client_ids=client_ids)


def get_db_session(current_user: CurrentUser = Depends(get_current_user)):
    with get_scoped_session(current_user.role, [str(cid) for cid in current_user.client_ids]) as session:
        yield session


def get_admin_session(current_user: CurrentUser = Depends(get_current_user)):
    if current_user.role != ROLE_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    with get_scoped_session(current_user.role, []) as session:
        yield session


def load_user_client_ids(session, user_id: int) -> List[UUID]:
    rows = session.execute(
        select(UserClientAccount.client_account_id).where(UserClientAccount.user_id == user_id)
    ).all()
    return [row[0] for row in rows]
