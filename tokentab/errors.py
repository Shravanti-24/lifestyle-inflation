"""Every way a request can be turned away, with the HTTP status the tool will see."""


class GatewayError(Exception):
    status = 500
    code = "gateway_error"
    retry_after: float | None = None


class BadKey(GatewayError):
    status, code = 401, "invalid_api_key"


class UnknownModel(GatewayError):
    status, code = 404, "model_not_found"


class RateLimited(GatewayError):
    status, code = 429, "rate_limit_exceeded"

    def __init__(self, retry_after: float):
        super().__init__(f"This tool is over its speed limit. Try again in {retry_after:.0f}s.")
        self.retry_after = retry_after


class OverBudget(GatewayError):
    # 402 rather than 429, because clients retry a 429 and waiting will not help here.
    status, code = 402, "budget_exceeded"

    def __init__(self):
        super().__init__("This request could take the tool over its monthly budget.")


class AllProvidersFailed(GatewayError):
    status, code = 503, "all_providers_failed"

    def __init__(self, tried: list[str]):
        super().__init__("No provider could answer. " + "; ".join(tried))
        self.tried = tried


class ProviderError(GatewayError):
    """A provider answered with an error, or did not answer at all (status 503)."""

    code = "provider_error"

    def __init__(self, status: int, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after

    @property
    def another_might_work(self) -> bool:
        """A 400 means the request itself is wrong, so asking someone else is pointless."""
        return self.status in (401, 402, 403, 404, 408, 409, 429) or self.status >= 500
