---
status: accepted
date: 2026-12-08
decision-makers: RaulSantamaria1994
---

# Usar un modelo de embeddings multilingüe elegido con la evaluación

## Contexto y problema

Los usuarios preguntan en español o en inglés, pero todas las fuentes actuales del corpus están en inglés ([DATA-SOURCES.md](../compliance/DATA-SOURCES.md)). La recuperación debe encontrar fragmentos relevantes aunque la pregunta esté en español y el documento en inglés. Había que elegir el modelo concreto de embeddings locales y verificar su licencia, dimensiones, ventana de contexto, origen y hashes (`SEC-009`, `CMP-023`).

## Factores de decisión

- Recuperación entre idiomas, en particular español frente a fuentes en inglés.
- Licencia de los pesos compatible sin restricciones en [LICENSING.md](../compliance/LICENSING.md) (`MIT`, `BSD` o `Apache-2.0`, `CMP-023`).
- Ejecución local en Ollama (`127.0.0.1:11434`, [ADR 0012](0012-local-model-runtime-and-models.md)), sin enviar datos del corpus ni consultas a terceros.
- Trazabilidad e integridad mediante etiqueta fijada y digest SHA-256 verificable (`SEC-009`).
- Dimensión del vector compatible con índices HNSW de pgvector (`<= 2000` dimensiones) y ventana de contexto suficiente para fragmentos de hasta `1500` caracteres ([ADR 0002](0002-section-based-chunking.md)).
- Resultado medido en la evaluación de recuperación sobre el dataset dorado (artículo III).

## Opciones consideradas

Se compararon en la issue #140 tres candidatos multilingües de pesos abiertos en Ollama local (`ChunkingConfig(1500, 200, keep_intact)`, `5076` fragmentos de los **42 PDFs**, **84 preguntas `guides` validadas** —`42 es` + `42 en`— y `top_k=5`):

| Modelo candidato | Licencia | Dims | Contexto | Tiempo corpus (s) | p95 consulta (ms) | `recall@5` global | `MRR@5` global | `recall@5` ES | `MRR@5` ES | `recall@5` EN | `MRR@5` EN |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **`bge-m3:567m`** (BAAI) | `MIT` | 1024 | 8192 | 111.39 | 291.64 | **0.8214** | **0.5788** | **0.8095** | **0.5698** | **0.8333** | 0.5877 |
| `qwen3-embedding:0.6b` | `Apache-2.0` | 1024 | 32768 | 120.38 | 290.67 | 0.7381 | 0.5327 | 0.7143 | 0.4754 | 0.7619 | 0.5901 |
| `snowflake-arctic-embed2:568m` | `Apache-2.0` | 1024 | 8192 | 84.03 | 290.19 | 0.7262 | 0.5502 | 0.6429 | 0.5048 | 0.8095 | **0.5956** |

Desglose de `bge-m3:567m` por familia de guías (`recall@5` / `MRR@5`): `imi-2023` `1.0000` / `0.7286`; `imi-2019` `0.9444` / `0.6546`; `tfos-dews-iii` `0.9000` / `0.4567`; `imi-2021` `0.7857` / `0.5679`; `imi-2025` `0.6667` / `0.5028`; `bcla-clear` `0.6250` / `0.5052`.

Se descartaron en el análisis inicial modelos solo en inglés (con o sin paso previo de traducción), porque añaden latencia y riesgo de error al traducir terminología optométrica.

## Decisión

Se elige **`bge-m3:567m`** (BAAI `bge-m3`, ejecutado en Ollama local mediante `OllamaEmbeddingModel` detrás del puerto `EmbeddingModel`), decisión confirmada por el humano en la issue #140:

- **Origen verificable (`SEC-009`):** biblioteca oficial de Ollama (`https://ollama.com/library/bge-m3`), manifiesto OCI `https://registry.ollama.ai/v2/library/bge-m3/manifests/567m`, verificado el `2026-12-08`.
- **Versión fijada:** etiqueta `bge-m3:567m` (coincide con el alias `bge-m3:latest` en la fecha de verificación).
- **Hashes SHA-256 verificados (`SEC-009`):**
  - Manifiesto OCI (`567m`): `sha256:7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab`
  - Capa de pesos (`model`, `1 157 671 200` bytes): `sha256:daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c`
  - Capa de licencia (`license`, `1068` bytes): `sha256:a406579cd136771c705c521db86ca7d60a6f3de7c9b5460e6193a2df27861bde`
- **Licencia (`CMP-023`):** `MIT` (`MIT License`, verificada en la capa de licencia del manifiesto OCI); **se acepta** sin restricciones adicionales según [LICENSING.md](../compliance/LICENSING.md), sección 2, y se registra en la sección 3.2.
- **Dimensiones y contexto:** vector denso de `1024` dimensiones (compatible con pgvector y futuros índices HNSW) y ventana de `8192` tokens.

### Consecuencias

- **Bueno:** supera en +8.3 puntos globales (`0.8214` vs `0.7381`) y en +9.5 a +16.7 puntos en consultas cruzadas en español (`0.8095` vs `0.7143` y `0.6429`) a las alternativas evaluadas con latencia de consulta equivalente (`~291 ms` p95), manteniendo licencia `MIT` y ~`1.16 GB` en disco/VRAM. Además, el versionado de embeddings ([ADR 0010](0010-embedding-versioning.md)) permite sustituirlo en el futuro sin perder compatibilidad.
- **Malo:** las familias con mayor proporción de tablas densas o encabezados fragmentados en `PdfMinerLoader` (`bcla-clear` `0.6250`, `imi-2025` `0.6667`) muestran margen de mejora; en F5 se midió la búsqueda híbrida con *reranker* y se rechazó ([ADR 0004](0004-hybrid-search-with-reranker.md), #178).

### Confirmación

- Comparativa de recuperación medida en la issue #140 (`HU-003-07`) sobre el dataset dorado completo de `guides`.
- Ejecución completa en PostgreSQL/pgvector para fijar parámetros (`#141`) y línea base de recuperación (`#142`).

## Pros y contras de las opciones

### `bge-m3:567m` (elegido)

- **Bueno:** mejor rendimiento global y mejor recuperación cruzada español → inglés con amplia ventaja (`0.8095`), licencia `MIT` embebida en el manifiesto OCI y `1024` dimensiones.
- **Malo:** tiempo de indexación del corpus ligeramente mayor que `snowflake-arctic-embed2:568m` (`111.39 s` frente a `84.03 s` en lotes de 16).

### `qwen3-embedding:0.6b` y `snowflake-arctic-embed2:568m` (descartados)

- **Bueno:** ambos `Apache-2.0`, `1024` dimensiones y latencia de consulta similar (`~290 ms` p95); `snowflake-arctic-embed2:568m` es el más rápido indexando el corpus (`84.03 s`) y obtiene buen MRR en inglés (`0.5956`).
- **Malo:** caen de forma apreciable en consultas en español (`0.7143` y `0.6429` de `recall@5`) y en fuentes como `tfos-dews-iii` (`0.50` y `0.40` frente a `0.90` de `bge-m3:567m`).
