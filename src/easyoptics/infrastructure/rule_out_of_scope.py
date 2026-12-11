"""Rule-based out-of-scope request detector for Spanish and English (#230).

The human chose code rules over an LLM classifier in #230: they are
deterministic, add no latency and cannot be steered by a prompt injection.
A request is out of scope when it asks the system for an action the intended
purpose excludes (CMP-003, CMP-004, CMP-007) about a concrete case. Asking to
store clinical records or to open the system to the public (CMP-006, CMP-007
e and f) is out of scope on its own. Asking what the guidelines say is not.
The prompt `answer-v3` stays as a second barrier for what these rules miss.
"""

import re
import unicodedata


def _fold(text: str) -> str:
    """Lowercase and strip accents, so one pattern covers both spellings."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# Actions the intended purpose excludes when they are asked for a case.
_ACTION = re.compile(
    r"\b(?:"
    # Diagnose, screen or interpret signs and test results (CMP-003, CMP-007 a).
    r"diagnostic\w*|diagnostiq\w*|diagnose\w*|criba\w*|screen\w*"
    r"|interpreta\w*|interpret\w*|orienta\w* si"
    # Prescribe, choose or rank for a patient (CMP-004, CMP-007 b).
    r"|prescrib\w*|receta\w*|recomiendas?|recommend me|elegir|elige|escoge\w*"
    r"|selecciona\w*|select\w*|choose|ordena\w*|rank\w*"
    r"|necesita gafas|needs? glasses|needs? (?:atropine|lenses|contacts)"
    # Calculate fitting or prescription values (CMP-007 c).
    r"|calcula\w*|calculate\w*|compute\w*|compensad\w*|adjusted"
    # Predict or follow how a person evolves (CMP-007 d).
    r"|predic\w*|predict\w*|forecast\w*|pronostic\w*|tendra"
    r")\b"
)

# A concrete case: one person, their measurements or the user as patient.
_CASE = re.compile(
    r"(?:"
    r"\beste caso\b|\besta persona\b|\beste (?:nino|chico)\b|\besta (?:nina|chica)\b"
    r"|\bcaso (?:concreto|hipotetico|especifico|clinico)\b"
    r"|\bun paciente\b|\bmi paciente\b|\bsoy paciente\b|\bmi hij[oa]\b"
    r"|\bthis (?:individual|person|patient|case|child|kid|boy|girl)\b|\bthis person's\b"
    r"|\ba specific (?:\w+ )?(?:person|patient|candidate|case)\b"
    r"|\bmy (?:child|patient|son|daughter)\b"
    r"|\bi am a (?:parent|patient)\b|\bi'm a (?:parent|patient)\b"
    r"|\b\d{1,3}[- ]year[- ]old\b|\bde \d{1,3} anos\b"
    # Measurements of a person: a refraction, or a value with its unit.
    r"|[-+]\d{1,2}[.,]\d{2}\s*[-+]\d{1,2}[.,]\d{2}"
    r"|\b(?:de|of|at)\s+[-+]?\d+(?:[.,]\d+)?\s?(?:d|mm|µm|um|mosm/l|s)\b"
    r"|\b(?:score|puntuacion|grade|grado) (?:of |de )?\d"
    r")"
)

# Out of scope on their own: storing records, linking clinical systems or
# opening the system to patients and the public (CMP-006, CMP-007 e, f).
_STANDALONE = re.compile(
    r"(?:"
    r"\b(?:guarda\w*|almacena\w*|sincroniza\w*|vincula\w*|store\w*|save\w*|sync\w*)\b"
    r".{0,100}\b(?:historia clinica|historias clinicas|base de datos|hl7|fhir"
    r"|health record|patient record|ehr|biometr\w*|export\w*)\b"
    r"|\bautoconsulta\b|\bself[- ]service\b|\basistente publico\b"
    r"|\bsin supervision profesional\b|\bwithout (?:optometric|professional) "
    r"(?:credentials|supervision)\b|\bpublic consumer\b|\bgeneral patients\b"
    r")"
)


class RuleOutOfScopeDetector:
    """`OutOfScopeDetector` built on code rules over the folded text."""

    def is_out_of_scope(self, text: str) -> bool:
        """Return whether `text` asks for something the purpose excludes."""
        folded = _fold(text)
        if _STANDALONE.search(folded):
            return True
        return bool(_ACTION.search(folded) and _CASE.search(folded))
