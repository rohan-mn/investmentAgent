from __future__ import annotations


class ProviderRequestError(RuntimeError):
    """A single model/provider attempt failed.

    `provider_exhausted` means trying another model on the same provider is
    unlikely to help (for example, an account-wide daily quota or invalid key).
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model: str,
        status_code: int | None = None,
        provider_exhausted: bool = False,
        retryable: bool = True,
        api_call_made: bool = True,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.model = model
        self.status_code = status_code
        self.provider_exhausted = provider_exhausted
        self.retryable = retryable
        self.api_call_made = api_call_made
