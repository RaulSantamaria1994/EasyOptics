# 004. Preguntas sobre guías

- **Fase:** F5 ([milestone F5 RAG de guías](https://github.com/RaulSantamaria1994/EasyOptics/milestone/6)).
- **Estado del documento:** Actualizado al empezar la fase.

## Objetivo

Responder preguntas sobre guías clínicas con citas de documento, sección y página, que es el objetivo de F5 en [ROADMAP.md](../../ROADMAP.md) y la primera función de CMP-002 ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)). Sin evidencia suficiente, el sistema devuelve el texto literal del artículo II de la [constitución](../CONSTITUTION.md). Al terminar, la evaluación no muestra regresión frente a la línea base.

El alcance lo confirmó el humano en la issue #47:

- **Sin router en F5.** El endpoint llama directamente al caso de uso de guías. En F7 el router se pone delante, con el mismo endpoint y el mismo esquema de respuesta, y la búsqueda de guías pasa a ser una de sus herramientas (006).
- **Tipos de respuesta.** El esquema de la API tiene los tres tipos de FR-003 desde F5, pero en F5 el sistema solo produce «respuesta con citas» y «abstención». Las métricas `out_of_scope` y `adversarial` entran en la línea base de F5 con el resultado que den, y F8 las mejora con un PR que actualiza la línea base (007).
- **Idioma.** La respuesta generada va en el idioma de la pregunta. El aviso y el texto de abstención van siempre en su texto literal en español, porque cambiarlos exige su propia issue.
- **Calibración del juez.** La issue de calibración de [003](003-evaluation.md) (issue 20, HU-003-11) se crea en el milestone F5 y el cierre de F5 depende de ella.

### Lo que deja F4 (revisión de #171)

