from enum import StrEnum


class ErrorCode(StrEnum):
    INVALID_REQUEST = "INVALID_REQUEST"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    ACCESS_DENIED = "ACCESS_DENIED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    REQUEST_TIMEOUT = "REQUEST_TIMEOUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_DEFAULTS: dict[ErrorCode, tuple[int, str]] = {
    ErrorCode.INVALID_REQUEST: (400, "Invalid request."),
    ErrorCode.AUTHENTICATION_FAILED: (401, "Authentication required."),
    ErrorCode.ACCESS_DENIED: (403, "You do not have access to this resource."),
    ErrorCode.NOT_FOUND: (404, "Not found."),
    ErrorCode.CONFLICT: (409, "The resource already exists."),
    ErrorCode.RATE_LIMIT_EXCEEDED: (429, "Too many attempts. Try again later."),
    ErrorCode.PAYLOAD_TOO_LARGE: (413, "Request body is too large."),
    ErrorCode.SERVICE_UNAVAILABLE: (502, "An upstream service is unavailable."),
    ErrorCode.REQUEST_TIMEOUT: (504, "An upstream service did not respond in time."),
    ErrorCode.INTERNAL_ERROR: (500, "An internal error occurred."),
}


class GatewayError(Exception):
    """Error with a stable code. Same JSON shape as model-orchestration:
    {"error": {"code", "message"}}. `message` is safe to show clients."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        default_status, default_message = _DEFAULTS[code]
        self.code = code
        self.message = message or default_message
        self.status_code = status_code or default_status
        self.headers = headers
        super().__init__(f"{code}: {self.message}")
