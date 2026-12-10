from enum import StrEnum


class ErrorCode(StrEnum):
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    INVALID_CONFIGURATION = "INVALID_CONFIGURATION"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    ACCESS_DENIED = "ACCESS_DENIED"
    REQUEST_TIMEOUT = "REQUEST_TIMEOUT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    STREAM_INTERRUPTED = "STREAM_INTERRUPTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_DEFAULT_MESSAGES = {
    ErrorCode.PROVIDER_UNAVAILABLE: "The model provider is unavailable.",
    ErrorCode.MODEL_NOT_FOUND: "Model not found.",
    ErrorCode.INVALID_CONFIGURATION: "Invalid configuration.",
    ErrorCode.AUTHENTICATION_FAILED: "Authentication required.",
    ErrorCode.ACCESS_DENIED: "You do not have access to this resource.",
    ErrorCode.REQUEST_TIMEOUT: "The model provider did not respond in time.",
    ErrorCode.RATE_LIMIT_EXCEEDED: "The model provider is rate limiting requests. Try again later.",
    ErrorCode.STREAM_INTERRUPTED: "The response stream was interrupted.",
    ErrorCode.INTERNAL_ERROR: "An internal error occurred.",
}

_DEFAULT_STATUS = {
    ErrorCode.PROVIDER_UNAVAILABLE: 503,
    ErrorCode.MODEL_NOT_FOUND: 404,
    ErrorCode.INVALID_CONFIGURATION: 400,
    ErrorCode.AUTHENTICATION_FAILED: 401,
    ErrorCode.ACCESS_DENIED: 403,
    ErrorCode.REQUEST_TIMEOUT: 504,
    ErrorCode.RATE_LIMIT_EXCEEDED: 429,
    ErrorCode.STREAM_INTERRUPTED: 502,
    ErrorCode.INTERNAL_ERROR: 500,
}

# Provider-side failures are the server's problem, not the caller's: a bad Anthropic key
# must not look like the user's session expired (401) or a missing Veronica model (404).
_PROVIDER_MESSAGES = {
    ErrorCode.AUTHENTICATION_FAILED: "The model provider rejected the configured credentials.",
    ErrorCode.MODEL_NOT_FOUND: "The model provider does not recognise the configured model.",
    ErrorCode.INVALID_CONFIGURATION: "The model provider rejected the request or configuration.",
    ErrorCode.INTERNAL_ERROR: "The model provider returned an unexpected error.",
}
_PROVIDER_STATUS = {
    ErrorCode.AUTHENTICATION_FAILED: 502,
    ErrorCode.MODEL_NOT_FOUND: 502,
    ErrorCode.INVALID_CONFIGURATION: 502,
    ErrorCode.INTERNAL_ERROR: 502,
}


class OrchestrationError(Exception):
    """Error with a stable code. `message` is safe to show clients; `detail` is for logs only."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        status_code: int | None = None,
        detail: str | None = None,
    ) -> None:
        self.code = code
        self.message = message or _DEFAULT_MESSAGES[code]
        self.status_code = status_code or _DEFAULT_STATUS[code]
        self.detail = detail
        super().__init__(f"{code}: {self.message}" + (f" ({detail})" if detail else ""))


class ProviderError(OrchestrationError):
    """Raised by provider adapters. Clients only ever see the generic message for the code."""

    def __init__(self, code: ErrorCode, detail: str | None = None) -> None:
        super().__init__(
            code,
            _PROVIDER_MESSAGES.get(code),
            status_code=_PROVIDER_STATUS.get(code),
            detail=detail[:500] if detail else None,
        )


class StreamCancelled(Exception):
    """The caller asked to cancel an in-flight stream."""
