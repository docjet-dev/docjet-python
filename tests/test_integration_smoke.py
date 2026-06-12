"""ONE live integration smoke against https://api.docjet.dev.

Skipped unless DOCJET_DEMO_KEY is set in the environment. The demo key is
PUBLIC BY DESIGN (D-52) but rate-limited to 3 req/min and 50 renders/month —
this module makes exactly ONE render call (hard rule: one live smoke per package).

Run:
    DOCJET_DEMO_KEY=binfra_... python -m pytest tests/test_integration_smoke.py -q
"""

import os

import pytest

from docjet import DocJetClient

DEMO_KEY = os.environ.get("DOCJET_DEMO_KEY")


# Raw-HTML render body. Same approach as the JS SDK live smoke (05-03 precedent):
# the html path exercises the full render pipeline (auth, queue, Chromium, signed
# URL) identically to template_id, without coupling the smoke to a template's
# payload schema. Diacritics included on purpose (core product promise).
SMOKE_HTML = (
    "<html><body><h1>DocJet Python SDK smoke</h1>"
    "<p>Client: Demo SRL — total 1000 RON. Diacritice: ășțâî.</p></body></html>"
)


@pytest.mark.skipif(not DEMO_KEY, reason="DOCJET_DEMO_KEY not set — live smoke skipped")
def test_live_render_returns_url() -> None:
    assert DEMO_KEY is not None
    with DocJetClient(api_key=DEMO_KEY) as client:
        result = client.render(html=SMOKE_HTML, data={"client": "Demo SRL", "total": 1000})
    assert isinstance(result["url"], str)
    assert result["url"].startswith("https://")
