from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    IS_DB_CONNECT: bool = False

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str
    DB_USER: str
    SUPABASE_PASSWORD: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()