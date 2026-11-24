import logging
import secrets

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    app_name: str = "Dev Log API"
    database_url: str = "sqlite:///./devlog.db"

    # Firma de los JWT. En producción TIENE que estar fija (variable de entorno SECRET_KEY):
    # si cambia, todas las sesiones se cierran.
    secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # una semana

    # Corre las migraciones de Alembic al arrancar la app.
    run_migrations: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Tolera lo que a veces se copia de Neon: psql 'postgresql://...' o la URL entre comillas.
        value = value.strip()
        if value.startswith("psql "):
            value = value[len("psql "):].strip()
        value = value.strip("'\"")
        # Neon/Render dan URLs "postgres://" o "postgresql://"; SQLAlchemy necesita saber el driver.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator("secret_key")
    @classmethod
    def ensure_secret_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            logger.warning(
                "SECRET_KEY no está definida: se genera una temporal. "
                "Las sesiones se van a cerrar cada vez que se reinicie la app."
            )
            return secrets.token_urlsafe(48)
        if len(value) < 32:
            logger.warning("SECRET_KEY es muy corta (%d caracteres): usá al menos 32.", len(value))
        return value


settings = Settings()
