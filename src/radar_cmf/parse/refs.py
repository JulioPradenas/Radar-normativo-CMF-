import re

from radar_cmf.models import NormaRef

NUMBER_MARKER = r"(?:\s*(?:N[°ºo]\.?|n\.?\s*[°º]|nro\.?|n[úu]mero)\s*|\s+)"
NUMBER = r"(\d{1,3}(?:\.\d{3})+|\d+)"

# Order matters: the leftmost match wins and a longer name starting earlier ("Oficio Circular", "Decreto Ley") consumes the shorter one.
REF_PATTERNS: dict[str, str] = {
    "NCG": r"Norma\s+de\s+Car[aá]cter\s+General|NCG",
    "OFC": r"Oficio\s+Circular|OFC",
    "OFO": r"Oficio\s+Ordinario|OFO",
    "CIR": r"Circular",
    "DL": r"Decreto\s+Ley|D\.L\.|DL",
    "LEY": r"Ley",
}
REF_RE = re.compile(
    "|".join(f"(?P<{tipo}>\\b(?:{pattern})){NUMBER_MARKER}{NUMBER}" for tipo, pattern in REF_PATTERNS.items()),
    re.IGNORECASE,
)


def parse_norma_refs(text: str) -> list[NormaRef]:
    """References to CMF norms and laws in order of appearance, without duplicates."""
    refs: dict[str, NormaRef] = {}
    for match in REF_RE.finditer(text):
        tipo = next(name for name in REF_PATTERNS if match.group(name))
        numero = int(re.sub(r"\D", "", match.group(match.lastindex)))
        ref = NormaRef(tipo=tipo, numero=numero)
        refs.setdefault(ref.key, ref)
    return list(refs.values())
