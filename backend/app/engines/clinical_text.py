"""Plain-text helpers for triage: airway/cardiac emergencies and simple negation.

These are hand-written patterns, not a language model. Where a phrase is unclear they keep the
finding, because over-triage is safer than missing it. Tamil, Hindi and Odia patterns cover a few
common phrases only and have not been reviewed by native-speaking clinicians.
"""

from __future__ import annotations

import re
import unicodedata

_NOT = r"(?:\bnot|\bno longer|\bnever|\bstopped|\bunable to|\bcannot|\b(?:is|was|does|did|could|has)n'?t|\bcan'?t)"

# Phrases that are emergencies because of the negative word, so they are read before negation is removed.
_AIRWAY_NEGATIVE = re.compile(
    "|".join(
        [
            _NOT + r"\s+(?:(?:even|really|properly|able to)\s+)?breath(?:ing|e)\b",
            r"\b(?:do|does|did)n'?t think (?:\w+\s+){1,3}breathing\b",
            r"\bno breath(?:ing)?\b(?!\s+(?:difficult|problem|trouble|issue))",
            r"\bno (?:pulse|heart ?beat)\b",
            r"\bwithout (?:a )?(?:pulse|breathing)\b",
            r"\bpulseless\b",
            r"(?:\bcannot|\bcan'?t|\bcouldn'?t|\bnot|\bunable to)\s+(?:feel|find|detect|have)\s+(?:(?:a|any|the|his|her)\s+)?pulse\b",
            r"\b(?:does|did)n'?t have (?:a )?pulse\b",
            r"மூச்சு\s*(?:இல்லை|\S*வில்லை)",
            r"स[ाँां]+स\s+नहीं",
        ]
    ),
    flags=re.IGNORECASE,
)
_AIRWAY_POSITIVE = re.compile(
    r"\bchok(?:ing|ed)\b|\bcardiac arrest\b|\bheart (?:has )?stopped\b", flags=re.IGNORECASE
)

_FINDING = (
    r"(?:(?:(?:head|spinal|spine|cervical|neck|chest|abdominal|internal|skull)\s+)?"
    r"(?:injur(?:y|ies)|trauma|bleed(?:ing|s)?|fracture)"
    r"|unconscious(?:ness)?|unresponsive|coma|blood(?!\s+(?:pressure|bank))|ha?emorrhag\w*"
    r"|chok(?:ing|ed)|cardiac arrest|trapped|pinned|entrapment)\b"
)
# Only these words may stand between "no"/"not" and the finding. Anything else leaves the finding in place.
_FILLER = (
    r"(?:(?:any|a|an|longer|visible|obvious|severe|serious|major|active|heavy|external|massive|much|"
    r"signs?|evidence|of|currently|losing)\s+){0,3}"
)
_NEGATED = re.compile(
    r"(?:\bnot|\bno|\bwithout|\bdenies|\bnil|\bnever|\b(?:is|was|does|did|has)n'?t)\s+"
    + _FILLER + _FINDING + r"(?:\s*,?\s+n?or\s+" + _FILLER + _FINDING + r")*"
    + r"|" + _FINDING + r"\s*[:=-]?\s*(?:none|nil|absent)\b"
    # Negation follows the word in these languages. "Bleeding has not stopped" must not match.
    + r"|(?:மயக்க|ரத்த)\S*\s+(?:இல்லை|வரவில்லை)"
    + r"|(?:बेहोश|खून)\s+नहीं(?!\s+(?:रुक|थम))"
    + r"|(?:ଅଚେତ|ରକ୍ତ)\S*\s+(?:ନାହିଁ|ନୁହେଁ|ନାହାନ୍ତି)",
    flags=re.IGNORECASE,
)


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\u2019", "'")


def strip_negated_findings(text: str) -> str:
    """Remove phrases such as "not unconscious" or "no bleeding" so keyword matching ignores them."""
    return _NEGATED.sub(" ", _normalise(text))


def find_airway_emergency(text: str) -> list[str]:
    """Return the phrases that indicate no breathing, no pulse or choking."""
    clean = _normalise(text)
    hits = [m.group(0) for m in _AIRWAY_NEGATIVE.finditer(clean)]
    hits += [m.group(0) for m in _AIRWAY_POSITIVE.finditer(strip_negated_findings(clean))]
    return list(dict.fromkeys(" ".join(h.lower().split()) for h in hits))
