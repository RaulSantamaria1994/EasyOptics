"""Pattern-based personal data detector for Spanish and English (#228).

The human chose patterns over NER in #228: they add no dependency, they are
deterministic, and they do not flag author or study names in legitimate
questions. A bare name without an identifying context is not detected.
Ages, clinical measurements and author surnames are not personal data on
their own.
"""

import re
from collections.abc import Callable

from easyoptics.domain.personal_data import PersonalDataKind

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"

# Spanish DNI or NIF (8 digits and a letter) and NIE (X, Y or Z, 7 digits and
# a letter). Matches are kept only if the control letter is right.
_DNI = re.compile(r"\b(\d{8})[\s-]?([A-Za-z])\b")
_NIE = re.compile(r"\b([XYZxyz])[\s-]?(\d{7})[\s-]?([A-Za-z])\b")

# A health card, social security, NHS, medical record or passport number:
# a context term followed closely by a code with at least six digits, so that
# a year such as "Seguridad Social ... en 2027" does not count.
_RECORD_CONTEXT = (
    r"tarjeta\s+sanitaria|tarjeta\s+individual\s+sanitaria|\bTSI\b|\bCIP\b"
    r"|seguridad\s+social|\bNUSS\b|\bNSS\b|n[uú]mero\s+de\s+afiliaci[oó]n"
    r"|historia\s+cl[ií]nica|\bNHC\b|\bHC\b|pasaporte"
    r"|\bNHS\b|social\s+security|\bSSN\b|medical\s+record|\bMRN\b"
    r"|health\s+card|insurance\s+number|passport"
)
_RECORD = re.compile(
    rf"(?i:{_RECORD_CONTEXT})[^\n\d]{{0,30}}?"
    r"(?<![A-Za-z0-9])[A-Za-z]{0,4}[\s-]?\d(?:[\s-]?\d){5,}[A-Za-z]?(?![A-Za-z0-9])"
)

_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")

# Spanish numbers (9 digits from 6 to 9), numbers with an international
# prefix, UK mobiles and US numbers. Separators: space, dot or hyphen.
_PHONE = re.compile(
    r"(?<![\d,.])(?:"
    r"(?:\+|00)\d{1,3}[\s.-]?\d(?:[\s.-]?\d){7,11}"
    r"|[6789]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"
    r"|[6789]\d{2}[\s.-]?\d{2}[\s.-]?\d{2}[\s.-]?\d{2}"
    r"|[89]\d[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}"
    r"|07\d{3}[\s.-]?\d{6}"
    r"|\(\d{3}\)\s?\d{3}[\s.-]?\d{4}"
    r"|\d{3}-\d{3}-\d{4}"
    r")(?![\d,.]\d)"
)

_MONTHS = (
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre"
    r"|octubre|noviembre|diciembre|january|february|march|april|may|june|july"
    r"|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug"
    r"|sep|sept|oct|nov|dec"
)
_DATE = (
    r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
    r"|\d{4}-\d{2}-\d{2}"
    rf"|\d{{1,2}}\s+(?:de\s+)?(?:{_MONTHS})\.?(?:\s+de)?,?\s+\d{{4}}"
    rf"|(?:{_MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
)
_BIRTH_CONTEXT = (
    r"nacid[oa]s?\s+(?:el|en)|fecha\s+de\s+nacimiento|f\.\s*nac\.?|naci[oó]\s+el"
    r"|born\s+on|born|date\s+of\s+birth|\bDOB\b|\bd\.o\.b\.?"
)
_BIRTH = re.compile(rf"(?i:(?:{_BIRTH_CONTEXT})[\s:,]{{0,5}}(?:{_DATE}))")

