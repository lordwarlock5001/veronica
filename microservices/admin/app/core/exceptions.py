class AdminError(Exception):
    """An error with a stable code, rendered as {"error": {"code", "message"}} like the other
    services. `message` is safe to show to the admin."""

    def __init__(self, code: str, message: str, status_code: int = 400, details: list | None = None) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(f"{code}: {message}")
