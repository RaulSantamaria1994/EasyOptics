# Política de licencias

Este análisis no constituye asesoramiento jurídico.

Este documento fija la licencia del proyecto y los criterios para aceptar las licencias de las dependencias, los modelos y los datos. El análisis jurídico de las fuentes del corpus y de los catálogos está en [COPYRIGHT.md](COPYRIGHT.md), y su inventario en [DATA-SOURCES.md](DATA-SOURCES.md).

## 1. Licencia del proyecto

- El repositorio se publica con licencia MIT ([LICENSE](../../LICENSE)).
- La licencia MIT cubre el código y la documentación del repositorio. **No cubre** el corpus, los catálogos ni ningún dato de terceros, que no están en el repositorio ([ADR 0011](../adr/0011-data-storage-location.md)) y se rigen por sus propias licencias.
- [NOTICE](../../NOTICE) recoge las atribuciones de terceros.

## 2. Política por tipo de componente

La política la aprobó el humano en la issue #25.

| Decisión | Licencias | Qué se hace |
|---|---|---|
| Se aceptan | Permisivas: MIT, BSD y Apache-2.0 | Se pueden añadir sin más trámite |
| Requieren revisión | Copyleft (GPL, LGPL, AGPL y MPL) y pesos de modelos con restricciones de uso | El humano las revisa en el ADR o en el PR que las introduce, que justifica por qué son compatibles |
| Se rechazan | Cualquier componente sin licencia | No se añade |

Cualquier licencia que no aparezca en la tabla sigue el camino de «Requieren revisión».

### 2.1 Dependencias de código

Se aplica la tabla a cada dependencia directa, y el PR que la añade la clasifica. La comprobación automática de la sección 3 aplica la tabla también a las dependencias transitivas, a partir del SBOM.

### 2.2 Modelos locales: LLM, embeddings y reranker

De momento, los tres modelos se ejecutan en local ([ADR 0006](../adr/0006-llm-provider-abstraction.md), decisión provisional). Los pesos de un modelo pueden tener licencia propia con restricciones de uso, por ejemplo comercial o por número de usuarios. El ADR que elija cada modelo (el de F4 para el LLM, el [ADR 0003](../adr/0003-multilingual-embedding-model.md) y el [ADR 0004](../adr/0004-hybrid-search-with-reranker.md)) registra su licencia y la clasifica con la tabla. El entorno de ejecución local es una dependencia de código y sigue la sección 2.1.

### 2.3 Proveedor de LLM y modelos por API

Esta sección se aplica si se pasa a un proveedor externo. Al elegirlo, su ADR registra:
- sus términos de uso aplicables al uso previsto, incluido el uso profesional;
- quién tiene los derechos sobre las salidas;
- si el proveedor usa las entradas para entrenar sus modelos;
- sus condiciones de protección de datos (CMP-012 y CMP-013 de [DPIA.md](DPIA.md)).

### 2.4 Datos

Las licencias de las fuentes del corpus y de los catálogos no siguen esta tabla, sino el análisis de [COPYRIGHT.md](COPYRIGHT.md) y el procedimiento de [DATA-SOURCES.md](DATA-SOURCES.md).

## 3. Verificación

- **Hasta F2:** revisión humana de cada PR que añada un componente.
- **Desde F2:** la comprobación de licencias es automática. Las decisiones las aprobó el humano en la issue #71.
  - **SBOM.** El job `sbom-licenses` de la CI genera en cada ejecución un SBOM en formato CycloneDX JSON, con `cyclonedx-py environment` sobre el entorno instalado desde `uv.lock`. Lo guarda como artefacto de la ejecución y no se sube a git.
  - **Comprobación.** `scripts/check_licenses.py` comprueba todos los componentes del SBOM, también los transitivos, contra `license-policy.toml`, que traduce a un formato legible por máquina la tabla de la sección 2.
  - **Cuándo falla:** el job falla si un componente no tiene licencia, o si tiene una licencia que no está aceptada y no tiene una excepción aprobada.
  - **Cómo se aprueba una excepción.** El humano la aprueba en la issue o en el PR que introduce el componente. La excepción se añade a `license-policy.toml` con el paquete, la licencia y la referencia a esa aprobación. Solo vale para ese paquete con esa licencia: si el paquete cambia de licencia, la comprobación vuelve a fallar.

### 3.1 Excepciones aprobadas

#### Herramientas de desarrollo y de la CI

Todas son dependencias transitivas de herramientas de desarrollo y de la CI, y no las usa el código de EasyOptics. El humano las aprobó en la issue indicada como excepciones por paquete, sin aceptar sus licencias en general. Si alguna pasa a ser una dependencia de ejecución, su excepción se revisa en el PR que la introduzca.

