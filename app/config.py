from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    wa_verify_token: str = "dev-verify-token"
    wa_access_token: str = ""
    wa_phone_number_id: str = ""
    teacher_wa_number: str = ""
    wa_dry_run: bool = True
    database_url: str = "postgresql+psycopg://teacher:teacher@localhost:5432/teacher_wa"
    redis_url: str = "redis://localhost:6379/0"

settings = Settings()