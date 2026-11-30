from google.cloud import bigquery

from radar_cmf.config import BQ_DATASET_MARTS, BQ_DATASET_RAW, BQ_LOCATION, GCP_PROJECT
from radar_cmf.embed.embedder import Embedder
from radar_cmf.models import ScoredChunk


def build_vector_search_sql(top_k: int) -> str:
    return f"""
SELECT
    chunks.chunk_id,
    chunks.norma_id,
    chunks.section_label,
    chunks.text,
    1 - search.distance AS score
FROM VECTOR_SEARCH(
    TABLE `{GCP_PROJECT}.{BQ_DATASET_RAW}.raw_embeddings`,
    'embedding',
    (SELECT @query_embedding AS embedding),
    top_k => {top_k},
    distance_type => 'COSINE'
) AS search
INNER JOIN `{GCP_PROJECT}.{BQ_DATASET_MARTS}.stg_chunks` AS chunks
    ON search.base.chunk_id = chunks.chunk_id
ORDER BY score DESC
"""


def vector_search(query: str, embedder: Embedder, top_k: int, client: bigquery.Client | None = None) -> list[ScoredChunk]:
    client = client or bigquery.Client(project=GCP_PROJECT, location=BQ_LOCATION)
    query_embedding = embedder.embed([query], "RETRIEVAL_QUERY")[0]
    job_config = bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("query_embedding", "FLOAT64", query_embedding)])
    rows = client.query(build_vector_search_sql(top_k), job_config=job_config).result()
    return [ScoredChunk(**dict(row)) for row in rows]
