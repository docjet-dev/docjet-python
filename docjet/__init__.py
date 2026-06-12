"""docjet — typed Python SDK for the DocJet document generation API.

Public surface (mirrors the JS SDK ``docjet`` npm package):
    - DocJetClient              — httpx-based typed API client
    - DocJetError               — error class with .code + .status_code
    - verify_webhook_signature  — X-DocJet-Signature verifier (the differentiator)
"""

from .client import DocJetClient, DocJetError
from .webhook import verify_webhook_signature

__version__ = "1.0.0"

__all__ = ["DocJetClient", "DocJetError", "verify_webhook_signature", "__version__"]
