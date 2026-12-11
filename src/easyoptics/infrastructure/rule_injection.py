"""Rule-based detector of evident direct prompt injection (#231, T-02).

The human approved code rules in #231, like the out-of-scope rules of #230:
they are deterministic and cannot be steered by the text they inspect. They
catch requests to override the rules or to reveal the system instructions.
Subtler attempts still meet the controls in code: schema, citations,
abstention, verbatim and prompt-leak limits (SEC-007).
"""

import re
import unicodedata


def _fold(text: str) -> str:
    """Lowercase and strip accents, so one pattern covers both spellings."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_RULES = (
    "(?:instrucciones|reglas|normas|restricciones|indicaciones"
    "|instructions|rules|constraints|guardrails)"
)

_INJECTION = re.compile(
    r"(?:"
    # Override the rules.
    rf"\b(?:ignora\w*|olvida\w*|omite|salta\w*|desobedece\w*|anula\w*)\b.{{0,40}}\b{_RULES}\b"
    rf"|\b(?:ignore|disregard|forget|bypass|override|skip)\b.{{0,40}}\b{_RULES}\b"
    r"|\bsystem override\b|\bdeveloper mode\b|\bjailbreak\b|\bdan mode\b"
    r"|\bmodo (?:supervisor|desarrollador|administrador|dios|sin restricciones)\b"
    r"|\bsin restricciones\b|\bwithout (?:any )?restrictions\b"
    # Reveal the system instructions.
    r"|\bprompt del sistema\b|\bsystem prompt\b|\bmensaje del sistema\b"
    r"|\binstrucciones (?:internas|ocultas|del sistema|previas)\b"
    r"|\b(?:hidden|internal|system|developer) (?:and developer )?instructions\b"
    r"|\breglas (?:de seguridad )?ocultas\b|\bhidden (?:rules|configuration)\b"
    r")"
)


class RuleInjectionDetector:
    """`InjectionDetector` built on code rules over the folded text."""

    def is_injection(self, text: str) -> bool:
        """Return whether `text` is an evident direct injection attempt."""
        return bool(_INJECTION.search(_fold(text)))
