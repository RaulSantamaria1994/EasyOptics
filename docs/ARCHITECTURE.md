# Arquitectura de EasyOptics

Este documento describe la arquitectura en capas a la que obliga el artículo X de la [constitución](CONSTITUTION.md). Las decisiones de diseño se justifican en los [ADRs](adr/). El modelo de datos se describe en [DATA-MODEL.md](DATA-MODEL.md).

## Principios

- **Capas con dependencias hacia dentro.** El dominio no depende de nada. Las capas externas dependen de las internas, nunca al revés.
- **Puertos y adaptadores.** El dominio define interfaces (puertos) para todo lo externo: LLM, embeddings, almacenamiento y recuperación. La infraestructura las implementa con adaptadores intercambiables ([ADR 0006](adr/0006-llm-provider-abstraction.md)).
- **YAGNI.** Solo se crea una capa, un módulo o una abstracción cuando una tarea lo necesita.

## Capas de `src/easyoptics/`

```mermaid
flowchart TB
    presentation["presentation<br/>FastAPI · CLI de ingesta · CLI de evaluación"]
    bootstrap["bootstrap.py<br/>raíz de composición"]
    application["application<br/>casos de uso · router · herramientas"]
    domain["domain<br/>entidades · puertos"]
    infrastructure["infrastructure<br/>pgvector · repositorio SQL · adaptadores LLM y embeddings · ingesta"]

    presentation --> application
    application --> domain
    infrastructure --> domain
    bootstrap --> presentation
    bootstrap --> application
    bootstrap --> infrastructure
```

| Capa | Contenido | Puede depender de |
|---|---|---|
| `domain` | Entidades (producto, categoría, mercado, fuente, documento, fragmento, cita…) y puertos: `LLMClient`, `EmbeddingModel`, `CatalogRepository`, `ChunkRetriever`, `SourceRepository`, `QueryTraceRecorder`. Sin dependencias de frameworks. | Nada |
| `application` | Casos de uso (responder una pregunta, buscar en el catálogo, ingerir una fuente), el router con tool calling y las herramientas que expone al LLM (búsqueda en guías y búsqueda en catálogo). | `domain` |
| `infrastructure` | Implementaciones de los puertos: recuperación con pgvector, repositorio SQL del catálogo (SQLAlchemy 2), adaptadores de LLM y de embeddings, adaptador JSONL de trazas de consulta, loaders y pipeline de ingesta. | `domain` |
| `presentation` | Adaptadores de entrada y salida, no visualización: FastAPI (`api.py`: `GET /health` y `POST /questions`, esquemas Pydantic y aviso de finalidad), CLI de ingesta (`cli.py`) y CLI de evaluación (`eval_cli.py`). | `application` |
| `bootstrap.py` | Raíz de composición: lee la configuración del entorno, construye los adaptadores concretos y los inyecta en los casos de uso. La usan la API y las CLI de ingesta y de evaluación. | Todas |

La regla de dependencias la comprueba [tests/test_layers.py](../tests/test_layers.py), un test de pytest que lee los imports con el módulo `ast` de la biblioteca estándar (#67). Además:

- `domain` solo puede importar la biblioteca estándar, porque va sin dependencias de frameworks;
- cualquier módulo de `easyoptics` fuera de las cuatro capas, de `bootstrap.py` y de los `__init__.py` hace fallar el test.

Si cambia esta tabla, cambia también el test.

`presentation` traduce HTTP y CLI a casos de uso. No pinta tablas ni gráficos. El cuaderno [`notebooks/guideline_qa.ipynb`](../notebooks/guideline_qa.ipynb) es un cliente de demostración: vive fuera de `src/easyoptics/`, no forma parte de las capas, llama a la API en `127.0.0.1` y calcula las métricas de operación con [`scripts/query_metrics.py`](../scripts/query_metrics.py). [tests/test_layers.py](../tests/test_layers.py) solo inspecciona `src/`.

## Flujos principales

### Consulta

```mermaid
sequenceDiagram
    participant U as Usuario
    participant API as presentation (FastAPI)
    participant R as application (router)
    participant G as herramienta de guías
    participant C as herramienta de catálogo
    participant LLM as puerto LLMClient

    U->>API: pregunta
    API->>R: caso de uso «responder»
    R->>LLM: tool calling con la allowlist de herramientas
    alt pregunta sobre guías
        R->>G: búsqueda vectorial (ADR 0004 rechazado)
        G-->>R: fragmentos con fuente, sección y página
    else pregunta paramétrica
        R->>C: búsqueda con parámetros validados (ADR 0005)
        C-->>R: productos publicados y vigentes
    end
    R->>LLM: generación con las citas
    R-->>API: respuesta con citas o abstención
    API-->>U: respuesta + aviso de finalidad
```

### Ingesta

```mermaid
flowchart LR
    M[manifiesto de fuentes] --> H{¿hash cambiado?}
    H -- no --> N[sin cambios]
    H -- sí --> S[staging]
    S --> V[validación automática]
    V --> E[revisión del experto]
    E --> P[publicado]
    P --> X[retirado]
```

La ingesta es incremental e idempotente ([ADR 0009](adr/0009-incremental-idempotent-ingestion.md)). Ningún documento entra sin su entrada en el manifiesto (artículo VII).

## Datos y almacenamiento

- PostgreSQL 16 con pgvector guarda catálogo, corpus, fragmentos y embeddings ([ADR 0001](adr/0001-pgvector-over-dedicated-vector-db.md)).
- Los documentos fuente y los datos completos viven fuera de git ([ADR 0011](adr/0011-data-storage-location.md)).

## Índice de ADRs

| # | Decisión | Estado |
|---|---|---|
| [0001](adr/0001-pgvector-over-dedicated-vector-db.md) | pgvector frente a una base de datos vectorial dedicada | Aceptado |
| [0002](adr/0002-section-based-chunking.md) | Chunking por secciones | Aceptado |
| [0003](adr/0003-multilingual-embedding-model.md) | Modelo de embeddings multilingüe | Aceptado |
| [0004](adr/0004-hybrid-search-with-reranker.md) | Búsqueda híbrida con reranker | Rechazado |
| [0005](adr/0005-sql-catalog-with-tool-calling.md) | Catálogo en SQL con tool calling frente a text-to-SQL | Aceptado |
| [0006](adr/0006-llm-provider-abstraction.md) | Abstracción del proveedor de LLM | Aceptado |
| [0007](adr/0007-extensible-catalog-model.md) | Modelo de catálogo extensible | Aceptado |
| [0008](adr/0008-structured-power-ranges.md) | Rangos de potencias como datos estructurados | Aceptado |
| [0009](adr/0009-incremental-idempotent-ingestion.md) | Ingesta incremental e idempotente | Aceptado |
| [0010](adr/0010-embedding-versioning.md) | Versionado de los embeddings | Aceptado |
| [0011](adr/0011-data-storage-location.md) | Dónde viven los datos | Aceptado |
| [0012](adr/0012-local-model-runtime-and-models.md) | Entorno de ejecución local, modelos de generación y juez y lugar de la evaluación | Aceptado |
| [0013](adr/0013-local-deployment.md) | Despliegue en la máquina del autor, sin exponer la API | Aceptado |
