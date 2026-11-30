import os
import time
from typing import Protocol, TypeVar

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from radar_cmf.config import GEMINI_MIN_INTERVAL_SECONDS, GEMINI_MODEL

REQUEST_TIMEOUT_MS = 60_000

T = TypeVar("T", bound=BaseModel)


class LlmClient(Protocol):
    def generate_json(self, prompt: str, schema: type[T]) -> T: ...


class FakeLlm:
    """Returns the queued responses in order and records the prompts it received."""

    def __init__(self, responses: list[BaseModel]) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.prompts.append(prompt)
        return self.responses.pop(0)


def _is_transient(error: BaseException) -> bool:
    if isinstance(error, errors.APIError):
        return error.code in (429, 500, 503, 504)
    return isinstance(error, httpx.TransportError)


class GeminiClient:
    """Gemini API (free tier) with structured JSON output, a minimum wait between requests and backoff on 429/5xx."""

    def __init__(self, model: str = GEMINI_MODEL, min_interval_seconds: float = GEMINI_MIN_INTERVAL_SECONDS) -> None:
        load_dotenv()
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS))
        self.model = model
        self.min_interval_seconds = min_interval_seconds
        self._last_request = 0.0

    def _request(self, prompt: str, schema: type[BaseModel]) -> str:
        wait = self._last_request + self.min_interval_seconds - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        config = types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0)
        return self.client.models.generate_content(model=self.model, contents=prompt, config=config).text

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        retrying = Retrying(
            retry=retry_if_exception(_is_transient),
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=20, max=120),
            reraise=True,
        )
        for attempt in range(2):
            text = retrying(self._request, prompt, schema)
            try:
                return schema.model_validate_json(text)
            except ValidationError:
                if attempt == 1:
                    raise
        raise AssertionError("unreachable")
