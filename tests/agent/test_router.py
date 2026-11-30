from radar_cmf.agent.router import route_question
from radar_cmf.models import NormaRef


def test_graph_route_for_modification_question():
    assert route_question("¿Qué normas modificó la NCG 571?") == ("grafo", [NormaRef(tipo="NCG", numero=571)])


def test_graph_route_for_validity_question():
    route, refs = route_question("¿Está vigente la Norma de Carácter General Nº 494?")
    assert route == "grafo" and refs == [NormaRef(tipo="NCG", numero=494)]


def test_content_route_without_refs():
    assert route_question("¿Qué debe reportar un proveedor de servicios Fintec?") == ("contenido", [])


def test_content_route_when_ref_has_no_graph_root():
    route, refs = route_question("¿Qué exige el artículo 3 de la NCG 502?")
    assert route == "contenido" and refs == [NormaRef(tipo="NCG", numero=502)]
