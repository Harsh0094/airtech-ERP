from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Airtech ERP API"
    APP_VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"
    DEBUG: bool = True
    DATABASE_URL: str = ""
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ATTACHMENT_STORAGE_PATH: str = "uploads"
    # Browser origins allowed to call the API (the Vite dev server by default).
    # In .env, give a JSON list: CORS_ORIGINS=["http://localhost:5173"]
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Optional regex for extra origins, e.g. every PC on the office LAN:
    # CORS_ORIGIN_REGEX=^http://192\.168\.1\.\d{1,3}:5173$
    CORS_ORIGIN_REGEX: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
