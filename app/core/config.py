from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    port: int = 8000
    environment: str = "development"
    log_level: str = "INFO"
    data_dir: Path = Path("data")
    require_ml: bool = False
    load_transformer: bool = True
    content_base_url: str = "https://kurs.alfabank.ru"
    image_base_url: str | None = None
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    cors_allow_credentials: bool = True

    @field_validator("log_level")
    @classmethod
    def valid_log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Unsupported log level")
        return value

    @model_validator(mode="after")
    def valid_cors(self):
        if "*" in self.cors_origins and self.cors_allow_credentials:
            raise ValueError("Wildcard origins require CORS_ALLOW_CREDENTIALS=false")
        return self
