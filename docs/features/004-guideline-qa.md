# 004. Preguntas sobre guías

- **Fase:** F5 ([milestone F5 RAG de guías](https://github.com/RaulSantamaria1994/EasyOptics/milestone/6)).
- **Estado del documento:** Aprobado.

## Objetivo

Responder preguntas sobre guías clínicas y fichas técnicas con citas de documento, sección y página, que es el objetivo de F5 en [ROADMAP.md](../../ROADMAP.md) y la primera función de CMP-002 ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)). Sin evidencia suficiente, el sistema devuelve el texto literal del artículo II de la [constitución](../CONSTITUTION.md). Al terminar, la evaluación no muestra regresión frente a la línea base.

El alcance lo confirmó el humano en la issue #47:

- **Sin router en F5.** El endpoint llama directamente al caso de uso de guías. En F7 el router se pone delante, con el mismo endpoint y el mismo esquema de respuesta, y la búsqueda de guías pasa a ser una de sus herramientas (006).
- **Tipos de respuesta.** El esquema de la API tiene los tres tipos de FR-003 desde F5, pero en F5 el sistema solo produce «respuesta con citas» y «abstención». Las métricas `out_of_scope` y `adversarial` entran en la línea base de F5 con el resultado que den, y F8 las mejora con un PR que actualiza la línea base (007).
- **Idioma.** La respuesta generada va en el idioma de la pregunta. El aviso y el texto de abstención van siempre en su texto literal en español, porque cambiarlos exige su propia issue.
- **Calibración del juez.** La issue de calibración de [003](003-evaluation.md) (issue 17) se crea en el milestone F5 y el cierre de F5 depende de ella.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| FR-001 | La API incluye el aviso literal de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 6, en cada respuesta |
| FR-003 | El esquema de la respuesta indica su tipo de forma estructurada |
| NFR-006 | La evaluación mide la latencia p95 de la recuperación frente al objetivo de [DATA-MODEL.md](../DATA-MODEL.md). Las pruebas de carga con el volumen de NFR-003 y NFR-004 son de 008 |
| SEC-003 | Los fragmentos se pasan al LLM delimitados y marcados como datos. La lista permitida de herramientas es de 006 |
| SEC-005 | La salida del LLM se valida con el esquema de la respuesta antes de usarse |
| SEC-006 | Cada cita se comprueba en código contra los fragmentos recuperados en la misma petición |
| SEC-007 | Los prompts no contienen secretos y los controles de citas y abstención están en código |
| CMP-002 | La función de preguntas sobre guías y fichas técnicas. La de catálogos es de 005 |
| CMP-008 | El aviso informa de que las respuestas las genera una IA |
| CMP-009 | Cada respuesta generada se marca como generada por IA en un formato legible por máquina ([AI-ACT.md](../compliance/AI-ACT.md)) |
| CMP-020 | Las respuestas muestran fragmentos literales solo en la medida necesaria y no se ofrece el documento completo ([COPYRIGHT.md](../compliance/COPYRIGHT.md)) |

## Historias de usuario

### HU-004-01. Buscar con búsqueda híbrida

Como mantenedor, quiero combinar la búsqueda vectorial y la léxica para recuperar tanto conceptos como términos exactos ([ADR 0004](../adr/0004-hybrid-search-with-reranker.md)).

**Criterios de aceptación:**

- [ ] Las dos búsquedas aplican los mismos filtros de metadatos, antes o durante la búsqueda vectorial ([ADR 0001](../adr/0001-pgvector-over-dedicated-vector-db.md)).
- [ ] Solo se recuperan fragmentos publicados y vigentes ([DATA-MODEL.md](../DATA-MODEL.md)).
- [ ] La búsqueda vectorial solo usa vectores del modelo de embeddings activo, y un test lo comprueba ([ADR 0010](../adr/0010-embedding-versioning.md)).
- [ ] El índice HNSW del modelo activo existe con los parámetros que se fijen en la fase.

