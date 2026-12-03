import os
import time
from contextvars import ContextVar

CALL_EVENTS = ContextVar("openai_call_events", default=None)

import httpx


class ExtractionError(Exception):
    def __init__(self, message="The provider could not produce a valid extraction.", *, timeout=False, candidate=None):
        super().__init__(message)
        self.timeout = timeout
        self.candidate = candidate


class OpenAIClient:
    def __init__(self, model=None):
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        self.key = os.getenv("OPENAI_API_KEY", "")

    def chat(self, messages, **kwargs):
        if not self.key:
            raise ExtractionError("OPENAI_API_KEY is required in openai mode.")
        for attempt in range(2):
            event = {"attempt": attempt+1, "model": self.model, "usage": None, "error": None}
            started = time.monotonic()
            events = CALL_EVENTS.get()
            try:
                with httpx.Client(timeout=30.0) as client:
                    response = client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {self.key}"},
                        json={"model": self.model, "messages": messages, "max_completion_tokens":2048, **({"reasoning_effort":"none"} if self.model.startswith("gpt-5.4") else {}), **kwargs},
                    )
                event["http_status"] = response.status_code
                if response.status_code in {429, 500, 502, 503, 504} and attempt == 0:
                    time.sleep(0.5)
                    continue
                response.raise_for_status()
                body = response.json()
                event["usage"] = body.get("usage")
                event["returned_model"] = body.get("model")
                choice = body["choices"][0]
                if choice["finish_reason"] not in {"stop", "tool_calls"}:
                    raise ExtractionError("The provider response was incomplete.")
                message = choice["message"]
                if message.get("refusal"):
                    raise ExtractionError("The provider declined to process this input.")
                return message
            except httpx.TimeoutException as exc:
                event["error"] = "timeout"
                if attempt == 0:
                    continue
                raise ExtractionError("The provider request timed out.", timeout=True) from exc
            except httpx.HTTPStatusError as exc:
                event["error"] = "http_error"
                raise ExtractionError("The provider request failed; check credentials, model access and usage limits.") from exc
            except (httpx.RequestError, KeyError, ValueError, IndexError) as exc:
                event["error"] = "transport_or_response_error"
                raise ExtractionError() from exc
            finally:
                event['elapsed_seconds'] = time.monotonic() - started
                if events is not None:
                    events.append(event)
