import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

USERNAME_RE = re.compile(r"^[a-z0-9_]+$")
RESERVED_USERNAMES = {"admin", "api", "me", "new", "login", "logout", "register", "settings", "static", "docs"}


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30, examples=["ada_lovelace"])
    email: EmailStr = Field(examples=["ada@example.com"])
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=60)

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        value = value.strip().lower()
        if not USERNAME_RE.fullmatch(value):
            raise ValueError("Solo letras minúsculas, números y guion bajo")
        if value in RESERVED_USERNAMES:
            raise ValueError("Ese nombre de usuario está reservado")
        return value

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("display_name")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=60)
    bio: str | None = Field(default=None, max_length=280)

    @field_validator("display_name", "bio")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class AuthorRead(BaseModel):
    """Lo mínimo para mostrar el autor de una entry."""

    model_config = ConfigDict(from_attributes=True)

    username: str
    display_name: str | None


class UserPublic(AuthorRead):
    bio: str | None
    created_at: datetime


class UserPrivate(UserPublic):
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPrivate
