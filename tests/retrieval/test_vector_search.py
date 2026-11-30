from radar_cmf.retrieval.vector_search import build_vector_search_sql


def test_vector_search_sql():
    sql = build_vector_search_sql(top_k=8)
    assert "VECTOR_SEARCH(" in sql
    assert "distance_type => 'COSINE'" in sql
    assert "top_k => 8" in sql
    assert "@query_embedding" in sql
    assert "stg_chunks" in sql
    assert "section_label" in sql
    assert "ORDER BY score DESC" in sql
