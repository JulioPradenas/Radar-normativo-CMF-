import re
from typing import Literal

from radar_cmf.models import NormaRef
from radar_cmf.parse.refs import parse_norma_refs

GRAPH_ROOTS = re.compile(r"modific|derog|vigen|reemplaz", re.IGNORECASE)
OBLIGATION_ROOTS = re.compile(r"plazo|obligaci|deberá", re.IGNORECASE)

Route = Literal["grafo", "obligaciones", "contenido"]


def route_question(question: str) -> tuple[Route, list[NormaRef]]:
    """Graph wins over obligaciones when the question names a norm and asks about modifications, repeals or validity."""
    refs = parse_norma_refs(question)
    if refs and GRAPH_ROOTS.search(question):
        return "grafo", refs
    if OBLIGATION_ROOTS.search(question):
        return "obligaciones", refs
    return "contenido", refs