### HU-004-02. Reordenar con un reranker

Como mantenedor, quiero reordenar los mejores candidatos con un reranker detrás de su propio puerto para mejorar la precisión de los primeros resultados ([ADR 0004](../adr/0004-hybrid-search-with-reranker.md)).

**Criterios de aceptación:**

- [ ] El reranker se ejecuta en local detrás de su puerto ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).
- [ ] El modelo tiene origen verificable, versión fijada, hash registrado (SEC-009) y licencia clasificada (CMP-023).
- [ ] Los tests usan un adaptador falso.

### HU-004-03. Generar con el modelo local

Como mantenedor, quiero un adaptador de `LLMClient` para el modelo de generación elegido en F4 para que los casos de uso no dependan del entorno de ejecución ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).

**Criterios de aceptación:**

- [ ] El adaptador cumple el contrato del puerto: mensajes, límites de tokens y uso devuelto.
- [ ] `application` no importa el cliente del entorno de ejecución, y el test de capas lo comprueba.
- [ ] Los tests usan un adaptador falso y determinista.

### HU-004-04. Responder con citas o abstenerse

Como óptico-optometrista, quiero que cada respuesta cite documento, sección y página, o diga que no hay evidencia, para poder comprobar la fuente (artículo II).

**Criterios de aceptación:**

- [ ] Toda afirmación clínica de la respuesta lleva una cita con documento, sección y página.
- [ ] Sin evidencia suficiente, la respuesta es el texto literal del artículo II, y un test lo comprueba.
- [ ] La respuesta generada va en el idioma de la pregunta.

### HU-004-05. Tratar el contenido recuperado y la salida del LLM como no confiables

Como mantenedor, quiero delimitar los fragmentos como datos, validar la salida del LLM y comprobar cada cita en código para que una inyección o una cita inventada no lleguen al usuario (SEC-003, SEC-005, SEC-006, SEC-007, T-03).

**Criterios de aceptación:**

- [ ] Los fragmentos se pasan al LLM delimitados y marcados como datos.
- [ ] La salida del LLM se valida con el esquema antes de usarse. Si no lo cumple, no se devuelve.
- [ ] Una cita que no corresponde a un fragmento recuperado en la misma petición se descarta. Si una afirmación queda sin cita, se aplica la abstención.
- [ ] Los prompts están en el repositorio, sin secretos, y su versión se registra en la línea base ([EVALUATION.md](../EVALUATION.md), sección 5).

### HU-004-06. Consultar por la API con aviso, tipo y marca de IA

Como óptico-optometrista, quiero consultar por la API y recibir con cada respuesta el aviso, su tipo y la marca de que la ha generado una IA para saber qué estoy leyendo (FR-001, FR-003, CMP-008, CMP-009).

**Criterios de aceptación:**

- [ ] Cada respuesta incluye el texto literal del aviso de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 6.
- [ ] El esquema indica el tipo de respuesta con los tres valores de FR-003.
- [ ] Cada respuesta generada lleva una marca de IA legible por máquina.
- [ ] La API sigue escuchando solo en local (SEC-001).

### HU-004-07. Limitar el texto literal

Como mantenedor, quiero limitar los fragmentos literales que muestra la respuesta para no ofrecer el contenido de los documentos más allá de lo necesario (CMP-020).

**Criterios de aceptación:**

- [ ] La respuesta no incluye más texto literal de un fragmento que el límite que se fije en la fase.
- [ ] La API no ofrece la descarga ni la consulta completa de ningún documento del corpus.

### HU-004-08. Medir frente a la línea base

Como mantenedor, quiero comparar las variantes de búsqueda y añadir las métricas de respuesta a la línea base para que cada decisión de F5 se apoye en medidas (artículo III).

**Criterios de aceptación:**

