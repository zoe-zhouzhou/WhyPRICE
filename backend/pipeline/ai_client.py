"""Shared OpenRouter AI client with automatic free-model fallback.

Free models are rate-limited per provider. This module tries them in order
until one succeeds, so the app stays functional even when one is rate-limited.
"""

import logging
from typing import Optional

from openai import OpenAI, RateLimitError

from backend.config import settings

logger = logging.getLogger(__name__)

# Free models in priority order — diverse providers to avoid single-provider rate limits.
# Google AI Studio, OpenAI OSS infra, MiniMax, StepFun, Nvidia, Arcee — NOT all Venice.
FREE_MODELS = [
    "google/gemma-3-27b-it:free",          # Google AI Studio
    "openai/gpt-oss-120b:free",             # OpenAI infra
    "openai/gpt-oss-20b:free",              # OpenAI infra (faster)
    "minimax/minimax-m2.5:free",            # MiniMax
    "stepfun/step-3.5-flash:free",          # StepFun
    "nvidia/nemotron-3-super-120b-a12b:free",  # Nvidia
    "google/gemma-3-12b-it:free",           # Google AI Studio (smaller)
    "z-ai/glm-4.5-air:free",               # Zhipu AI
    "arcee-ai/trinity-large-preview:free",  # Arcee
    "meta-llama/llama-3.3-70b-instruct:free",  # Venice (fallback)
]


def chat(
    prompt: str,
    max_tokens: int = 2048,
    model: Optional[str] = None,
) -> str:
    """Call OpenRouter with automatic free-model fallback.

    Args:
        prompt: User message content.
        max_tokens: Max tokens for the response.
        model: Override model. If None, tries FREE_MODELS in order.

    Returns:
        Response text. Raises RuntimeError if all models are exhausted.
    """
    client = OpenAI(
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
    )

    candidates = [model] if model else FREE_MODELS

    last_err: Exception = RuntimeError("No models configured")
    for m in candidates:
        try:
            response = client.chat.completions.create(
                model=m,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
                timeout=90,
            )
            content = response.choices[0].message.content or ""
            if content:
                if m != candidates[0]:
                    logger.info("ai_client: used fallback model %s", m)
                return content
        except RateLimitError as e:
            logger.warning("ai_client: %s rate-limited, trying next. %s", m, e)
            last_err = e
        except Exception as e:
            logger.warning("ai_client: %s failed: %s", m, e)
            last_err = e

    raise RuntimeError(f"All OpenRouter models exhausted. Last error: {last_err}")
