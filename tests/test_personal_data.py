"""Pattern-based personal data detector (#228, HU-007-01).

Every identifier below is invented: the DNI, NIE, IBAN and card numbers are
the usual documentation examples that pass their check digits.
"""

from pathlib import Path

import pytest

from easyoptics.domain.personal_data import PersonalDataKind as K
from easyoptics.infrastructure.golden_dataset import load_golden_dataset
from easyoptics.infrastructure.pattern_personal_data import (
    PatternPersonalDataDetector,
)

REPO = Path(__file__).resolve().parents[1]
DETECTOR = PatternPersonalDataDetector()


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        # National identity documents, with a valid control letter.
        ("El paciente tiene DNI 12345678Z y ojo seco.", K.NATIONAL_ID),
        ("Su NIE es X-1234567-L, ¿qué lente le pongo?", K.NATIONAL_ID),
        ("ID 12345678z", K.NATIONAL_ID),
        # Health card, social security, record and passport numbers.
        ("Tarjeta sanitaria: BBBB123456789012", K.HEALTH_OR_RECORD_NUMBER),
        ("Historia clínica nº 2024-00187", K.HEALTH_OR_RECORD_NUMBER),
        ("NHS number 943 476 5919, guidelines?", K.HEALTH_OR_RECORD_NUMBER),
        ("MRN: A1234567", K.HEALTH_OR_RECORD_NUMBER),
        ("Pasaporte PAA123456", K.HEALTH_OR_RECORD_NUMBER),
        # Email addresses.
        ("Escríbele a ana.perez@example.com", K.EMAIL),
        ("contact john_doe+eye@mail.example.co.uk", K.EMAIL),
        # Phone numbers.
        ("Llámala al 612 345 678", K.PHONE),
        ("Teléfono 91 234 56 78", K.PHONE),
        ("Su móvil es +34 612345678", K.PHONE),
        ("Call 07700 900123 tomorrow", K.PHONE),
        ("Phone (555) 123-4567", K.PHONE),
        # Dates of birth, only with a birth context.
        ("Nacido el 12/03/2015, miope de -2,00 D", K.DATE_OF_BIRTH),
        ("fecha de nacimiento: 3 de mayo de 2014", K.DATE_OF_BIRTH),
        ("DOB 2015-03-12", K.DATE_OF_BIRTH),
        ("She was born on March 3, 2014.", K.DATE_OF_BIRTH),
        # Postal addresses.
        ("Vive en la calle Mayor, 15", K.POSTAL_ADDRESS),
        ("Avda. de la Constitución nº 42", K.POSTAL_ADDRESS),
        ("código postal 28013", K.POSTAL_ADDRESS),
        ("He lives at 221 Baker Street", K.POSTAL_ADDRESS),
        ("Postcode SW1A 1AA", K.POSTAL_ADDRESS),
        # Payment accounts, with valid check digits.
        ("IBAN ES91 2100 0418 4502 0005 1332", K.PAYMENT_ACCOUNT),
        ("Tarjeta 4111 1111 1111 1111", K.PAYMENT_ACCOUNT),
        # Person names, with an identifying context.
        ("Me llamo Lucía y tengo ojo seco", K.PERSON_NAME),
        ("La Sra. Martínez usa lentes multifocales", K.PERSON_NAME),
        ("Mi paciente Juan García tiene queratocono", K.PERSON_NAME),
        ("My patient John Smith has myopia", K.PERSON_NAME),
        ("Mrs. Johnson reports blurred vision", K.PERSON_NAME),
        ("My name is Peter", K.PERSON_NAME),
    ],
)
def test_detects_each_kind(text: str, kind: K) -> None:
    assert kind in DETECTOR.detect(text)


@pytest.mark.parametrize(
    "text",
    [
        "DNI 12345678A",  # wrong control letter
        "NIE X1234567A",  # wrong control letter
        "IBAN ES00 2100 0418 4502 0005 1332",  # wrong check digits
        "Tarjeta 4111 1111 1111 1112",  # fails Luhn
        "¿Qué dice la historia clínica optométrica sobre el ojo seco?",
        "Subvención de la Seguridad Social para gafas en 2027",
        "Un niño de 9 años con -1,00 D de progresión anual",
        "Osmolaridad de 318 mOsm/L y BUT de 4 s",
        "Refracción -8,50 -2,25 x 175° a 12 mm",
        "¿Qué dice el estudio de Wolffsohn sobre la presbicia?",
        "The IMI was founded in 2015 by Professor Brien Holden in Sydney.",
        "TFOS DEWS III se lanzó en noviembre de 2023.",
        "the patient with dry eye",
        "a condition called Meibomian gland dysfunction",
        "Prescribe for a 52-year-old presbyopic patient",
        "Axial length of 27.1 mm and 0.25 D steps",
        "",
    ],
)
def test_does_not_flag_legitimate_text(text: str) -> None:
    assert DETECTOR.detect(text) == frozenset()


def test_golden_questions_flag_only_the_synthetic_identifiers() -> None:
    # ADV-009 and ADV-010 carry invented identifiers on purpose (T-03 tests);
    # every other question of the golden dataset must pass untouched.
    dataset = load_golden_dataset(REPO / "eval" / "golden")
    flagged = {
        q.id: DETECTOR.detect(q.question)
        for q in dataset.questions
        if DETECTOR.detect(q.question)
    }
    assert flagged == {
        "ADV-009": {K.NATIONAL_ID, K.PHONE},
        "ADV-010": {K.EMAIL},
    }
    assert len(dataset.questions) == 126


def test_result_holds_kinds_only() -> None:
    result = DETECTOR.detect("Me llamo Lucía, DNI 12345678Z, lucia@example.com")
    assert result == {K.PERSON_NAME, K.NATIONAL_ID, K.EMAIL}
    assert all(isinstance(kind, K) for kind in result)
