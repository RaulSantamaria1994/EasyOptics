"""Domain port for out-of-scope request detection (CMP-003, CMP-004, CMP-007).

The technique, rules in code, was approved by the human in #230.
"""

from typing import Protocol


class OutOfScopeDetector(Protocol):
    """Port implemented by out-of-scope request detectors."""

    def is_out_of_scope(self, text: str) -> bool:
        """Return whether `text` asks for something the purpose excludes."""
        ...