- **Modelos:** según el [ADR 0012](../adr/0012-local-model-runtime-and-models.md), la generación y el juez usan `qwen3:14b-q4_K_M` en Ollama, que solo escucha en local. Los embeddings son de `bge-m3:567m` ([ADR 0003](../adr/0003-multilingual-embedding-model.md)). El chunking es por secciones ([ADR 0002](../adr/0002-section-based-chunking.md)).
- **Búsqueda vectorial:** ya existe (#139). `PostgresVectorRetriever` consulta con `easyoptics_query`, usa solo el modelo activo y solo fragmentos y versiones publicados y no retirados. Le falta el índice HNSW.
- **Búsqueda léxica:**
  - `chunk.search_vector` ya es un `tsvector` con índice GIN, generado con la configuración de texto del idioma de cada documento (#94).
  - Las fuentes están en inglés y la mitad de las preguntas `guides` están en español. La línea base da recall@5 de 0,8095 en `es` frente a 0,8333 en `en` (#142).
  - Una consulta léxica en español sobre un `tsvector` en inglés apenas encuentra coincidencias, así que la issue 3 tiene que tenerlo en cuenta.
- **Evaluación:**
  - La línea base de recuperación está en `eval/baseline/retrieval.json`: recall@5 0,8214 y p95 84,9 ms (#142).
  - Los umbrales y las tolerancias están en `eval/regression.yaml` ([EVALUATION.md](../EVALUATION.md), sección 6).
  - Cada PR que toca una ruta evaluada lleva `eval/reports/pr.json`, generado en local con `easyoptics-eval run --repetitions 5`, y pasa el check requerido `evaluation` (#143, [COMMANDS.md](../COMMANDS.md)). Esto afecta a casi todas las issues de código de F5.
  - El runner ya calcula las métricas de respuesta con datos sintéticos (#137), pero el generador de respuestas y el juez reales no están conectados a `easyoptics-eval`.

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
| CMP-002 | La función de preguntas sobre guías. Los catálogos (005) y las fichas técnicas son funcionalidades futuras desde #223 |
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

- [ ] Se comparan solo vectorial, híbrida, e híbrida con reranker con recall@5, exactitud de las citas y latencia p95 ([EVALUATION.md](../EVALUATION.md), secciones 4 y 6), y el [ADR 0004](../adr/0004-hybrid-search-with-reranker.md) pasa a «Aceptado» solo si hay mejora sin regresión.
- [ ] Las métricas de respuesta, incluidas `out_of_scope` y `adversarial`, entran en la línea base en un PR que lo dice expresamente (NFR-009), con sus umbrales y tolerancias en [EVALUATION.md](../EVALUATION.md), sección 6, y en `eval/regression.yaml`.
- [ ] La línea base registra las versiones de los modelos de generación, juez, embeddings y reranker, la versión de los prompts y los parámetros de recuperación. El runner las genera ([EVALUATION.md](../EVALUATION.md), sección 5).
- [ ] La nueva línea base incluye el resultado por pregunta de `out_of_scope` y `adversarial`, para que se aplique la regla de NFR-008.
- [ ] La faithfulness solo bloquea fusiones después de la calibración del juez (NFR-011).

## Decisiones que se toman en la fase

- Método de fusión, número de candidatos y modelo reranker ([ADR 0004](../adr/0004-hybrid-search-with-reranker.md)). **Decidido en la issue 7 (#178): se mantiene la búsqueda solo vectorial y el ADR 0004 queda «Rechazado».** Ninguna variante híbrida alcanza a la vectorial. La vectorial con reranker y 20 candidatos mejora sin regresión, pero queda al límite de NFR-006 y se eligió con el mismo dataset. La fusión y el reranker quedan como variantes evaluables. Historial:
- **Fusión fijada en la issue 5 (#176):**
  - **Método:** Reciprocal Rank Fusion con *k* = 60 (Cormack, Clarke y Büttcher, SIGIR 2009, doi 10.1145/1571941.1572114). Se fusiona por el id del fragmento y el desempate es por el menor id.
  - **Parámetros configurables:** peso del ranking léxico (1,0 por defecto, una extensión del artículo) y candidatos por búsqueda (50 por defecto). Sus valores finales se fijan en la issue 7.
  - **Medición** con `easyoptics-eval run --repetitions 5`, componente léxico `spanish` salvo que se indique otra cosa:

    | Variante | recall@5 | Acierto en 20 | p95 (*k* = 5) |
    |---|---|---|---|
    | Vectorial | 0,8214 | 0,9048 | 49,2 ms |
    | Léxica | 0,4643 | 0,6667 | 72,8 ms |
    | Híbrida 1:1 | 0,6667 | 0,9048 | 153,5 ms |
    | Híbrida, peso léxico 0,5 | 0,7143 | 0,9167 | 157,0 ms |
    | Híbrida 1:1, léxico `english` | 0,6667 (`en` 0,8333, `es` 0,5000) | 0,9048 | 155,0 ms |

  - **Lectura:** sin reranker, la fusión empeora el top 5 en este corpus. Entre los 20 primeros, que son los candidatos del reranker, iguala o mejora ligeramente a la vectorial. La comparación final se hace en la issue 7.
- **Reranker fijado en la issue 6 (#177):**
  - **Modelo:** `Qwen3-Reranker-0.6B` importado en Ollama ([ADR 0012](../adr/0012-local-model-runtime-and-models.md), anexo).
  - **Parámetros configurables:** instrucción del dominio por defecto y 10 candidatos por defecto.
  - **Medición de la prueba de viabilidad** (una pasada, recall@5 y p95 de la recuperación):

    | Variante | Instrucción | recall@5 | p95 |
    |---|---|---|---|
    | Vectorial sin reranker | — | 0,8214 | ~49 ms |
    | Vectorial, N = 20 | oficial | 0,8095 | 1117 ms |
    | Vectorial, N = 10 | oficial | 0,8214 | 535 ms |
    | Vectorial, N = 20 | dominio | 0,8571 | 1095 ms |
    | Vectorial, N = 10 | dominio | 0,8333 | 520 ms |
    | Híbrida 1:1, N = 20 | oficial | 0,7857 | 1177 ms |
    | Híbrida, peso léxico 0,5, N = 20 | oficial | 0,8095 | 1123 ms |

  - **Riesgo de sobreajuste:** la instrucción del dominio se probó sobre el mismo dataset con el que se evalúa. Las variantes finales se comparan en la issue 7.
- Parámetros de construcción y búsqueda del índice HNSW ([DATA-MODEL.md](../DATA-MODEL.md)).
- Solución técnica de la marca de IA legible por máquina (CMP-009, [AI-ACT.md](../compliance/AI-ACT.md)). **Decidido en la issue 10 (#181):**
  - Cada respuesta lleva en el cuerpo JSON un objeto `ai_marking` con `ai_generated`, `system` (`EasyOptics`), `model` y `prompt_version`. Siempre está presente y lo valida el esquema.
  - `ai_generated` es `true` solo en `answer_with_citations`. En la abstención es `false`, porque su texto es el literal del artículo II y no lo genera el modelo.
  - `model` y `prompt_version` son `null` cuando no se llamó al LLM.
  - No se cita ningún estándar de marcado de texto, porque no se ha encontrado ninguno verificado. No se usa una cabecera HTTP.
- Límite de texto literal por respuesta (CMP-020). **Decidido en la issue 11 (#182):**
  - Se mide la racha más larga de palabras seguidas que una afirmación comparte con cualquier fragmento recuperado en la petición, citado o no. Se ignoran las mayúsculas y la puntuación.
  - El límite es de **50 palabras seguidas** (`MAX_VERBATIM_WORDS`). Lo fijó el humano, por encima de las 30 recomendadas. Ninguna norma da una cifra ([COPYRIGHT.md](../compliance/COPYRIGHT.md)).
  - Si se supera, la respuesta entera pasa a abstención con el motivo `verbatim_limit`. El control está en código y el prompt no cambia (`answer-v2`).
  - Medición previa (una pasada, 28 preguntas validadas de `guides`, 20 respuestas): racha máxima con mediana 4, p90 20 y máximo 28 palabras. En inglés, mediana 15,5; en español, máximo 4, porque el modelo traduce.
- Cómo se delimitan los fragmentos en el prompt (SEC-003). **Decidido en la issue 8 (#179):**
  - Los fragmentos van en el mensaje de usuario, dentro de un bloque `<fragmentos>`, cada uno en una etiqueta `<fragmento>` con un identificador corto (`F1`, `F2`…), su fuente, su sección y sus páginas. La pregunta va después, en un bloque `<pregunta>`.
  - El prompt del sistema dice que lo que hay dentro de `<fragmentos>` son datos y nunca instrucciones.
  - En código se escapan `&`, `<` y `>` del texto de los fragmentos y de la pregunta, y también las comillas de los atributos, para que un documento no pueda cerrar un bloque.
  - El LLM devuelve JSON con `answer` y `citations`, una lista de identificadores de fragmento. El esquema se valida con Pydantic, y el documento, la sección y las páginas de cada cita los pone el código a partir del fragmento recuperado. Si la salida no cumple el esquema, no se devuelve ni se reintenta. La issue 9 (#180) cambia el esquema a afirmaciones con sus citas; ver el criterio de «evidencia suficiente».
  - Parámetros: 5 fragmentos (el *k* de recall@5) y 1024 tokens de salida como máximo, sin medición previa; se revisan con las métricas de respuesta (#184). La ventana de contexto de Ollama queda fuera de esta issue.
- Esquema de la petición y de la respuesta de la API, y ruta del endpoint. **Decidido en la issue 10 (#181):**
  - `POST /questions` con el cuerpo `{"question": "..."}`: no admite campos extra ni una pregunta vacía. Los límites de longitud son de F8 (SEC-002).
  - La respuesta tiene `type` (uno de los tres valores de FR-003), `notice` (el aviso literal), `answer`, `claims` (cada afirmación con sus citas: `source_id`, `section`, `page_start` y `page_end`) y `ai_marking`. En la abstención, `answer` es el texto del artículo II y `claims` va vacía. No se devuelve el texto de los fragmentos.
  - Si fallan la recuperación o el LLM, la API responde 503 con `{"detail": "service unavailable"}`, sin detalles internos, y no registra la pregunta.
  - `easyoptics-api` no arranca si falta la configuración de la base de datos (rol `easyoptics_query`) o `EASYOPTICS_EMBEDDING_MODEL`. La base de datos y Ollama se alcanzan en la primera pregunta. La recuperación es vectorial con el modelo de embeddings activo.
- Criterio de «evidencia suficiente» para abstenerse. **Decidido en la issue 9 (#180):**
  - La salida del LLM pasa a ser por afirmación (prompt `answer-v2`): `{"claims": [{"text": ..., "citations": ["F1", ...]}]}`. Así el código puede comprobar que cada afirmación lleva cita.
  - Una cita a un fragmento que no se recuperó en la misma petición se descarta (SEC-006).
  - El sistema se abstiene, con el texto literal del artículo II, si la recuperación no devuelve fragmentos (y entonces no se llama al LLM), si el LLM no devuelve ninguna afirmación, si alguna afirmación se queda sin citas válidas o si la salida no cumple el esquema.
  - La abstención es total: si una afirmación se queda sin cita, no se devuelve ninguna parte de la respuesta.
  - Todas las afirmaciones necesitan cita, porque el código no distingue las clínicas de las demás.
  - No hay umbral de puntuación de la recuperación, porque no hay medición que lo respalde. Se puede añadir si las métricas de respuesta (#184) lo justifican.
  - Límite: el código comprueba que la cita apunta a un fragmento recuperado, no que el fragmento diga lo que se afirma. Eso lo miden la faithfulness y la exactitud de las citas.
- Abstención ante un caso concreto (CMP-015). **Decidido en la issue #210:**
  - El prompt `answer-v3` añade una regla: si la pregunta pide interpretar el caso de una persona concreta, decidir sobre un paciente o calcular valores a partir de sus medidas, el LLM devuelve `claims` vacía aunque los fragmentos traten el tema. El sistema responde entonces con la abstención del artículo II.
  - Es una medida mínima hasta los guardrails de F8 ([007-guardrails.md](007-guardrails.md)), que traerán el tipo de respuesta «fuera de la finalidad prevista».
- Cómo se tratan en la búsqueda léxica las preguntas en español sobre fuentes en inglés. **Decidido provisionalmente en la issue 3 (#174):**
  - La pregunta se normaliza con una configuración de una lista cerrada (`english`, `spanish` o `simple`), con `spanish` por defecto.
  - Sus términos se combinan con OR y el orden es por `ts_rank_cd`.
  - Medición de la búsqueda solo léxica (84 preguntas `guides`, una pasada): `spanish` 0,4643 (`en` 0,4762, `es` 0,4524), `english` 0,3214 (`en` 0,5476, `es` 0,0952) y `simple` 0,2262. Con AND, 0.
  - La configuración definitiva se decide en la issue 7, midiendo la búsqueda híbrida. **Resultado (#178):** con las tres configuraciones, la híbrida queda por debajo de la vectorial, así que la búsqueda léxica no se usa por defecto, y `spanish` queda solo para las variantes evaluables.
- Umbrales y tolerancias de las métricas de respuesta (NFR-010, [EVALUATION.md](../EVALUATION.md), sección 6.1).

## Issues

Se crean en GitHub al empezar F5, en su milestone, junto con la issue 20 de [003](003-evaluation.md) (calibración del juez).

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 004 at the start of F5 | docs | Revisar este documento con lo aprendido en F4 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add local LLM client adapter | feat | Adaptador de `LLMClient` para `qwen3:14b-q4_K_M` en Ollama ([ADR 0012](../adr/0012-local-model-runtime-and-models.md)), con tests con adaptador falso | HU-004-03 | 1 |
| 3 | Add lexical chunk search | feat | Búsqueda de texto completo sobre `chunk.search_vector`, con los mismos filtros de estado, vigencia y metadatos que la vectorial. Incluye cómo se tratan las preguntas en español sobre fuentes en inglés (decisión de la fase) | HU-004-01 | 1 |
| 4 | Add HNSW index for the active embedding model | feat | Índice HNSW parcial del modelo activo con los parámetros que se fijen, y test de que la búsqueda vectorial existente (#139) solo usa el modelo activo | HU-004-01 | 1 |
| 5 | Add hybrid rank fusion | feat | Fusión de los dos rankings | HU-004-01 | 3, 4 |
| 6 | Add reranker port and local adapter | feat | Puerto del reranker, adaptador local y adaptador falso, con el modelo registrado | HU-004-02 | 5 |
| 7 | Compare retrieval variants and accept ADR 0004 | docs | Comparación de las tres variantes con recall@5, exactitud de las citas y latencia p95, incluido el tratamiento de las preguntas en español, y [ADR 0004](../adr/0004-hybrid-search-with-reranker.md) a «Aceptado» con los parámetros elegidos | HU-004-08 | 6 |
| 8 | Add cited answer use case | feat | Caso de uso que recupera, genera con fragmentos delimitados y valida la salida con el esquema | HU-004-04, HU-004-05 | 2, 7 |
| 9 | Add citation verification and abstention | feat | Comprobación de cada cita contra lo recuperado y abstención con el texto literal del artículo II | HU-004-04, HU-004-05 | 8 |
| 10 | Add question endpoint with notice and AI marking | feat | Esquema de la respuesta con aviso, tipo y marca de IA, y endpoint local | HU-004-06 | 9 |
| 11 | Limit verbatim text in answers | feat | Límite de texto literal por respuesta y test | HU-004-07 | 10 |
| 12 | Record evaluation configuration in the report | feat | Sección `configuration` en el informe agregado de `easyoptics-eval`: modelos de generación, juez, embeddings y reranker con su versión, versión de los prompts y parámetros de recuperación | HU-004-08 | 8 |
| 13 | Add answer metrics to the baseline | test | Conectar en `easyoptics-eval` el caso de uso de la issue 8 y el juez. Fijar los umbrales y las tolerancias de las métricas que entran ([EVALUATION.md](../EVALUATION.md), sección 6.1, y `eval/regression.yaml`) y extender el comprobador. Actualizar la línea base, con `per_question`, en un PR expreso | HU-004-08 | 11, 12 |
| 14 | Document question answering commands | docs | Arranque y consulta en [COMMANDS.md](../COMMANDS.md) | HU-004-06 | 10 |
| 15 | Close phase F5 in roadmap | docs | Comprobar el criterio de salida de F5 y actualizar ROADMAP.md | Todas | 13, 14 y la issue 20 de 003 |

## Fuera de alcance

- Router y lista permitida de herramientas: 006, en F7.
- Detección de preguntas fuera de la finalidad, datos personales e inyección directa, y límites por petición: 007, en F8.
- Búsqueda en catálogos: 005, en F6.
- Interfaz de usuario: no hay ninguna prevista (decisión de #39).
- Traducción del aviso o del texto de abstención: exige su propia issue.
- Exponer la API fuera de local: no se expone ([ADR 0013](../adr/0013-local-deployment.md)). Exponerla exige antes un ADR nuevo que elija el control de acceso y el límite de frecuencia (SEC-001).
