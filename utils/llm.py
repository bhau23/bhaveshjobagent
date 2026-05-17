"""
LLM helper utilities.

Wraps Gemini API calls with retry logic, rate limiting, and error handling.
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional

import google.generativeai as genai
from loguru import logger
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from config.settings import GEMINI_API_KEY, LLM_MAX_RETRIES


# ── Configure Gemini SDK ───────────────────────────────────────

_configured: bool = False


def _ensure_configured() -> None:
    """Configure the Gemini SDK once with the API key."""
    global _configured
    if not _configured and GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        _configured = True


# ── Retry Decorator ────────────────────────────────────────────

_gemini_retry = retry(
    stop=stop_after_attempt(LLM_MAX_RETRIES),
    wait=wait_exponential(multiplier=2, min=4, max=60),
    retry=retry_if_exception_type((Exception,)),
    before_sleep=lambda retry_state: logger.warning(
        f"Gemini retry #{retry_state.attempt_number} after error: "
        f"{retry_state.outcome.exception() if retry_state.outcome else 'unknown'}"
    ),
)


# ── Flash (Free Tier) ─────────────────────────────────────────

@_gemini_retry
def call_gemini_flash(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_output_tokens: int = 8192,
) -> str:
    """
    Call Gemini 2.5 Flash via Google AI Studio (free tier).

    Uses gemini-2.5-flash for reliable structured JSON output.

    Args:
        system_prompt: System-level instruction.
        user_prompt: The user/job data prompt.
        temperature: Sampling temperature (lower = more deterministic).
        max_output_tokens: Maximum response length.

    Returns:
        Raw text response from the model.

    Raises:
        Exception: After max retries exhausted.
    """
    _ensure_configured()

    model = genai.GenerativeModel(
        model_name="gemini-3.1-flash",
        system_instruction=system_prompt,
        generation_config=genai.GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_mime_type="application/json",
        ),
    )

    response = model.generate_content(user_prompt)
    return _extract_text(response)


@_gemini_retry
def call_gemini_pro(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_output_tokens: int = 2048,
) -> str:
    """
    Call Gemini 3.1 Pro via Google AI Studio.

    Uses the same google-generativeai SDK but targets the Pro model.
    For Vertex AI billing, set up via GOOGLE_CLOUD_PROJECT env var.

    Args:
        system_prompt: System-level instruction.
        user_prompt: The user/job data prompt.
        temperature: Sampling temperature (higher = more creative).
        max_output_tokens: Maximum response length.

    Returns:
        Raw text response from the model.
    """
    _ensure_configured()

    model = genai.GenerativeModel(
        model_name="gemini-3.1-pro",
        system_instruction=system_prompt,
        generation_config=genai.GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        ),
    )

    response = model.generate_content(user_prompt)
    return _extract_text(response)


def _extract_text(response) -> str:
    """
    Safely extract text from a Gemini response.

    Handles thinking models where response.text may raise ValueError
    if there are multiple parts (thinking + text). Skips thought parts.

    Args:
        response: Gemini GenerateContentResponse.

    Returns:
        Combined text content from all non-thinking parts.
    """
    # Try the simple path first
    try:
        text = response.text
        if text:
            return text
    except (ValueError, AttributeError):
        pass

    # Fall back to extracting from parts directly
    if response.candidates:
        candidate = response.candidates[0]
        if hasattr(candidate, 'content') and candidate.content:
            parts = candidate.content.parts
            text_parts = []
            for part in parts:
                # Skip thinking/thought parts
                if hasattr(part, 'thought') and part.thought:
                    continue
                if hasattr(part, 'text') and part.text:
                    text_parts.append(part.text)
            if text_parts:
                return "\n".join(text_parts)

    # Check if there's a safety block or other issue
    if response.candidates:
        candidate = response.candidates[0]
        finish_reason = getattr(candidate, 'finish_reason', None)
        safety_ratings = getattr(candidate, 'safety_ratings', None)
        raise ValueError(
            f"No text in response. finish_reason={finish_reason}, "
            f"safety_ratings={safety_ratings}"
        )

    raise ValueError(f"No candidates in response. prompt_feedback={response.prompt_feedback}")


def parse_json_response(text: str) -> dict[str, Any]:
    """
    Parse JSON from LLM response, handling markdown code fences,
    thinking blocks, and other non-JSON preambles.

    Args:
        text: Raw LLM response text, possibly wrapped in ```json...```

    Returns:
        Parsed dictionary.

    Raises:
        json.JSONDecodeError: If response is not valid JSON.
    """
    import re

    cleaned = text.strip()

    # Strip markdown code fences if present
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        cleaned = "\n".join(lines)

    # Try direct parse first
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Try to extract JSON object from mixed text (thinking + json)
    match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # Last resort: find the last { and try from there
    last_brace = cleaned.rfind('{')
    if last_brace >= 0:
        candidate = cleaned[last_brace:]
        # Try to balance braces
        depth = 0
        end = -1
        for i, ch in enumerate(candidate):
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end > 0:
            try:
                return json.loads(candidate[:end])
            except json.JSONDecodeError:
                pass

    # Nothing worked — raise with original text
    raise json.JSONDecodeError(f"Could not extract JSON from response", cleaned, 0)


class RateLimiter:
    """
    Simple token-bucket rate limiter for API calls.

    Ensures we don't exceed requests-per-minute limits.
    """

    def __init__(self, max_per_minute: int = 15) -> None:
        """
        Initialize rate limiter.

        Args:
            max_per_minute: Maximum requests allowed per minute.
        """
        self.max_per_minute: int = max_per_minute
        self.timestamps: list[float] = []

    def wait_if_needed(self) -> None:
        """Block until a request slot is available."""
        now = time.time()
        # Remove timestamps older than 60 seconds
        self.timestamps = [t for t in self.timestamps if now - t < 60]

        if len(self.timestamps) >= self.max_per_minute:
            sleep_time = 60 - (now - self.timestamps[0]) + 0.5
            if sleep_time > 0:
                logger.info(f"Rate limit: sleeping {sleep_time:.1f}s")
                time.sleep(sleep_time)

        self.timestamps.append(time.time())
