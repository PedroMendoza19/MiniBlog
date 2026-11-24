from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import COOKIE_NAME, DB, CurrentUser
from app.api.v1.users import repository
from app.api.v1.users.schemas import Token, UserCreate, UserPrivate
from app.core.config import settings
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,  # el JS de la página no puede leerla
        samesite="lax",  # no viaja en POST/DELETE desde otros sitios (CSRF)
        secure=request.url.scheme == "https",
        path="/",
    )


def _token_response(request: Request, response: Response, user) -> Token:
    token = create_access_token(user.id)
    _set_session_cookie(response, request, token)
    return Token(access_token=token, user=UserPrivate.model_validate(user))


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED, summary="Crear una cuenta")
def register(data: UserCreate, request: Request, response: Response, db: DB):
    try:
        user = repository.create_user(db, data)
    except repository.UserAlreadyExists as exc:
        message = "Ese nombre de usuario ya existe" if exc.field == "username" else "Ese email ya está registrado"
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"field": exc.field, "msg": message})
    return _token_response(request, response, user)


@router.post("/login", response_model=Token, summary="Iniciar sesión (usuario o email + contraseña)")
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    response: Response,
    db: DB,
):
    user = repository.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _token_response(request, response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Cerrar sesión (borra la cookie)")
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserPrivate, summary="Usuario de la sesión actual")
def me(user: CurrentUser):
    return user
