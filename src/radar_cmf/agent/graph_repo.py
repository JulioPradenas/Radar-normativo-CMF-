from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel

from radar_cmf.config import BQ_DATASET_MARTS, BQ_LOCATION, GCP_PROJECT
from radar_cmf.models import NormaRecord, NormaRef

if TYPE_CHECKING:  # import diferido: el demo corre sin el cliente de BigQuery cargado en memoria
    from google.cloud import bigquery

EDGE_KINDS = {
    "modifica": ("modifica", False),
    "modificada_por": ("modifica", True),
    "deroga": ("deroga", False),
    "derogada_por": ("deroga", True),
}


class GraphFact(BaseModel):
    norma_id: str
    in_corpus: bool
    vigente_fuente: bool | None = None
    modifica: list[str] = []
    modificada_por: list[str] = []
    deroga: list[str] = []
    derogada_por: list[str] = []


class GraphRepo(Protocol):
    def facts(self, refs: list[NormaRef]) -> list[GraphFact]: ...


def _missing(ref: NormaRef) -> GraphFact:
    return GraphFact(norma_id=f"{ref.tipo.lower()}_{ref.numero}", in_corpus=False)


class InMemoryGraphRepo:
    """Graph built from the parsed CMF table; same semantics as mart_grafo_normas (edges declared on either side)."""

    def __init__(self, records: list[NormaRecord]) -> None:
        self.records = {r.norma_id: r for r in records}
        self.by_ref = {}
        for record in sorted(records, key=lambda r: r.fecha):
            self.by_ref[(record.tipo, record.numero)] = record
        self.edges: dict[str, set[tuple[str, str]]] = {"modifica": set(), "deroga": set()}
        for record in records:
            for relation in record.relations:
                kind, inverse = EDGE_KINDS[relation.relation_type.value]
                pair = (record.norma_id, relation.target_id)
                self.edges[kind].add(pair[::-1] if inverse else pair)

    def facts(self, refs: list[NormaRef]) -> list[GraphFact]:
        facts = []
        for ref in refs:
            record = self.by_ref.get((ref.tipo, ref.numero))
            if record is None:
                facts.append(_missing(ref))
                continue
            nid = record.norma_id
            facts.append(
                GraphFact(
                    norma_id=nid,
                    in_corpus=True,
                    vigente_fuente=record.vigente_fuente,
                    **{
                        "modifica": sorted(to for f, to in self.edges["modifica"] if f == nid),
                        "modificada_por": sorted(f for f, to in self.edges["modifica"] if to == nid),
                        "deroga": sorted(to for f, to in self.edges["deroga"] if f == nid),
                        "derogada_por": sorted(f for f, to in self.edges["deroga"] if to == nid),
                    },
                )
            )
        return facts


class BigQueryGraphRepo:
    def __init__(self, client: "bigquery.Client | None" = None) -> None:
        from google.cloud import bigquery

        self.client = client or bigquery.Client(project=GCP_PROJECT, location=BQ_LOCATION)

    def _rows(self, sql: str, **params: str | int) -> list[dict]:
        from google.cloud import bigquery

        kinds = {str: "STRING", int: "INT64"}
        config = bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter(k, kinds[type(v)], v) for k, v in params.items()])
        return [dict(row) for row in self.client.query(sql, job_config=config).result()]

    def facts(self, refs: list[NormaRef]) -> list[GraphFact]:
        dataset = f"`{GCP_PROJECT}.{BQ_DATASET_MARTS}"
        facts = []
        for ref in refs:
            found = self._rows(
                f"SELECT norma_id, vigente_fuente FROM {dataset}.stg_normas` "
                "WHERE tipo = @tipo AND numero = @numero ORDER BY fecha DESC LIMIT 1",
                tipo=ref.tipo,
                numero=ref.numero,
            )
            if not found:
                facts.append(_missing(ref))
                continue
            nid = found[0]["norma_id"]
            edges = self._rows(
                f"SELECT from_id, to_id, edge_type FROM {dataset}.mart_grafo_normas` WHERE from_id = @nid OR to_id = @nid", nid=nid
            )
            facts.append(
                GraphFact(
                    norma_id=nid,
                    in_corpus=True,
                    vigente_fuente=found[0]["vigente_fuente"],
                    modifica=sorted(e["to_id"] for e in edges if e["edge_type"] == "modifica" and e["from_id"] == nid),
                    modificada_por=sorted(e["from_id"] for e in edges if e["edge_type"] == "modifica" and e["to_id"] == nid),
                    deroga=sorted(e["to_id"] for e in edges if e["edge_type"] == "deroga" and e["from_id"] == nid),
                    derogada_por=sorted(e["from_id"] for e in edges if e["edge_type"] == "deroga" and e["to_id"] == nid),
                )
            )
        return facts
