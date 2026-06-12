"""Tests for docjet.client.DocJetClient — httpx.MockTransport, no real network.

Surface (must mirror the JS SDK packages/sdk-js/src/index.ts):
    render()         -> POST /v1/render?response=url  (Bearer)  -> {"url": ...}
    render_image()   -> POST /v1/image?response=url   (Bearer)  -> {"url": ...}
    list_templates() -> GET  /v1/templates            (public)  -> list
    usage()          -> GET  /v1/keys/usage           (Bearer)  -> dict
    non-2xx          -> DocJetError(.code from body, .status_code from HTTP)
    bad template_id  -> local DocJetError PAYLOAD_INVALID / 422 (no network)
"""

import json

import httpx
import pytest

from docjet import DocJetClient, DocJetError

API_KEY = "binfra_test_key_0000"


def make_client(handler) -> DocJetClient:
    return DocJetClient(api_key=API_KEY, transport=httpx.MockTransport(handler))


# ── render ───────────────────────────────────────────────────────────────────


def test_render_returns_url():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"url": "https://api.docjet.dev/dl/abc.pdf"})

    client = make_client(handler)
    result = client.render(template_id="invoice-ro", data={"client": "Demo SRL", "total": 1000})

    assert result["url"] == "https://api.docjet.dev/dl/abc.pdf"
    req = seen[0]
    assert req.method == "POST"
    assert req.url.path == "/v1/render"
    assert req.url.params["response"] == "url"
    assert req.headers["authorization"] == f"Bearer {API_KEY}"
    body = json.loads(req.content)
    assert body["template_id"] == "invoice-ro"
    assert body["data"] == {"client": "Demo SRL", "total": 1000}


def test_render_forwards_options():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"url": "https://api.docjet.dev/dl/abc.pdf"})

    client = make_client(handler)
    client.render(template_id="invoice-ro", data={}, options={"format": "A4"})
    body = json.loads(seen[0].content)
    assert body["options"] == {"format": "A4"}


# ── render_image ─────────────────────────────────────────────────────────────


def test_render_image_returns_url():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"url": "https://api.docjet.dev/dl/og.png"})

    client = make_client(handler)
    result = client.render_image(template_id="og-card", data={"title": "Hi"}, width=1200, height=630)

    assert result["url"] == "https://api.docjet.dev/dl/og.png"
    req = seen[0]
    assert req.url.path == "/v1/image"
    assert req.url.params["response"] == "url"
    body = json.loads(req.content)
    assert body["width"] == 1200
    assert body["height"] == 630


# ── list_templates (public — no auth header) ─────────────────────────────────


def test_list_templates_returns_list_without_auth():
    seen: list[httpx.Request] = []
    templates = [{"id": "invoice-ro", "name": "Invoice RO", "outputType": "pdf"}]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=templates)

    client = make_client(handler)
    result = client.list_templates()

    assert isinstance(result, list)
    assert result[0]["id"] == "invoice-ro"
    req = seen[0]
    assert req.method == "GET"
    assert req.url.path == "/v1/templates"
    assert "authorization" not in req.headers


# ── usage ────────────────────────────────────────────────────────────────────


def test_usage_returns_dict():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/keys/usage"
        assert request.headers["authorization"] == f"Bearer {API_KEY}"
        return httpx.Response(
            200, json={"period": "2026-06", "used": 3, "limit": 50, "remaining": 47, "tier": "demo"}
        )

    client = make_client(handler)
    result = client.usage()
    assert result["used"] == 3
    assert result["tier"] == "demo"


# ── Error mapping: non-2xx -> DocJetError(.code, .status_code) ───────────────


def test_error_maps_code_and_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": "Monthly render quota exceeded", "code": "QUOTA_EXCEEDED", "hint": "Upgrade"},
        )

    client = make_client(handler)
    with pytest.raises(DocJetError) as exc_info:
        client.render(template_id="invoice-ro", data={})

    err = exc_info.value
    assert err.code == "QUOTA_EXCEEDED"
    assert err.status_code == 429
    assert "quota" in str(err).lower()


def test_error_non_json_body_falls_back_to_internal_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="Bad Gateway")

    client = make_client(handler)
    with pytest.raises(DocJetError) as exc_info:
        client.usage()

    err = exc_info.value
    assert err.code == "INTERNAL_ERROR"
    assert err.status_code == 502


# ── Local SLUG_RE validation (T-05-17: before any network call) ─────────────


def test_invalid_template_id_raises_locally_render():
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"url": "x"})

    client = make_client(handler)
    with pytest.raises(DocJetError) as exc_info:
        client.render(template_id="Bad_ID!", data={})

    err = exc_info.value
    assert err.code == "PAYLOAD_INVALID"
    assert err.status_code == 422
    assert calls == []  # no network call was made


def test_invalid_template_id_raises_locally_render_image():
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"url": "x"})

    client = make_client(handler)
    with pytest.raises(DocJetError) as exc_info:
        client.render_image(template_id="../etc/passwd", data={})

    assert exc_info.value.code == "PAYLOAD_INVALID"
    assert calls == []
