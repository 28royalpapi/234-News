from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "234 Newsroom"
    environment: str = "development"
    database_url: str = "sqlite:///./234_newsroom.db"
    timezone: str = "Africa/Lagos"
    ingestion_user_agent: str = "234NewsroomBot/0.1"
    ingestion_timeout_seconds: int = 20
    ingestion_max_articles_per_source: int = 20
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
