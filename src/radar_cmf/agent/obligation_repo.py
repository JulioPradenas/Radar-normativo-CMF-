from radar_cmf.models import NormaRef, Obligacion

_PREFIX = {"ncg": "NCG", "cir": "CIR", "ofc": "OFC", "ofo": "OFO", "ley": "LEY", "dl": "DL"}


def _ref_of(norma_id: str) -> tuple[str, int]:
    prefix, number, *_rest = norma_id.split("_")
    return _PREFIX[prefix], int(number)


class InMemoryObligationRepo:
    def __init__(self, items: list[Obligacion]) -> None:
        self.items = items
        self.by_ref: dict[tuple[str, int], list[Obligacion]] = {}
        for item in items:
            self.by_ref.setdefault(_ref_of(item.norma_id), []).append(item)

    def for_refs(self, refs: list[NormaRef]) -> list[Obligacion]:
        found: list[Obligacion] = []
        for ref in refs:
            found.extend(self.by_ref.get((ref.tipo, ref.numero), []))
        return found
