from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./daymark.db"
    jwt_secret: str = "development-only-change-me"
    access_token_minutes: int = 10080
    frontend_origin: str = "http://localhost:3000"
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.com"
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")


settings = Settings()