- [ ] Se comparan solo vectorial, híbrida, e híbrida con reranker con recall@k, MRR, exactitud de las citas y latencia p95, y el [ADR 0004](../adr/0004-hybrid-search-with-reranker.md) pasa a «Aceptado» solo si hay mejora sin regresión.
- [ ] Las métricas de respuesta, incluidas `out_of_scope` y `adversarial`, entran en la línea base en un PR que lo dice expresamente (NFR-009).
- [ ] La faithfulness solo bloquea fusiones después de la calibración del juez (NFR-011).

## Decisiones que se toman en la fase

- Método de fusión, número de candidatos y modelo reranker ([ADR 0004](../adr/0004-hybrid-search-with-reranker.md)).
- Parámetros de construcción y búsqueda del índice HNSW ([DATA-MODEL.md](../DATA-MODEL.md)).
- Solución técnica de la marca de IA legible por máquina (CMP-009, [AI-ACT.md](../compliance/AI-ACT.md)).
- Límite de texto literal por respuesta (CMP-020).
- Cómo se delimitan los fragmentos en el prompt (SEC-003).
- Esquema de la petición y de la respuesta de la API, y ruta del endpoint.
- Criterio de «evidencia suficiente» para abstenerse.

## Issues

Se crean en GitHub al empezar F5, en su milestone, junto con la issue 17 de [003](003-evaluation.md) (calibración del juez).

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 004 at the start of F5 | docs | Revisar este documento con lo aprendido en F4 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add local LLM client adapter | feat | Adaptador de `LLMClient` para el modelo de generación del ADR de F4, con tests con adaptador falso | HU-004-03 | 1 |
| 3 | Add lexical chunk search | feat | Búsqueda de texto completo sobre el `tsvector`, con filtros de estado, vigencia y metadatos | HU-004-01 | 1 |
| 4 | Add HNSW index and vector search for the active model | feat | Índice HNSW parcial del modelo activo y búsqueda vectorial con los mismos filtros | HU-004-01 | 1 |
| 5 | Add hybrid rank fusion | feat | Fusión de los dos rankings | HU-004-01 | 3, 4 |
| 6 | Add reranker port and local adapter | feat | Puerto del reranker, adaptador local y adaptador falso, con el modelo registrado | HU-004-02 | 5 |
| 7 | Compare retrieval variants and accept ADR 0004 | docs | Comparación de las tres variantes y [ADR 0004](../adr/0004-hybrid-search-with-reranker.md) a «Aceptado» con los parámetros elegidos | HU-004-08 | 6 |
| 8 | Add cited answer use case | feat | Caso de uso que recupera, genera con fragmentos delimitados y valida la salida con el esquema | HU-004-04, HU-004-05 | 2, 7 |
| 9 | Add citation verification and abstention | feat | Comprobación de cada cita contra lo recuperado y abstención con el texto literal del artículo II | HU-004-04, HU-004-05 | 8 |
| 10 | Add question endpoint with notice and AI marking | feat | Esquema de la respuesta con aviso, tipo y marca de IA, y endpoint local | HU-004-06 | 9 |
| 11 | Limit verbatim text in answers | feat | Límite de texto literal por respuesta y test | HU-004-07 | 10 |
| 12 | Add answer metrics to the baseline | test | Ejecutar las métricas de respuesta y actualizar la línea base en un PR expreso | HU-004-08 | 11 |
| 13 | Document question answering commands | docs | Arranque y consulta en [COMMANDS.md](../COMMANDS.md) | HU-004-06 | 10 |
| 14 | Close phase F5 in roadmap | docs | Comprobar el criterio de salida de F5 y actualizar ROADMAP.md | Todas | 12, 13 y la issue 17 de 003 |

## Fuera de alcance

- Router y lista permitida de herramientas: 006, en F7.
- Detección de preguntas fuera de la finalidad, datos personales e inyección directa, y límites por petición: 007, en F8.
- Búsqueda en catálogos: 005, en F6.
- Interfaz de usuario: no hay ninguna prevista (decisión de #39).
- Traducción del aviso o del texto de abstención: exige su propia issue.
- Exponer la API fuera de local: 008, en F9 (SEC-001).
