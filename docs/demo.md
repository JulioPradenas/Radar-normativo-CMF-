# Demo web: base de conocimiento viva

Una página con tres pantallas (Preguntar, Radar normativo, Calidad y trazabilidad) sobre el mismo motor del radar: chunks por sección, BM25 en español + vectores Gemini con fusión RRF, grafo de normas y agente LangGraph con citas validadas.

Datos 100 % sintéticos: **Pehuén Corredores de Seguros** (ficticia), 15 documentos internos y las NCG 901–906 (ficticias, numeración fuera del rango real). Código en `src/radar_cmf/demo/`.

## Qué muestra

| Capacidad | Dónde se ve |
|---|---|
| Respuestas con cita a documento y sección, y estado vigente/derogada | Preguntar |
| Permisos por rol (Comercial, Operaciones, Cumplimiento, Gerencia), filtrados **antes** de buscar | Selector «Ver como» y aviso 🔒 |
| Actualización en vivo: indexar un documento nuevo y preguntarle al tiro | Preguntar → «Agregar documento en vivo» |
| Radar: llega una norma nueva, se actualiza el grafo y se marcan los procedimientos internos afectados | Radar normativo |
| Bitácora de consultas, recall@k del demo y métricas del radar sobre normativa real | Calidad y trazabilidad |

Sin `GEMINI_API_KEY` funciona igual con BM25 y respuestas extractivas (citan el texto tal cual). Si la API de Gemini falla en medio del demo, cae solo a ese modo.

## Correr en local

```bash
uv sync
GEMINI_API_KEY=... uv run uvicorn radar_cmf.demo.app:app --reload   # http://127.0.0.1:8000
```

## Publicar gratis en Render (mismo patrón que agente-comercio-whatsapp)

1. render.com → **New → Blueprint** → elegir este repo (lee `render.yaml`).
2. Pegar `GEMINI_API_KEY` cuando lo pida → **Apply**. Queda en `https://radar-cmf-demo.onrender.com` (o el nombre que Render asigne).
3. Opcional, para no gastar cuota en cada arranque: `GEMINI_API_KEY=... uv run python -m radar_cmf.demo.precompute` y commitear `src/radar_cmf/demo/embeddings_cache.json`.

Plan free: se duerme tras 15 min sin tráfico y despierta en ~1 min; disco efímero (lo subido en vivo se borra al reiniciar, a propósito). La imagen instala solo `deploy/demo-requirements.txt` (~140 MB de RAM, bajo el límite de 512 MB).

## Guion (8–10 minutos)

**Antes:** abrir `/health` 2 minutos antes para despertar el servicio. Pestaña Calidad → «Reiniciar demo».

1. **El problema (30 s).** «Hoy el conocimiento de la corredora está en PDFs, actas y correos. Esto es una base viva: sabe qué dice cada documento, quién puede verlo y cuándo quedó desactualizado.»
2. **Pregunta simple (1 min).** Como *Operaciones*: «¿En qué plazo debo responder un reclamo?». Mostrar la respuesta, las dos citas (procedimiento interno + NCG) y el badge *vigente*.
3. **Permisos (2 min).** Misma persona: «¿Qué encontró la auditoría interna sobre los reclamos?». No ve el informe y aparece «🔒 documentos fuera de tu rol». Cambiar a *Gerencia* y repetir: ahora responde con el hallazgo (7 de 60 fuera de plazo). Remarcar: el filtro va antes de buscar, el modelo nunca ve lo que el rol no puede ver.
4. **Normas derogadas (1 min).** «¿Qué exige la NCG 903 sobre capacitación?» → avisa que está derogada por la NCG 905 en vez de responder con una norma muerta.
5. **Radar en vivo (2 min).** Pestaña Radar → «Ingestar y analizar impacto» sobre la NCG 906. Aparece la alerta: baja el plazo de reclamos de 20 a 10 días y marca **PR-OPS-03** para revisar. Mirar el grafo: 906 → modifica → 901.
6. **El cierre del círculo (1 min).** Volver a Preguntar y repetir la pregunta del plazo: la respuesta trae la advertencia de que el procedimiento quedó desactualizado por la NCG 906.
7. **Actualización en vivo (1 min).** «Agregar documento en vivo»: pegar una circular corta (ej. «## Teletrabajo / Los viernes se trabaja remoto») y preguntarle. Responde en segundos.
8. **Confianza (1 min).** Pestaña Calidad: bitácora de cada consulta (rol, fuentes, bloqueos) y métricas. «Esto mismo corre sobre normativa CMF real: recall@1 híbrido 1,00 y citas exactas 1,00 en el set de prueba.»

**Si algo falla:** sin Gemini el sistema responde en modo extractivo citando el texto literal; decirlo como ventaja («no inventa: si el modelo no está, cita la fuente»).
