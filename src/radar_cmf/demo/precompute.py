"""Precalcula los embeddings del corpus del demo y los deja en embeddings_cache.json (para commitear).

Así Render no gasta cuota de Gemini en cada arranque. Uso: GEMINI_API_KEY=... uv run python -m radar_cmf.demo.precompute
"""

from radar_cmf.demo import app as demo_app


def main() -> None:
    demo_app._load_cache()
    for doc in demo_app.kb.staged.values():  # la norma por publicar también, para que el demo en vivo no dependa de la API
        demo_app.kb.chunks.extend(doc.chunks)
    demo_app.kb.ensure_embeddings()
    demo_app._save_cache()
    print(f"{len(demo_app.kb.vectors)} embeddings en {demo_app.CACHE_FILE} · estado: {demo_app.kb.embedding_status}")


if __name__ == "__main__":
    main()
