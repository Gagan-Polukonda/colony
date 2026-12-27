from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    postgres_user : str
    postgres_password : SecretStr
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:"
            f"{self.postgres_password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
