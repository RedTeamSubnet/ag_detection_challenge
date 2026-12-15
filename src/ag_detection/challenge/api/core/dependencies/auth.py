import hmac

from fastapi import Security
from fastapi.security import APIKeyHeader

from api.config import config
from api.core.constants import ErrorCodeEnum
from api.core.exceptions import BaseHTTPException

_auth_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def auth_api_key(api_key: str | None = Security(_auth_header)) -> None:
    """Protect POST /score. Constant-time comparison against the configured key."""

    if (not api_key) or (not isinstance(api_key, str)) or (not api_key.strip()):
        raise BaseHTTPException(
            error_enum=ErrorCodeEnum.UNAUTHORIZED,
            message="Not authenticated!",
            headers={"WWW-Authenticate": 'X-API-Key error="missing_api_key"'},
        )

    _expected = config.challenge.api_key.get_secret_value()
    if not hmac.compare_digest(api_key.encode("utf-8"), _expected.encode("utf-8")):
        raise BaseHTTPException(
            error_enum=ErrorCodeEnum.UNAUTHORIZED,
            message="Invalid API key!",
            headers={"WWW-Authenticate": 'X-API-Key error="invalid_api_key"'},
        )

    return


__all__ = [
    "auth_api_key",
]
