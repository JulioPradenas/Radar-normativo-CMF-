import pytest

from radar_cmf.parse.refs import parse_norma_refs


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Modifica la Norma de Carácter General N°532 de 2025", ["NCG-532"]),
        ("deróguese la NCG Nº 461 y la Circular No. 1816", ["NCG-461", "CIR-1816"]),
        ("según el Oficio Circular n.° 1.234", ["OFC-1234"]),
        ("conforme al Oficio Ordinario N° 4567", ["OFO-4567"]),
        ("Ley N° 21.521 y Decreto Ley 3.538", ["LEY-21521", "DL-3538"]),
        ("NCG N°10, NCG N°10 y NCG N°11", ["NCG-10", "NCG-11"]),
        ("Sin referencias aquí", []),
    ],
)
def test_parse_norma_refs(text, expected):
    assert [ref.key for ref in parse_norma_refs(text)] == expected


def test_decreto_ley_is_not_also_a_ley():
    assert [ref.key for ref in parse_norma_refs("el Decreto Ley N° 3.538")] == ["DL-3538"]
