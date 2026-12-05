from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite+aiosqlite:///./messenger_local.db"
    
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()


@lru_cache()
def get_settings():
    return Settings()

settings = get_settings()