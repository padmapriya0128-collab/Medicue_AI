import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    pass


class LLMUnavailableError(LLMError):
    pass


class LLMService:
    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> str:
        if settings.LLM_PROVIDER != "openai_compatible":
            raise LLMUnavailableError(
                "No LLM provider is configured (LLM_PROVIDER is unsupported)."
            )
        if not settings.LLM_BASE_URL or not settings.LLM_MODEL:
            raise LLMUnavailableError(
                "No LLM provider is configured (LLM_BASE_URL and LLM_MODEL are required)."
            )

        headers = {"Content-Type": "application/json"}
        if settings.LLM_API_KEY:
            headers["Authorization"] = f"Bearer {settings.LLM_API_KEY}"

        payload: dict = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "temperature": settings.LLM_TEMPERATURE,
            "max_tokens": max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async def _post(req_payload: dict):
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.LLM_TIMEOUT_SECONDS)
            ) as client:
                return await client.post(
                    settings.LLM_BASE_URL.rstrip("/") + "/chat/completions",
                    headers=headers,
                    json=req_payload,
                )

        try:
            response = await _post(payload)
            if json_mode and response.status_code == 400:
                payload.pop("response_format", None)
                response = await _post(payload)
        except httpx.TimeoutException as exc:
            raise LLMError("LLM request timed out.") from exc
        except httpx.HTTPError as exc:
            raise LLMError("LLM provider is unavailable.") from exc

        if response.status_code == 429:
            raise LLMError("LLM rate limit reached.")
        if response.status_code >= 400:
            raise LLMError("LLM provider returned an error.")

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            raise LLMError("Malformed LLM response.") from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM returned an empty response.")
        return content


def get_llm_service() -> LLMService:
    return LLMService()