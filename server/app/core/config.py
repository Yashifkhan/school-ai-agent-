from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    IS_DB_CONNECT: bool = False
    CORS_ALLOWED_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = ""
    DB_USER: str = ""
    SUPABASE_PASSWORD: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_database_settings(self) -> "Settings":
        if self.IS_DB_CONNECT and not all(
            (self.DB_NAME, self.DB_USER, self.SUPABASE_PASSWORD)
        ):
            raise ValueError(
                "IS_DB_CONNECT=true requires DB_NAME, DB_USER, and "
                "SUPABASE_PASSWORD."
            )
        return self


settings = Settings()