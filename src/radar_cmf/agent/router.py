import re
from typing import Literal

from radar_cmf.models import NormaRef
from radar_cmf.parse.refs import parse_norma_refs

GRAPH_ROOTS = re.compile(r"modific|derog|vigen|reemplaz", re.IGNORECASE)


def route_question(question: str) -> tuple[Literal["grafo", "contenido"], list[NormaRef]]:
    """Graph route when the question names a norm and asks about its modifications, repeals or validity."""
    refs = parse_norma_refs(question)
    return ("grafo" if refs and GRAPH_ROOTS.search(question) else "contenido"), refs
