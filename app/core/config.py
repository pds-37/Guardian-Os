from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "GuardianOS"
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/guardianos.db"
    JWT_SECRET_KEY: str = Field(min_length=32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1, le=60)
    ENABLE_REGISTRATION: bool = False
    APPROVAL_TTL_SECONDS: int = Field(default=300, ge=1, le=3600)
    MAX_BODY_BYTES: int = Field(default=65536, ge=1024, le=1048576)
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def reject_placeholder(cls, value: str) -> str:
        if value.lower().startswith(("change", "replace", "example")):
            raise ValueError("Generate a random JWT_SECRET_KEY; placeholders are rejected")
        return value

    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        return self.DATABASE_URL

    model_config = SettingsConfigDict(
        env_file=".env", case_sensitive=True, extra="ignore", hide_input_in_errors=True
    )


settings = Settings()
