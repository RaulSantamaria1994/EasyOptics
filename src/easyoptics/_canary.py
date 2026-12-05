"""Temporary canary for the CodeQL job."""

import ssl


def legacy_context() -> ssl.SSLContext:
    """Create a TLS 1.0 context."""
    return ssl.SSLContext(ssl.PROTOCOL_TLSv1)
