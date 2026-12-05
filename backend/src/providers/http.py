import json
import math
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from .base import ProviderError


def status_error(provider: str, status: int, headers) -> ProviderError:
    if status == 401:
        return ProviderError("authentication", f"{provider} rejected its backend credential. Check the API key or token.")
    if status == 403:
        return ProviderError("access_denied", f"{provider} denied access. Check account and model permissions.")
    if status == 404:
        return ProviderError("unavailable_model", f"{provider} could not find the selected model. Check model availability.")
    if status == 429:
        value = headers.get("Retry-After", "")
        try:
            delay = int(value)
        except ValueError:
            try:
                delay = math.ceil((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                delay = 60
        return ProviderError("rate_limit", f"{provider} quota or rate limit reached. Wait or switch providers.", max(1, delay))
    if status in (408, 504):
        return ProviderError("timeout", f"{provider} took too long to respond.")
    if status == 400 or status == 422:
        return ProviderError("rejected", f"{provider} rejected this request. Check model capabilities and input.")
    return ProviderError("unavailable", f"{provider} is temporarily unavailable.")


def request_json(client: httpx.Client, provider: str, method: str, path: str, **kwargs) -> dict:
    max_bytes = 48 * 1024 * 1024
    limit = client.timeout.read
    deadline = time.monotonic() + limit if limit is not None else math.inf
    body = bytearray()
    try:
        with client.stream(method, path, **kwargs) as response:
            status, headers = response.status_code, response.headers
            if not response.is_success and status != 400:
                raise status_error(provider, status, headers)
            for chunk in response.iter_bytes():
                if time.monotonic() > deadline:
                    raise ProviderError("timeout", f"{provider} took too long to respond.")
                if len(chunk) + len(body) > max_bytes:
                    raise ProviderError("invalid_json", f"{provider} returned an oversized response.")
                body.extend(chunk)
    except httpx.TimeoutException:
        raise ProviderError("timeout", f"{provider} took too long to respond.") from None
    except httpx.RequestError:
        raise ProviderError("network", f"Cannot reach {provider}. Check the backend network and provider status.") from None

    try:
        payload = json.loads(body)
    except ValueError:
        payload = None

    if status == 400:
        error = payload.get("error") if isinstance(payload, dict) else None
        details = error.get("details") if isinstance(error, dict) else None
        if isinstance(details, list) and any(
            isinstance(item, dict) and item.get("reason") == "API_KEY_INVALID" for item in details
        ):
            status = 401
        raise status_error(provider, status, headers)

    if isinstance(payload, dict):
        return payload
    raise ProviderError("invalid_json", f"{provider} returned an invalid response.")
