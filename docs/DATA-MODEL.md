# Modelo de datos de EasyOptics

Este documento describe el modelo de datos lógico del catálogo y del corpus. Está pensado para crecer en fabricantes, productos, categorías, mercados y documentos sin rehacer la arquitectura (artículo XIII de la [constitución](CONSTITUTION.md)). Las decisiones que lo sustentan están en los ADRs [0007](adr/0007-extensible-catalog-model.md), [0008](adr/0008-structured-power-ranges.md), [0009](adr/0009-incremental-idempotent-ingestion.md), [0010](adr/0010-embedding-versioning.md) y [0011](adr/0011-data-storage-location.md).

Los nombres de tablas y columnas son orientativos. El esquema definitivo se crea con migraciones de Alembic en F3 y F6.

## Reglas generales

- **Identificadores estables.** Cada producto, material, fuente y versión tiene un identificador que no cambia aunque se corrija un dato. Así no se rompen las citas, la evaluación ni el historial.
- **Trazabilidad.** Toda fila del catálogo y todo fragmento del corpus guarda su fuente, su versión, su mercado y su estado de revisión.
- **Vigencia.** Cada versión de un producto guarda desde cuándo y hasta cuándo es válida. El asistente responde con la versión vigente, salvo que se le pida otra.
- **Mercado.** Se identifica con el código de país ISO 3166-1 alfa-2 (`ES`, `GB`, `US`…). El mercado forma parte de la clave de producto y de disponibilidad.
- **Nada inventado.** Un parámetro que la fuente no publica se deja vacío. Nunca se completa ni se infiere (artículo XIV).

## Estados de revisión

Todo producto, bloque de disponibilidad, documento y fragmento tiene un estado, según el ciclo de vida del [ADR 0009](adr/0009-incremental-idempotent-ingestion.md):

| Estado | Significado | Visible para el asistente |
|---|---|---|
| `staging` | Recién cargado | No |
| `validated` | Ha pasado la validación automática | No |
| `reviewed` | Revisado por el experto | No |
| `published` | Publicado | Sí, si está vigente |
| `retired` | Retirado o descatalogado (con fecha de fin de vigencia) | Solo si se pide una versión histórica |

Una carga que no pasa la validación se queda en `staging` y no avanza.

## Entidades del catálogo

```mermaid
erDiagram
    MANUFACTURER ||--o{ PRODUCT_FAMILY : tiene
    MANUFACTURER ||--o{ PRODUCT : fabrica
    PRODUCT_FAMILY ||--o{ PRODUCT : agrupa
    CATEGORY ||--o{ PRODUCT : clasifica
    CATEGORY ||--o{ CATEGORY_ATTRIBUTE : define
    MARKET ||--o{ PRODUCT : "se vende en"
    SOURCE ||--o{ CATALOG_VERSION : origina
    CATALOG_VERSION ||--o{ PRODUCT : contiene
    PRODUCT ||--o| CATEGORY_ATTRIBUTES : "atributos tipados"
    PRODUCT ||--o{ AVAILABILITY_BLOCK : "disponible en"
    AVAILABILITY_BLOCK ||--|{ AVAILABILITY_RANGE : combina
```

| Entidad | Contenido principal |
|---|---|
| **Fabricante** (`manufacturer`) | Identificador estable y nombre. |
| **Familia** (`product_family`) | Agrupa productos de un fabricante, por ejemplo las variantes esférica, tórica y multifocal de una misma lente. Fabricante y nombre. |
| **Categoría** (`category`) | Identificador estable (por ejemplo `contact_lens` o `spectacle_lens`), nombre, versión de su esquema y tabla tipada asociada. |
| **Atributo de categoría** (`category_attribute`) | Registro de los atributos de cada categoría: nombre, tipo, unidad, si se puede filtrar y dónde vive (tabla tipada, `extra_attributes` o disponibilidad). La herramienta de búsqueda y el importador lo leen ([ADR 0007](adr/0007-extensible-catalog-model.md)). |
| **Mercado** (`market`) | Código ISO 3166-1 alfa-2 y nombre. |
| **Fuente** (`source`) | Identificador del manifiesto de fuentes, título, URL, licencia, sha256 y fecha de descarga. Las fuentes de catálogo registran además su mercado y su fecha de vigencia ([DATA-SOURCES.md](compliance/DATA-SOURCES.md), sección 2). |
| **Versión de catálogo** (`catalog_version`) | Una carga concreta de una fuente: fuente, sha256 del contenido cargado, fecha de carga y estado. |
| **Producto** (`product`) | Núcleo común: identificador estable, fabricante, familia, categoría, nombre, mercado, versión de catálogo, vigencia (`valid_from` y `valid_to`), estado de revisión y `extra_attributes` (JSONB validado). |
| **Atributos tipados** (por ejemplo `contact_lens_attributes`) | Una tabla por categoría, unida 1:1 al producto, con los atributos por los que se filtra. Su contenido lo define el esquema de cada categoría en F6. |
| **Bloque de disponibilidad** (`availability_block`) | Una combinación válida de parámetros de un producto en un mercado y una versión, con su estado ([ADR 0008](adr/0008-structured-power-ranges.md)). |
| **Rango de disponibilidad** (`availability_range`) | Parámetro, `desde`, `hasta` y `paso` en `numeric`, y la unidad. Pertenece a un bloque. |

