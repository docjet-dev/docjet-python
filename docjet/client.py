"""client.py — DocJetClient, httpx-based typed client for the DocJet API.

Mirrors the JS SDK surface (packages/sdk-js/src/index.ts):
    render()         -> POST /v1/render?response=url  (Bearer)  -> RenderResult
    render_image()   -> POST /v1/image?response=url   (Bearer)  -> RenderResult
    list_templates() -> GET  /v1/templates            (public)  -> list[TemplateInfo]
    usage()          -> GET  /v1/keys/usage           (Bearer)  -> UsageInfo

Non-2xx responses raise DocJetError carrying the API error taxonomy code
(body ``{error, code, hint}``) plus the HTTP status code.
"""

from __future__ import annotations

import re
from types import TracebackType
from typing import Any, TypedDict, cast

import httpx

__all__ = ["DocJetClient", "DocJetError", "RenderResult", "TemplateInfo", "UsageInfo"]

DEFAULT_BASE_URL = "https://api.docjet.dev"
DEFAULT_TIMEOUT_SECONDS = 30.0

# From src/templates/registry.ts SLUG_RE — the same allowlist enforced server-side.
# Validated locally BEFORE any network call (T-05-17).
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class RenderResult(TypedDict):
    """Result of render() / render_image() with response=url."""

    url: str


class TemplateInfo(TypedDict):
    """A template registry entry from GET /v1/templates."""

    id: str
    name: str
    description: str
    outputType: str


class UsageInfo(TypedDict):
    """Current-period usage from GET /v1/keys/usage."""

    period: str
    used: int
    limit: int
    remaining: int
    tier: str


class DocJetError(Exception):
    """Raised on non-2xx API responses or local validation failures.

    Attributes:
        code: DocJet error taxonomy code from the response body
            (e.g. ``QUOTA_EXCEEDED``, ``RATE_LIMITED``, ``PAYLOAD_INVALID``).
        status_code: HTTP status code (e.g. 429), or 422 for local validation errors.
    """

    def __init__(self, message: str, code: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class DocJetClient:
    """Typed client for the DocJet document generation API.

    Example:
        >>> client = DocJetClient(api_key="binfra_...")
        >>> result = client.render(template_id="invoice-ro", data={"total": 1000})
        >>> result["url"]
        'https://api.docjet.dev/dl/...'

    Args:
        api_key: DocJet API key (prefix ``binfra_``).
        base_url: Override the default base URL (default: ``https://api.docjet.dev``).
        timeout: Per-request timeout in seconds (default: 30).
        transport: Optional httpx transport (e.g. ``httpx.MockTransport`` in tests).
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={"User-Agent": "docjet-python/1.0.0"},
        )

    # ── Context manager / lifecycle ──────────────────────────────────────────

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def __enter__(self) -> DocJetClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    def _validate_template_id(self, template_id: str | None) -> None:
        if template_id is not None and not SLUG_RE.match(template_id):
            raise DocJetError(
                f'Invalid template_id: "{template_id}". Must match ^[a-z0-9][a-z0-9-]{{0,63}}$',
                "PAYLOAD_INVALID",
                422,
            )

    @staticmethod
    def _raise_for_error(response: httpx.Response) -> None:
        if 200 <= response.status_code < 300:
            return
        code = "INTERNAL_ERROR"
        message = f"DocJet API error: HTTP {response.status_code}"
        try:
            err_body = response.json()
            if isinstance(err_body, dict):
                code = err_body.get("code") or code
                message = err_body.get("error") or message
        except Exception:
            pass  # response body is not JSON — use defaults
        raise DocJetError(message, code, response.status_code)

    # ── Public methods ───────────────────────────────────────────────────────

    def render(
        self,
        *,
        template_id: str | None = None,
        html: str | None = None,
        data: dict[str, Any] | None = None,
        options: dict[str, Any] | None = None,
    ) -> RenderResult:
        """Render a PDF document. Returns a signed download URL."""
        self._validate_template_id(template_id)
        body: dict[str, Any] = {}
        if template_id is not None:
            body["template_id"] = template_id
        if html is not None:
            body["html"] = html
        if data is not None:
            body["data"] = data
        if options is not None:
            body["options"] = options
        response = self._client.post(
            "/v1/render",
            params={"response": "url"},
            json=body,
            headers=self._auth_headers(),
        )
        self._raise_for_error(response)
        return cast(RenderResult, response.json())

    def render_image(
        self,
        *,
        template_id: str | None = None,
        html: str | None = None,
        data: dict[str, Any] | None = None,
        width: int | None = None,
        height: int | None = None,
    ) -> RenderResult:
        """Render a PNG image. Returns a signed download URL."""
        self._validate_template_id(template_id)
        body: dict[str, Any] = {}
        if template_id is not None:
            body["template_id"] = template_id
        if html is not None:
            body["html"] = html
        if data is not None:
            body["data"] = data
        if width is not None:
            body["width"] = width
        if height is not None:
            body["height"] = height
        response = self._client.post(
            "/v1/image",
            params={"response": "url"},
            json=body,
            headers=self._auth_headers(),
        )
        self._raise_for_error(response)
        return cast(RenderResult, response.json())

    def list_templates(self) -> list[TemplateInfo]:
        """List all available templates. Public endpoint — no authentication."""
        response = self._client.get("/v1/templates")
        self._raise_for_error(response)
        return cast("list[TemplateInfo]", response.json())

    def usage(self) -> UsageInfo:
        """Get current API key usage for the billing period."""
        response = self._client.get("/v1/keys/usage", headers=self._auth_headers())
        self._raise_for_error(response)
        return cast(UsageInfo, response.json())
