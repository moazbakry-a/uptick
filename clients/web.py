"""One careful way to call a web service: clear errors, no keys in messages, polite waiting."""

import time
from collections.abc import Callable, Mapping

import requests
from pydantic import SecretStr

from clients.errors import KeyProblem, LimitReached, ServiceError

TRIES = 3
LONGEST_WAIT = 65  # seconds. A service that asks for more has a daily or monthly limit.


def call_json(
    session: requests.Session,
    method: str,
    url: str,
    *,
    service: str,
    key: SecretStr,
    headers: dict,
    params: dict | None = None,
    body: dict | None = None,
    timeout: int = 60,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[dict, Mapping[str, str]]:
    """Returns the JSON answer and the response headers, or raises a ServiceError."""
    response = None
    for turn in range(1, TRIES + 1):
        try:
            response = session.request(
                method, url, headers=headers, params=params, json=body, timeout=timeout
            )
        except requests.RequestException as error:
            # No automatic retry: a request that timed out may already be charged.
            name = type(error).__name__
            raise ServiceError(
                f"{service} did not answer ({name}). Check your internet connection and try again."
            ) from None
        if response.status_code != 429:
            break
        wait = seconds_to_wait(response.headers)
        if turn == TRIES or wait > LONGEST_WAIT:
            raise LimitReached(f"The limit of {service} is reached. {detail_of(response, key)}")
        sleep(wait)

    _raise_for_problem(response, service, key)
    try:
        return response.json(), response.headers
    except ValueError:
        raise ServiceError(f"{service} sent an answer that is not JSON.") from None


def _raise_for_problem(response, service: str, key: SecretStr) -> None:
    code = response.status_code
    if code < 400:
        return
    detail = detail_of(response, key)
    if code == 401:
        raise KeyProblem(f"{service} refused the key. Check it in the .env file. {detail}")
    if code == 402:
        raise LimitReached(f"{service} has not enough credits left. {detail}")
    if code == 403:
        raise KeyProblem(f"{service} refused the request. Check your key and plan. {detail}")
    if code >= 500:
        raise ServiceError(f"{service} has a problem right now ({code}). Try again later.")
    raise ServiceError(f"{service} did not accept the request ({code}). {detail}")


def detail_of(response, key: SecretStr) -> str:
    """The short explanation of the service, without the key."""
    try:
        answer = response.json()
        error = answer.get("error", answer) if isinstance(answer, dict) else answer
        if isinstance(error, dict):
            error = error.get("description") or error.get("message") or error.get("title") or ""
    except ValueError:
        error = response.text
    return hide_key(" ".join(str(error).split())[:200], key)


def hide_key(text: str, key: SecretStr) -> str:
    secret = key.get_secret_value()
    return text.replace(secret, "***") if secret else text


def seconds_to_wait(headers: Mapping[str, str], default: float = 5.0) -> float:
    for name in ("Retry-After", "RateLimit-Reset"):
        try:
            return max(1.0, float(headers.get(name, "")))
        except ValueError:
            continue
    return default
