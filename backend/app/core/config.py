import base64
import hashlib
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "APOLONET Voucher Manager"
    ENVIRONMENT: str = "development"  # "development" o "production"
    DATABASE_URL: str = "postgresql+psycopg://apolonet:apolonet_local_pass_2026@localhost:5432/apolonet_vouchers"
    JWT_SECRET: str = "apolonet_dev_jwt_secret_change_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    FERNET_KEY: str = ""
    CORS_ORIGINS: str = "*"

    MIKROTIK_MODE: str = "mock"  # "mock" o "real"
    MIKROTIK_DEFAULT_HOST: str = "192.168.10.1"
    MIKROTIK_DEFAULT_PORT: int = 8728
    MIKROTIK_DEFAULT_USER: str = "apolonet_admin"
    MIKROTIK_DEFAULT_PASSWORD: str = "CAMBIA_ESTA_CLAVE_SEGURA_2026!"

    TZ: str = "America/La_Paz"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return "postgresql+psycopg://" + v[len("postgres://"):]
            if v.startswith("postgresql://"):
                return "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    def get_cors_origins(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def get_fernet_key(self) -> bytes:
        if self.FERNET_KEY:
            try:
                raw = self.FERNET_KEY.encode()
                if len(base64.urlsafe_b64decode(raw)) == 32:
                    return raw
            except Exception:
                pass
        if self.ENVIRONMENT.lower() == "production":
            raise ValueError("FERNET_KEY válida (32 bytes base64) es obligatoria en producción.")
        digest = hashlib.sha256(b"dev-only-fernet:" + self.JWT_SECRET.encode()).digest()
        return base64.urlsafe_b64encode(digest)


settings = Settings()
