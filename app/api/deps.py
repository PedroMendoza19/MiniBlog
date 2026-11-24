"""Dependencias compartidas: sesión de base y usuario actual.

El token se acepta de dos lugares:
- Header `Authorization: Bearer <token>` (clientes de la API y el botón Authorize de /docs)
- Cookie httpOnly `access_token` (el front)
"""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_access_token
from app.models import User

COOKIE_NAME = "access_token"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

DB = Annotated[Session, Depends(get_db)]


def _token_from_request(request: Request, bearer: str | None) -> str | None:
    return bearer or request.cookies.get(COOKIE_NAME)


def get_current_user_optional(
    request: Request,
    db: DB,
    bearer: Annotated[str | None, Depends(oauth2_scheme)] = None,
) -> User | None:
    token = _token_from_request(request, bearer)
    if not token:
        return None
    user_id = decode_access_token(token)
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(user: Annotated[User | None, Depends(get_current_user_optional)]) -> User:
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Tenés que iniciar sesión",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentUserOptional = Annotated[User | None, Depends(get_current_user_optional)]
