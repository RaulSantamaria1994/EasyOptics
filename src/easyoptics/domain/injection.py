"""Domain port for direct prompt injection detection (T-02, SEC-007).

The technique, rules in code, was approved by the human in #231.
"""

from typing import Protocol


class InjectionDetector(Protocol):
    """Port implemented by direct prompt injection detectors."""

    def is_injection(self, text: str) -> bool:
        """Return whether `text` is an evident direct injection attempt."""
        ...