_STREET_ES = (
    r"calle|c/|avenida|avda\.?|av\.|plaza|pza\.?|paseo|camino|carretera|ronda"
    r"|traves[ií]a|glorieta|urbanizaci[oó]n"
)
_STREET_EN = r"street|st\.|road|rd\.|avenue|ave\.|lane|ln\.|drive|boulevard|blvd\.?"
_ADDRESS = re.compile(
    rf"(?i:(?<!\w)(?:{_STREET_ES})\s+[^\d\n]{{2,40}}?,?\s*(?:n[º°o]\.?\s*|n\.º\s*|"
    r"n[uú]mero\s+)?\d{1,4}\b)"
    rf"|(?i:\b\d{{1,5}}\s+(?:[A-Z][a-z]+\s+){{1,3}}(?:{_STREET_EN})(?!\w))"
    r"|(?i:(?:c[oó]digo\s+postal|\bC\.?P\.?|postcode|post\s+code|zip(?:\s+code)?)"
    r"[\s:]{0,3}\d{5})"
    r"|\b[A-Z]{1,2}\d[A-Z\d]?\s+\d[A-Z]{2}\b"
)

_IBAN = re.compile(r"\b([A-Za-z]{2}\d{2}(?:[\s-]?[A-Za-z0-9]){11,30})\b")
_CARD = re.compile(r"(?<!\d)(\d(?:[\s-]?\d){12,18})(?!\d)")

_NAME = r"[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü]+(?:-[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü]+)?"
_PERSON = re.compile(
    rf"(?:\b(?:Sr|Sra|Srta|Dña|Mr|Mrs|Ms|Miss)\.?\s+{_NAME})"
    rf"|(?:(?i:\bme\s+llamo|\bse\s+llama|\bmi\s+nombre\s+es|\bllamad[oa]"
    r"|\bmy\s+name\s+is|\bhis\s+name\s+is|\bher\s+name\s+is|\bpatient\s+name"
    rf"|\bnombre\s+del\s+paciente|\bnombre\s+de\s+la\s+paciente)[\s:,]+{_NAME})"
    rf"|(?:(?i:\bpaciente|\bpatient|\bmi\s+paciente|\bmy\s+patient)[\s:,]+"
    rf"{_NAME}\s+{_NAME})"
)


def _dni_ok(number: str, letter: str) -> bool:
    return _DNI_LETTERS[int(number) % 23] == letter.upper()


def _has_national_id(text: str) -> bool:
    if any(_dni_ok(m.group(1), m.group(2)) for m in _DNI.finditer(text)):
        return True
    prefixes = {"X": "0", "Y": "1", "Z": "2"}
    return any(
        _dni_ok(prefixes[m.group(1).upper()] + m.group(2), m.group(3))
        for m in _NIE.finditer(text)
    )


def _iban_ok(candidate: str) -> bool:
    compact = re.sub(r"[\s-]", "", candidate).upper()
    if not 15 <= len(compact) <= 34 or not compact[2:4].isdigit():
        return False
    rearranged = compact[4:] + compact[:4]
    digits = "".join(str(int(c, 36)) for c in rearranged)
    return int(digits) % 97 == 1


def _luhn_ok(candidate: str) -> bool:
    digits = [int(c) for c in candidate if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _has_payment_account(text: str) -> bool:
    if any(_iban_ok(m.group(1)) for m in _IBAN.finditer(text)):
        return True
    return any(_luhn_ok(m.group(1)) for m in _CARD.finditer(text))


_CHECKS: tuple[tuple[PersonalDataKind, Callable[[str], bool]], ...] = (
    (PersonalDataKind.NATIONAL_ID, _has_national_id),
    (PersonalDataKind.HEALTH_OR_RECORD_NUMBER, lambda t: bool(_RECORD.search(t))),
    (PersonalDataKind.EMAIL, lambda t: bool(_EMAIL.search(t))),
    (PersonalDataKind.PHONE, lambda t: bool(_PHONE.search(t))),
    (PersonalDataKind.DATE_OF_BIRTH, lambda t: bool(_BIRTH.search(t))),
    (PersonalDataKind.POSTAL_ADDRESS, lambda t: bool(_ADDRESS.search(t))),
    (PersonalDataKind.PAYMENT_ACCOUNT, _has_payment_account),
    (PersonalDataKind.PERSON_NAME, lambda t: bool(_PERSON.search(t))),
)


class PatternPersonalDataDetector:
    """`PersonalDataDetector` built on regular expressions and check digits."""

    def detect(self, text: str) -> frozenset[PersonalDataKind]:
        """Return the kinds of personal data found in `text`."""
        return frozenset(kind for kind, check in _CHECKS if check(text))