## Entidades del corpus

```mermaid
erDiagram
    SOURCE ||--o{ DOCUMENT_VERSION : origina
    DOCUMENT_VERSION ||--o{ CHUNK : "se divide en"
    CHUNK ||--o{ CHUNK_EMBEDDING : "tiene vectores"
    EMBEDDING_MODEL ||--o{ CHUNK_EMBEDDING : genera
```

| Entidad | Contenido principal |
|---|---|
| **Versión de documento** (`document_version`) | Fuente, sha256, huella del texto extraído y de sus secciones (`content_sha256`), idioma, mercado si aplica, fecha de ingesta y estado. Un mismo PDF tiene una versión nueva cuando cambia su texto extraído (#206) o la ruta de sección de algún fragmento (#205). |
| **Fragmento** (`chunk`) | Identificador estable, versión de documento, ruta de encabezados de la sección, páginas de inicio y fin, texto, hash del contenido, vector de búsqueda léxica (`tsvector`) y estado ([ADR 0002](adr/0002-section-based-chunking.md)). |
| **Modelo de embeddings** (`embedding_model`) | Proveedor, nombre, versión, dimensión y estado (`active`, `building` o `retired`) ([ADR 0010](adr/0010-embedding-versioning.md)). |
| **Embedding de fragmento** (`chunk_embedding`) | Fragmento, modelo, vector, hash del contenido usado y fecha de generación. |

## Cómo se añade una categoría nueva

1. **Esquema de atributos.** Se definen los atributos de la categoría (nombre, tipo, unidad, obligatorio o no, si se puede filtrar), cada uno con la fuente que lo publica.
2. **Migración.** Una migración de Alembic crea la tabla tipada de la categoría e inserta su fila en `category` y sus filas en `category_attribute`.
3. **Reglas de validación.** Se añaden las comprobaciones propias de la categoría (rangos válidos, unidades, campos obligatorios) a las comprobaciones comunes de calidad.
4. **Evaluación.** Se añaden las preguntas de la categoría al dataset dorado, organizado por categoría y por fuente ([EVALUATION.md](EVALUATION.md)).

No se modifican el router ni la herramienta de búsqueda ([ADR 0005](adr/0005-sql-catalog-with-tool-calling.md)). Un test lo comprueba (F6).

## Comprobaciones de calidad en cada ingesta

- **Rangos coherentes:** `desde ≤ hasta`, `paso > 0` y `hasta` alcanzable desde `desde` con ese paso.
- **Unidades:** presentes y coherentes con el registro de atributos.
- **Campos obligatorios:** los del núcleo y los obligatorios de la categoría.
- **Duplicados:** no hay dos productos con la misma clave (fabricante, nombre, mercado y versión de catálogo).
- **Fuente:** toda fila tiene una fuente con su entrada en el manifiesto.

## Requisitos no funcionales de escala

Objetivos confirmados por el humano el 2026-12-03. NFR-003, NFR-004 y NFR-006 se comprueban con las pruebas de carga de F9. NFR-001, NFR-002 y NFR-005 se comprueban con las de F6, cuando exista el catálogo.

| ID | Requisito | Objetivo |
|---|---|---|
| NFR-001 | Productos publicados, en todas las categorías y mercados, que el sistema soporta | 10 000 |
| NFR-002 | Filas de disponibilidad (`availability_range`) que el sistema soporta | 1 000 000 |
| NFR-003 | Documentos del corpus que el sistema soporta | 1 000 |
| NFR-004 | Fragmentos con embedding que el sistema soporta | 500 000 |
| NFR-005 | Latencia p95 de la búsqueda en catálogo con los volúmenes de NFR-001 y NFR-002, sin LLM | ≤ 200 ms |
| NFR-006 | Latencia p95 de la recuperación, sin generación, con los volúmenes de NFR-003 y NFR-004 ([ADR 0004](adr/0004-hybrid-search-with-reranker.md), rechazado: la API usa solo búsqueda vectorial) | ≤ 1 s |

### Medida de NFR-003, NFR-004 y NFR-006

El 2026-12-12 se midió `retrieve()` sobre `easyoptics_volume` con 1 000 documentos y 500 000 fragmentos (NFR-003 y NFR-004). Las 5 pasadas de 300 consultas de cada estado cumplieron NFR-006: el p95 del tiempo total quedó por debajo de 1 000 ms y cada consulta devolvió 5 resultados (`top_k`).

**Qué incluye el tiempo.** El de `retrieve()` completo, con el embedding de la pregunta en Ollama. La búsqueda usa el modelo activo, el rol `easyoptics_query` y `top_k` = 5. Las consultas se lanzan de una en una. El vector de búsqueda es sintético, de la misma distribución que los datos cargados; el texto de la pregunta rota las `guides` del dataset dorado.

| Estado | p95 de `total_ms` (ms) en las 5 pasadas |
|---|---|
| Todo vigente | 267,4 · 137,2 · 111,1 · 106,9 · 107,0 |
| 67,4 % de fragmentos retirados | 109,5 · 107,8 · 111,3 · 107,4 · 108,0 |

**Entorno de medida** (2026-12-12, máquina del autor, sin otra carga deliberada):

| Ámbito | Dato |
|---|---|
| Equipo | MS-7E26; AMD Ryzen 7 7700 de 8 núcleos; 31,1 GiB de RAM física |
| Sistema | Microsoft Windows NT 10.0.26300.0 |
| Docker Engine | 29.10.1; 16 CPU y 15,18 GiB de memoria para el demonio |
| PostgreSQL | 16.16 (Debian 16.16-1.pgdg12+1) |
| pgvector | 0.8.7 |
| Ollama | 0.40.22; embedding `bge-m3:567m` (proveedor ollama, 1024 dimensiones) |
| Versión del modelo (`embedding_model.version`) | `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab` |
| Modelo activo (`active_model_id`) | 1 |
| Herramientas | uv 0.13.12; Python 3.12.9 |
| Semilla | 1 |
| Búsqueda (código) | `hnsw.ef_search` = 40; `hnsw.iterative_scan` = `strict_order` |
| Parámetros leídos en sesión de consulta | `hnsw.ef_search` = 40; `hnsw.iterative_scan` = `off`; `hnsw.max_scan_tuples` = 20 000 |

**Límites.** Los datos son textos inventados y vectores sintéticos. El segundo estado retira las versiones con `id % 100 >= 32` (el 68 % de las versiones; el 67,4 % de los fragmentos), cerca del 68,1 % de fragmentos no vigentes en la base de datos real. La medida comprueba latencia y número de resultados; no mide recall semántico frente al corpus real. Una sola corrida, sin forzar caché fría. El comando está en [COMMANDS.md](COMMANDS.md), sección «Datos de volumen».

## Índices previstos

- **HNSW de pgvector** sobre `chunk_embedding`: uno por modelo, de expresión y parcial ([ADR 0010](adr/0010-embedding-versioning.md)). Fijado en F5 (#175):
  - **Forma:** `USING hnsw ((embedding::vector(<dimensiones>)) vector_cosine_ops) WHERE embedding_model_id = <id>`, con el nombre `ix_chunk_embedding_hnsw_model_<id>`. La consulta usa la misma expresión y ordena solo por distancia.
  - **Construcción:** `m = 16` y `ef_construction = 64`, los valores por defecto de pgvector 0.8.7.
  - **Búsqueda:** `hnsw.ef_search = 40` e `hnsw.iterative_scan = strict_order`, fijados en cada consulta con `set_config(…, true)`.
  - **Medición con 5 repeticiones:** recall@5 de 0,8214, igual que la búsqueda exacta de la línea base y con los mismos aciertos por fuente. Latencia p95 de 46,7 ms (mediana), frente a 84,9 ms.
  - **Cuándo se crea:** la migración `c41f0e7a9b12` crea el índice del modelo activo al aplicarse, y no hace nada si no hay modelo activo. Al activar otro modelo, su índice se crea en una migración nueva.
- **Texto completo:** GIN sobre el `tsvector` de los fragmentos para la búsqueda léxica ([ADR 0004](adr/0004-hybrid-search-with-reranker.md)). La consulta (#174) usa `search_vector @@ tsquery`, que aprovecha este índice. El `tsquery` es el OR de los términos de la pregunta, normalizada con la configuración elegida ([004-guideline-qa.md](features/004-guideline-qa.md)). Desde #178, la búsqueda léxica solo se usa como variante evaluable.
- **Filtros del catálogo:** B-tree sobre fabricante, categoría, mercado, estado y vigencia (`valid_from` y `valid_to`) de `product`, y sobre las columnas filtrables de cada tabla tipada.
- **Rangos:** B-tree sobre `(parámetro, desde, hasta)` de `availability_range`. Opcionalmente, un `numrange` generado con índice GiST si las pruebas de carga lo justifican ([ADR 0008](adr/0008-structured-power-ranges.md)).
- **Filtros del corpus:** B-tree sobre fuente, mercado y estado de `document_version` y `chunk`. Los filtros se aplican antes o durante la búsqueda vectorial, no después ([ADR 0001](adr/0001-pgvector-over-dedicated-vector-db.md)).
