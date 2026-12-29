from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    wa_access_token: str = Field(
        default="",
        validation_alias=AliasChoices("WA_ACCESS_TOKEN", "WHATSAPP_ACCESS_TOKEN"),
    )
    wa_phone_number_id: str = Field(
        default="",
        validation_alias=AliasChoices("WA_PHONE_NUMBER_ID", "WHATSAPP_PHONE_NUMBER_ID"),
    )
    whatsapp_api_version: str = Field(
        default="v21.0",
        validation_alias=AliasChoices("WHATSAPP_API_VERSION", "WA_API_VERSION"),
    )
    wa_verify_token: str = Field(
        default="",
        validation_alias=AliasChoices("WA_VERIFY_TOKEN", "WHATSAPP_VERIFY_TOKEN"),
    )

    app_env: str = "dev"
    teacher_wa_number: str = ""
    wa_dry_run: bool = True
    database_url: str = "postgresql+psycopg://teacher:teacher@localhost:5432/teacher_wa"
    redis_url: str = "redis://localhost:6379/0"

    llm_provider: str = "gemini"
    llm_api_key: str = ""
    llm_model: str = ""
    emergency_llm_model: str = ""
    llm_base_url: str = ""

settings = Settings()