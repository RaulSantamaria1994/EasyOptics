# 002. Ingesta de fuentes

- **Fase:** F3 ([milestone F3 Ingesta](https://github.com/RaulSantamaria1994/EasyOptics/milestone/4)).
- **Estado del documento:** Actualizado al empezar la fase.

## Objetivo

Incorporar los documentos del corpus de forma trazable, incremental e idempotente, que es el objetivo de F3 en [ROADMAP.md](../../ROADMAP.md). Al terminar, ningún documento entra sin su entrada en el manifiesto y volver a ingerir una fuente sin cambios no hace nada.

La ingesta sigue el ciclo de vida del [ADR 0009](../adr/0009-incremental-idempotent-ingestion.md) y el modelo del corpus de [DATA-MODEL.md](../DATA-MODEL.md). El alcance lo confirmó el humano en la issue #43:

- **Embeddings.** F3 crea las tablas `embedding_model` y `chunk_embedding` ([ADR 0010](../adr/0010-embedding-versioning.md)) y el paso de la ingesta que genera embeddings a través del puerto `EmbeddingModel`. En F3 ese paso solo se prueba con un adaptador falso. El adaptador real llega en F4, cuando el [ADR 0003](../adr/0003-multilingual-embedding-model.md) elija el modelo.
- **Parámetros de chunking.** El tamaño máximo, el solapamiento y el tratamiento de las tablas son configuración. La issue de chunking propone valores provisionales justificados, el humano los aprueba en su PR y quedan como provisionales hasta que la evaluación de F4 los fije ([ADR 0002](../adr/0002-section-based-chunking.md)).
- **Descarga.** El mantenedor descarga los PDF a mano en la carpeta local `data/` ([ADR 0011](../adr/0011-data-storage-location.md)), después de comprobar la licencia en la página del titular. La ingesta no descarga nada: verifica el sha256 contra el manifiesto.
- **Revisión.** El experto revisa y publica con comandos de la CLI de ingesta, sin interfaz (decisión de #39).
- **CMP-019.** Esta funcionalidad cubre el campo `non_commercial`, la retirada de una fuente y el listado de las fuentes no comerciales activas. La retirada efectiva antes de la puesta en servicio se comprueba en 008.
- **Manifiesto inicial.** Registrar las fuentes del inventario es una issue propia. El agente puede preparar las entradas, pero las comprobaciones de licencia y de reserva y los sha256 los confirma el humano.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| NFR-003 | Esquema e índices del corpus para 1 000 documentos ([DATA-MODEL.md](../DATA-MODEL.md)). La medición es de las pruebas de carga de 008 |
| NFR-004 | Esquema e índices de los fragmentos con embedding para 500 000 fragmentos. La medición es de 008 |
| SEC-004 | La ingesta usa el rol de escritura `easyoptics_ingest` (`EASYOPTICS_INGEST_DB_PASSWORD`), sin privilegios de esquema ni usar `DATABASE_URL` |
| SEC-009 | El registro `embedding_model` guarda el proveedor, el nombre, la versión y la dimensión de cada modelo. El origen y el hash del modelo real se registran en F4 con su adaptador (003) |
| CMP-017 | Ninguna fuente entra sin su entrada en el manifiesto, con la licencia y la reserva de minería de textos comprobadas, su URL y su fecha ([DATA-SOURCES.md](../compliance/DATA-SOURCES.md)) |
| CMP-018 | La ingesta rechaza una fuente sin licencia que cubra su uso o con reserva de minería de textos, salvo que tenga `permission_ref` |
| CMP-019 | Campo `non_commercial`, retirada de fuentes y listado de las no comerciales activas |

## Historias de usuario

### HU-002-01. Registrar las fuentes en el manifiesto

Como mantenedor, quiero registrar cada fuente en `data/sources.manifest.yaml` con sus campos y que un manifiesto inválido se rechace para que no entre nada sin trazabilidad (artículo VII de la [constitución](../CONSTITUTION.md), CMP-017).

**Criterios de aceptación:**

- [ ] El manifiesto se valida contra los campos y la obligatoriedad de [DATA-SOURCES.md](../compliance/DATA-SOURCES.md), sección 2.
- [ ] Un manifiesto con un campo obligatorio ausente, un valor fuera de los permitidos o un `id` repetido se rechaza con un mensaje que indica la fuente y el campo.
- [ ] El manifiesto es el único archivo de `data/` que se sube a git ([ADR 0011](../adr/0011-data-storage-location.md)).

### HU-002-02. Rechazar lo que no puede entrar

Como mantenedor, quiero que la ingesta rechace una fuente que no está en el manifiesto, cuyo archivo no coincide con su sha256 o que no cumple las condiciones de licencia para que el corpus no se pueda envenenar ni incumplir una licencia (T-04 del [modelo de amenazas](../security/THREAT-MODEL.md), CMP-018).

**Criterios de aceptación:**

- [ ] Un archivo de `data/` sin entrada en el manifiesto no se ingiere.
- [ ] Un archivo cuyo sha256 no coincide con el del manifiesto se rechaza.
- [ ] Una fuente con `license: none` o con `tdm_reservation: reserved` se rechaza si no tiene `permission_ref`.
- [ ] Hay un test para cada caso de rechazo.

### HU-002-03. Extraer la estructura de los PDF

Como mantenedor, quiero extraer de cada PDF su texto con los encabezados y las páginas para que cada fragmento pueda citar documento, sección y página (artículo II, [ADR 0002](../adr/0002-section-based-chunking.md)).

**Criterios de aceptación:**

- [ ] El loader devuelve el texto de cada documento con la jerarquía de encabezados y el número de página de cada parte.
- [ ] El loader se prueba con PDF de prueba propios, no con el corpus.
- [ ] Los documentos en los que no se detectan encabezados se señalan en la salida de la ingesta, porque la calidad de la extracción es un riesgo conocido (R7 de [ROADMAP.md](../../ROADMAP.md)).

### HU-002-04. Dividir en fragmentos por secciones

Como mantenedor, quiero dividir cada documento en fragmentos que no salgan de su sección para que se puedan citar y no corten una recomendación a la mitad ([ADR 0002](../adr/0002-section-based-chunking.md)).

**Criterios de aceptación:**

- [ ] Cada fragmento pertenece a una sola sección y guarda la ruta de encabezados y las páginas de inicio y fin.
- [ ] Las secciones que superan el tamaño máximo se subdividen sin salir de la sección.
- [ ] El tamaño máximo, el solapamiento y el tratamiento de las tablas son configuración, con los valores provisionales que el humano apruebe en el PR de la issue.
- [ ] Cada fragmento tiene un identificador estable y un hash de su contenido.

### HU-002-05. Ingerir de forma incremental e idempotente

Como mantenedor, quiero una CLI de ingesta que solo procese lo nuevo o lo cambiado para que las cargas repetidas sean baratas y seguras ([ADR 0009](../adr/0009-incremental-idempotent-ingestion.md), artículo XIII).

**Criterios de aceptación:**

- [ ] Una segunda ejecución sin cambios no modifica nada (criterio de salida de F3).
- [ ] Si cambia una fuente, solo se reprocesa esa fuente. Una versión nueva de una fuente es una versión de documento nueva, no una sobrescritura ([ADR 0011](../adr/0011-data-storage-location.md)).
- [ ] Dentro de una fuente, solo se regeneran los embeddings de los fragmentos cuyo hash de contenido cambió.
- [ ] Los datos nuevos o cambiados entran en estado `staging` y no son visibles para el asistente.

### HU-002-06. Generar embeddings versionados por modelo

Como mantenedor, quiero que la ingesta genere los embeddings a través del puerto `EmbeddingModel` y los guarde por modelo para poder cambiar de modelo reindexando por partes ([ADR 0010](../adr/0010-embedding-versioning.md)).

**Criterios de aceptación:**

- [ ] Existen las tablas `embedding_model` y `chunk_embedding` de [DATA-MODEL.md](../DATA-MODEL.md).
- [ ] La ingesta genera los embeddings con el modelo indicado y guarda el hash del contenido usado y la fecha.
- [ ] En F3 el paso se prueba con un adaptador falso. No se añade ningún modelo real.

### HU-002-07. Validar, revisar y publicar

Como experto revisor, quiero revisar y publicar con la CLI lo que ha pasado la validación automática para que nada llegue al asistente sin mi revisión ([ADR 0009](../adr/0009-incremental-idempotent-ingestion.md)).

**Criterios de aceptación:**

- [ ] La validación automática pasa a `validated` lo que la supera. Lo que no la supera se queda en `staging` y la carga no avanza ([DATA-MODEL.md](../DATA-MODEL.md)).
- [ ] La CLI lista lo validado, lo marca como `reviewed` y lo publica como `published`.
- [ ] No se puede publicar lo que no está revisado.

### HU-002-08. Retirar fuentes y controlar las no comerciales

Como mantenedor, quiero retirar una fuente sin borrarla y listar las fuentes no comerciales activas para cumplir CMP-019 antes de la puesta en servicio.

**Criterios de aceptación:**

- [ ] Retirar una fuente marca sus versiones de documento y sus fragmentos como `retired` con fecha de fin de vigencia y no borra nada.
- [ ] La CLI lista las fuentes con `non_commercial: true` que tienen contenido publicado, indicando si tienen `permission_ref`.

### HU-002-09. Registrar el inventario inicial

Como mantenedor, quiero registrar en el manifiesto las fuentes del inventario aprobado para empezar a ingerir el corpus ([DATA-SOURCES.md](../compliance/DATA-SOURCES.md), sección 3).

**Criterios de aceptación:**

- [ ] Cada fuente utilizable del inventario tiene su entrada, con la licencia y la reserva de minería de textos comprobadas de nuevo en la página del titular antes de la descarga (CMP-017).
- [ ] Los sha256 y las fechas de comprobación y de descarga los confirma el humano.
- [ ] Las fuentes excluidas de [DATA-SOURCES.md](../compliance/DATA-SOURCES.md), sección 4, no tienen entrada.

## Decisiones que se toman en la fase

- Dependencias directas nuevas de la fase (extractor de PDF y, si se añaden, lector de YAML o biblioteca de CLI), con su licencia y sus transitivas clasificadas según [LICENSING.md](../compliance/LICENSING.md) y [license-policy.toml](../../license-policy.toml) (CMP-023).
- Cómo se valida el manifiesto (por ejemplo, un modelo Pydantic o un esquema).
- Valores provisionales del tamaño máximo, del solapamiento y del tratamiento de las tablas en el chunking, hasta que F4 los fije ([ADR 0002](../adr/0002-section-based-chunking.md)).
- Configuración de idioma del `tsvector` de los fragmentos, teniendo en cuenta que el idioma de cada fuente está en el manifiesto.
- Comprobaciones de la validación automática propias de los documentos y los fragmentos, además de las comunes de [DATA-MODEL.md](../DATA-MODEL.md).
- Nombres y opciones de los comandos de la CLI.

## Issues

Se crean en GitHub al empezar F3, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 002 at the start of F3 | docs | Revisar este documento con lo aprendido en F2 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add source manifest schema and validation | feat | Modelo del manifiesto, validación y tests de manifiestos inválidos | HU-002-01 | 1 |
| 3 | Add corpus tables and indexes | feat | Migración de `source`, `document_version` y `chunk` con estados, `tsvector` e índices B-tree y GIN de [DATA-MODEL.md](../DATA-MODEL.md) | HU-002-04, HU-002-05 | 1 |
| 4 | Add embedding model registry and chunk embedding tables | feat | Migración de `embedding_model` y `chunk_embedding`, y puerto `EmbeddingModel` con adaptador falso para tests. El índice HNSW por modelo se crea al registrar un modelo real, con los parámetros de F5 | HU-002-06 | 3 |
| 5 | Add PDF loader with structure extraction | feat | Loader que devuelve texto, encabezados y páginas, probado con PDF propios | HU-002-03 | 1 |
| 6 | Add section-based chunker | feat | Chunking por secciones con parámetros configurables y valores provisionales aprobados en el PR | HU-002-04 | 5 |
| 7 | Add source admission checks | feat | Rechazo por falta de entrada en el manifiesto, por sha256 distinto y por licencia o reserva sin permiso | HU-002-02 | 2 |
| 8 | Add incremental ingestion CLI | feat | CLI conectada con el rol `easyoptics_ingest` (SEC-004) que detecta cambios por hash, carga en `staging` y es idempotente | HU-002-05 | 3, 6, 7 |
| 9 | Add embedding step to ingestion | feat | Generación de embeddings con el puerto `EmbeddingModel` y regeneración solo de los fragmentos cuyo hash cambió | HU-002-05, HU-002-06 | 4, 8 |
| 10 | Add automatic validation step | feat | Paso de `staging` a `validated` con las comprobaciones de calidad | HU-002-07 | 8 |
| 11 | Add review and publish commands | feat | Comandos para listar, revisar y publicar | HU-002-07 | 10 |
| 12 | Add source retirement and non-commercial report | feat | Retirada sin borrado y listado de fuentes no comerciales con contenido publicado | HU-002-08 | 8 |
| 13 | Register initial sources in the manifest | chore | Entradas del inventario de [DATA-SOURCES.md](../compliance/DATA-SOURCES.md), con comprobaciones y sha256 confirmados por el humano | HU-002-09 | 2 |
| 14 | Document ingestion commands | docs | Comandos de ingesta, revisión y retirada en [COMMANDS.md](../COMMANDS.md) | HU-002-05, HU-002-07, HU-002-08 | 11, 12 |
| 15 | Close phase F3 in roadmap | docs | Comprobar el criterio de salida de F3 y actualizar ROADMAP.md | Todas | 9, 13, 14 |

## Fuera de alcance

- Elección del modelo de embeddings y su adaptador real: 003, en F4 ([ADR 0003](../adr/0003-multilingual-embedding-model.md)).
- Valores definitivos de los parámetros de chunking: 003, con la evaluación de F4.
- Parámetros del índice HNSW y búsqueda híbrida: 004, en F5.
- Importación de catálogos, aunque sus fuentes estén en el mismo manifiesto: 005, en F6.
- Pruebas de carga de NFR-003 y NFR-004: 008, en F9.
- Descarga automática de fuentes.
- Interfaz de revisión: no hay interfaz de usuario prevista (decisión de #39).
