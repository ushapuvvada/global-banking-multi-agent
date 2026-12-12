"""
Model configuration for the Global Banking Multi-Agent Platform.

Supports both Streamlit Cloud (`st.secrets`) and local `.env` / environment
variables, prioritizing `GROQ_API_KEY` with `openai/gpt-oss-120b`.
"""

import os
from typing import Type

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv(override=False)

GROQ_MODEL = "openai/gpt-oss-120b"
DEEPSEEK_MODEL = "deepseek-chat"


def _get_secret(key: str) -> str:
    """Read a secret from Streamlit secrets first, then environment variables."""
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.getenv(key, "").strip()


def which_provider() -> str:
    """Return the active LLM provider name ('Groq', 'DeepSeek', or 'none')."""
    if _get_secret("GROQ_API_KEY"):
        return "Groq"
    if _get_secret("DEEPSEEK_API_KEY"):
        return "DeepSeek"
    return "none"


def get_model(temperature: float = 0.0, max_tokens: int = 800):
    """Return a configured chat model for Groq (openai/gpt-oss-120b) or DeepSeek."""
    provider = which_provider()
    if provider == "Groq":
        from langchain_groq import ChatGroq

        api_key = _get_secret("GROQ_API_KEY")
        # openai/gpt-oss-120b uses reasoning tokens inside max_tokens;
        # add headroom so structured/final answers are never truncated.
        return ChatGroq(
            model=GROQ_MODEL,
            api_key=api_key,
            temperature=temperature,
            max_tokens=max_tokens + 700,
            reasoning_effort="low",
            max_retries=8,
        )
    if provider == "DeepSeek":
        from langchain_deepseek import ChatDeepSeek

        api_key = _get_secret("DEEPSEEK_API_KEY")
        return ChatDeepSeek(
            model=DEEPSEEK_MODEL,
            api_key=api_key,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    raise RuntimeError(
        "No API key found. Add GROQ_API_KEY to .streamlit/secrets.toml or .env."
    )


def with_structured_output_safe(model, schema: Type[BaseModel]):
    """Bind structured output using json_schema on Groq to avoid tool_use_failed errors."""
    if which_provider() == "Groq":
        return model.with_structured_output(schema, method="json_schema")
    return model.with_structured_output(schema)

