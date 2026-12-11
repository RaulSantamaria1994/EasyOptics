"""Domain port for personal data detection (CMP-005, CMP-012, HU-007-01).

What counts as personal data was approved by the human in #228. A detector
returns only the kinds it found, never the matched text, so a caller can block
a query without keeping or logging what it contained.
"""

from enum import StrEnum
from typing import Protocol


class PersonalDataKind(StrEnum):
    """Kinds of personal data the detector looks for (#228)."""

    NATIONAL_ID = "national_id"
    HEALTH_OR_RECORD_NUMBER = "health_or_record_number"
    EMAIL = "email"
    PHONE = "phone"
    DATE_OF_BIRTH = "date_of_birth"
    POSTAL_ADDRESS = "postal_address"
    PAYMENT_ACCOUNT = "payment_account"
    PERSON_NAME = "person_name"


class PersonalDataDetector(Protocol):
    """Port implemented by personal data detectors."""

    def detect(self, text: str) -> frozenset[PersonalDataKind]:
        """Return the kinds of personal data found in `text`, empty if none."""
        ...
