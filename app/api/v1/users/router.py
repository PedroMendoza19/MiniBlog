from fastapi import APIRouter, HTTPException, status

from app.api.deps import DB, CurrentUser
from app.api.v1.entries import repository as entries_repository
from app.api.v1.entries.schemas import StreakRead
from app.api.v1.users import repository
from app.api.v1.users.schemas import PasswordChange, UserPrivate, UserPublic, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


class UserProfile(UserPublic):
    stats: StreakRead


@router.get("/me", response_model=UserPrivate, summary="Mi perfil")
def read_me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserPrivate, summary="Editar mi perfil")
def update_me(data: UserUpdate, user: CurrentUser, db: DB):
    return repository.update_profile(db, user, data)


@router.put("/me/password", status_code=status.HTTP_204_NO_CONTENT, summary="Cambiar mi contraseña")
def change_my_password(data: PasswordChange, user: CurrentUser, db: DB):
    if not repository.change_password(db, user, data.current_password, data.new_password):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"field": "current_password", "msg": "La contraseña actual no es correcta"},
        )


@router.get("/{username}", response_model=UserProfile, summary="Perfil público de un usuario")
def read_user(username: str, db: DB):
    user = repository.get_by_username(db, username)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No existe el usuario '{username}'")
    stats = entries_repository.get_streak(db, author_id=user.id)
    return UserProfile(**UserPublic.model_validate(user).model_dump(), stats=stats)
