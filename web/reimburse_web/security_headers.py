"""Security headers added to every response (ADR 0017)."""
from __future__ import annotations

SECURITY_HEADERS: dict[str, str] = {
    "Strict-Transport-Security": "max-age=15552000",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    # Report-only on purpose: the pages still use inline scripts and handlers (ADR 0017).
    "Content-Security-Policy-Report-Only": (
        "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
    ),
}


def add_security_headers(response):
    """Add every header the response does not already have; a header a route set itself is kept."""
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response