| Paquete | Licencia | Viene de | Aprobada en |
|---|---|---|---|
| pathspec | MPL-2.0 | mypy | #71 |
| certifi | MPL-2.0 | pip-audit | #71 |
| defusedxml | Python-2.0 | pip-audit | #71 |
| chardet | 0BSD | cyclonedx-bom | #71 |
| isoduration | ISC | cyclonedx-bom | #71 |
| fqdn | MPL-2.0 | cyclonedx-bom | #71 |
| distlib | PSF-2.0, Python-2.0 | virtualenv ← pre-commit | #62 |

#### Dependencias de ejecución

El humano las aprobó como excepciones por paquete en la issue indicada.

| Paquete | Licencia | Viene de | Aprobada en |
|---|---|---|---|
| psycopg | LGPL-3.0-only | Dependencia directa: driver de PostgreSQL | #64 |
| psycopg-binary | LGPL-3.0-only | psycopg, extra `binary` | #64 |
| typing-extensions | PSF-2.0 | SQLAlchemy, Alembic, psycopg, FastAPI, Pydantic y mypy | #71, y en #64 para su uso en ejecución |
| cffi | MIT-0 | cryptography ← pdfminer.six | #96 |

La sección 4 de la LGPL-3.0 («Combined Works») solo impone obligaciones al transmitir una obra que combina la biblioteca: un aviso, una copia de la licencia y la posibilidad de sustituir la biblioteca ([texto de la LGPL-3.0](https://www.gnu.org/licenses/lgpl-3.0.txt), consultado el 2026-12-05). Hoy psycopg no se transmite: el repositorio solo contiene código propio, y uv instala psycopg desde PyPI en cada máquina. El sistema no se distribuye empaquetado ([ADR 0013](../adr/0013-local-deployment.md)), así que la sección 4 no se activa. Empaquetar la API en un contenedor exige antes un ADR nuevo y, si se distribuye esa imagen, hay que cumplir la sección 4.

### 3.2 Componentes fuera de Python

Estos componentes no aparecen en el SBOM de Python, así que la comprobación automática no los cubre. Se clasifican a mano en el PR que los introduce.

| Componente | Versión | Licencia | Dónde se usa | Aprobado en |
|---|---|---|---|---|
| PostgreSQL | 16 | PostgreSQL License | Imagen `pgvector/pgvector` de `compose.yaml` | #63 |
| pgvector | 0.8.7 | PostgreSQL License | Imagen `pgvector/pgvector` de `compose.yaml` ([ADR 0001](../adr/0001-pgvector-over-dedicated-vector-db.md)) | #63 |
| Ollama | 0.40.22 | MIT | Entorno local de ejecución de modelos ([ADR 0012](../adr/0012-local-model-runtime-and-models.md)) | #125 |
| Qwen3-14B (`qwen3:14b-q4_K_M`) | `Q4_K_M` (`14.8B`) | Apache-2.0 | Modelo local de generación y juez ([ADR 0012](../adr/0012-local-model-runtime-and-models.md)) | #125 |
| BGE-M3 (`bge-m3:567m`) | `567M` | MIT | Modelo local de embeddings multilingües ([ADR 0003](../adr/0003-multilingual-embedding-model.md)) | #140 |
| Qwen3-Reranker-0.6B (`easyoptics-qwen3-reranker:0.6b-e61197e-f16`) | Revisión `e61197e`, GGUF F16 | Apache-2.0 | Modelo local reranker ([ADR 0012](../adr/0012-local-model-runtime-and-models.md), anexo) | #177 |
| llama.cpp | `v1.1.1` | MIT | Conversión única del reranker a GGUF, fuera del proyecto ([ADR 0012](../adr/0012-local-model-runtime-and-models.md), anexo) | #177 |

- **Licencia:** la PostgreSQL License es permisiva y está aprobada por la OSI, pero no está en la tabla de la sección 2. Por eso la aprobó el humano.
- **Paquetes de Debian:** la imagen se clasifica por sus componentes principales. Los paquetes del sistema base no se revisan uno a uno. La imagen completa no se escanea, porque el sistema se queda en la máquina del autor ([ADR 0013](../adr/0013-local-deployment.md)). Sacarlo de ella exige antes un ADR nuevo y ese escaneo.

## 4. Requisitos

- **CMP-023.** Toda dependencia de código y todo modelo se clasifican con la tabla de la sección 2 antes de añadirse. Los que requieren revisión solo entran con la aprobación del humano en su ADR o en su PR, y los que no tienen licencia no entran.

## 5. Documentos relacionados

- [Análisis de derechos de autor y de bases de datos](COPYRIGHT.md).
- [Inventario de fuentes de datos](DATA-SOURCES.md).
- [NOTICE](../../NOTICE).
- [LICENSE](../../LICENSE).
