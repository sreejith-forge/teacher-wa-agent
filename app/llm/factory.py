from app.config import settings
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider
from app.llm.openai_compat import OpenAICompatProvider


from app.config import settings
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider
from app.llm.openai_compat import OpenAICompatProvider


def get_llm_provider(model_override: str | None = None) -> LLMProvider:
    provider = settings.llm_provider.lower()
    model = model_override or settings.llm_model
    if provider == "gemini":
        return GeminiProvider(api_key=settings.llm_api_key, default_model=model)
    if provider in {"openai_compat", "openai", "ollama", "openrouter"}:
        return OpenAICompatProvider(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            default_model=model,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")