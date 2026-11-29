"""Genera preguntas de grafo con respuesta determinista (estratificadas modifica/deroga/vigencia) y las une a las de contenido."""

import random
from pathlib import Path

import yaml

from radar_cmf.agent.graph_repo import InMemoryGraphRepo
from radar_cmf.cli import _latest_snapshot
from radar_cmf.config import RANDOM_SEED
from radar_cmf.models import NormaRef

PER_KIND = {"modifica": 5, "deroga": 5, "vigencia": 4}
MAX_TARGETS = 8


def main(
    data_dir: Path = Path("data"), content: Path = Path("eval/golden_contenido.yaml"), out: Path = Path("eval/golden_set.yaml")
) -> None:
    _, records = _latest_snapshot(data_dir)
    repo = InMemoryGraphRepo(records)
    rng = random.Random(RANDOM_SEED)
    candidates = [r for r in records if r.tipo == "NCG"]
    facts = {r.norma_id: repo.facts([NormaRef(tipo="NCG", numero=r.numero)])[0] for r in candidates}
    pools = {
        "modifica": [n for n, f in facts.items() if 0 < len(f.modifica) <= MAX_TARGETS],
        "deroga": [n for n, f in facts.items() if 0 < len(f.deroga) <= MAX_TARGETS],
        "vigencia": [n for n in facts],
    }
    items = []
    for kind, size in PER_KIND.items():
        for norma_id in sorted(rng.sample(sorted(pools[kind]), size)):
            fact, numero = facts[norma_id], int(norma_id.split("_")[1])
            if kind == "vigencia":
                question = f"¿Está vigente la NCG {numero}?"
                answer = f"La NCG {numero} figura como {'Vigente' if fact.vigente_fuente else 'No Vigente'} en la tabla de normativa CMF."
            else:
                targets = getattr(fact, kind)
                verb = "modificó" if kind == "modifica" else "derogó"
                question = f"¿Qué normas {verb} la NCG {numero}?"
                answer = f"La NCG {numero} {verb}: {', '.join(targets)}."
            items.append(
                {
                    "id": f"grafo_{kind}_{numero}",
                    "route": "grafo",
                    "question": question,
                    "expected_norma_ids": [norma_id],
                    "expected_sections": [{"norma_id": norma_id, "section_label": "Tabla de normativa CMF"}],
                    "reference_answer": answer,
                }
            )
    items = yaml.safe_load(content.read_text(encoding="utf-8")) + items
    out.write_text(yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{len(items)} preguntas en {out}")


if __name__ == "__main__":
    main()
