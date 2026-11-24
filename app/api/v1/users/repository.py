from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.users.schemas import UserCreate, UserUpdate
from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.models import User


class UserAlreadyExists(Exception):
    def __init__(self, field: str):
        self.field = field


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username.strip().lower()))


def create_user(db: Session, data: UserCreate) -> User:
    if db.scalar(select(User.id).where(User.username == data.username)):
        raise UserAlreadyExists("username")
    if db.scalar(select(User.id).where(func.lower(User.email) == data.email)):
        raise UserAlreadyExists("email")
    user = User(
        username=data.username,
        email=data.email,
        hashed_password=hash_password(data.password),
        display_name=data.display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, login: str, password: str) -> User | None:
    """`login` puede ser el nombre de usuario o el email."""
    login = login.strip().lower()
    user = db.scalar(select(User).where(or_(User.username == login, func.lower(User.email) == login)))
    if user is None:
        verify_password(password, DUMMY_HASH)  # mismo tiempo de respuesta exista o no
        return None
    if not user.is_active or not verify_password(password, user.hashed_password):
        return None
    return user


def update_profile(db: Session, user: User, data: UserUpdate) -> User:
    for field in data.model_fields_set:
        setattr(user, field, getattr(data, field))
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, current: str, new: str) -> bool:
    if not verify_password(current, user.hashed_password):
        return False
    user.hashed_password = hash_password(new)
    db.commit()
    return True
