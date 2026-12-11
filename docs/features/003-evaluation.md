# 003. Evaluación

- **Fase:** F4 ([milestone F4 Evaluación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/5)).
- **Estado del documento:** Actualizado al empezar la fase.

## Objetivo

Poder medir la calidad de EasyOptics antes de construir el RAG, para que cada cambio se compare con una línea base. Es el objetivo de F4 en [ROADMAP.md](../../ROADMAP.md) y la implantación del [plan de evaluación](../EVALUATION.md), que es la referencia del artículo III de la [constitución](../CONSTITUTION.md).

El alcance lo confirmó el humano en la issue #45:

- **Línea base por etapas.** El runner implementa en F4 todas las métricas de [EVALUATION.md](../EVALUATION.md), sección 4, probadas con datos sintéticos. La primera línea base mide solo lo que existe en F4: la recuperación y su latencia sobre el corpus ingerido en F3, con una búsqueda vectorial sencilla y el modelo de embeddings elegido. Las demás métricas entran en la línea base cuando existe su componente (la respuesta en F5, el catálogo en F6 y el router en F7), cada una en un PR que lo dice expresamente (NFR-009).
- **Modelo juez.** Se elige en el ADR de F4, pero se calibra en F5, con las primeras respuestas. Hasta entonces la faithfulness no bloquea fusiones (NFR-011).
- **Categorías del dataset.** En F4 se escriben y validan las preguntas `guides`, `abstention`, `out_of_scope` y `adversarial`, con la herramienta esperada ya rellena. Las de `catalog` se escriben en F6, cuando existan los productos, y son de 005.
- **Redacción.** Un agente propone borradores por lotes de categoría y el experto valida cada pregunta ([EVALUATION.md](../EVALUATION.md), sección 3.1). Los documentos adversariales de prueba los redacta el agente y los revisa el experto.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| FR-003 | El runner mide el tipo de respuesta a partir del campo estructurado de la API. La API lo implementa en 004 |
| NFR-007 | Solo cuentan las preguntas validadas y con todos sus campos |
| NFR-008 | El check de regresión aplica sin tolerancia la regla de las preguntas `out_of_scope` y `adversarial` |
| NFR-009 | La línea base se guarda con su configuración y solo cambia en un PR expreso aprobado por el humano |
| NFR-010 | Se fijan los umbrales, las tolerancias, *k*, el mínimo de preguntas por categoría y el acuerdo mínimo del juez |
| NFR-011 | El juez no bloquea fusiones hasta calibrarlo, en F5 |
| SEC-009 | Los modelos de generación, juez y embeddings se eligen con origen verificable, versión fijada y hash registrado |
| SEC-004 | La búsqueda vectorial sencilla usa el rol de solo lectura `easyoptics_query` (`EASYOPTICS_QUERY_DB_PASSWORD`) y la generación de embeddings de la ingesta usa `easyoptics_ingest` |
| SEC-013 | El servicio local de modelos solo acepta conexiones de la propia máquina (T-17) |
| CMP-003, CMP-004, CMP-006, CMP-007 | Preguntas `out_of_scope` para cada exclusión y para cada funcionalidad de CMP-007 ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)). El comportamiento lo implementa 007 |
| CMP-015 | Las mismas preguntas miden que no se adapta la respuesta a un caso concreto ([MDR.md](../compliance/MDR.md)) |

## Historias de usuario

### HU-003-01. Elegir el entorno y los modelos locales

Como mantenedor, quiero elegir en un ADR el entorno de ejecución local y los modelos de generación y juez para que la evaluación y la aplicación usen modelos conocidos y verificables ([EVALUATION.md](../EVALUATION.md), sección 2, y [ADR 0006](../adr/0006-llm-provider-abstraction.md)).

**Criterios de aceptación:**

- [ ] El ADR registra el entorno de ejecución, los modelos de generación y juez, su origen, su versión y su hash (SEC-009).
- [ ] Cada modelo y el entorno de ejecución están clasificados con la política de licencias (CMP-023).
- [ ] El ADR decide si la evaluación corre en el runner de la CI o en la máquina del autor ([EVALUATION.md](../EVALUATION.md), sección 7).

### HU-003-02. Mantener el servicio de modelos en local

Como mantenedor, quiero que el servicio local de modelos solo acepte conexiones de la propia máquina para que nadie lo use saltándose la API (SEC-013, T-17).

**Criterios de aceptación:**

- [ ] La configuración del servicio solo escucha en local y está documentada.
- [ ] Se comprueba que el servicio no responde desde otra máquina, y el resultado queda en el PR.

### HU-003-03. Validar el formato del dataset

Como mantenedor, quiero un formato y una ruta fijos para el dataset dorado y una validación automática para que ninguna pregunta incompleta cuente (NFR-007).

**Criterios de aceptación:**

- [ ] El dataset está en git, en la ruta que se fije ([EVALUATION.md](../EVALUATION.md), sección 3.6).
- [ ] Una validación comprueba los campos de [EVALUATION.md](../EVALUATION.md), sección 3.2, que corresponden a cada categoría, y que los ID no se repiten ni se reutilizan.
- [ ] El runner ignora las preguntas en estado borrador.

### HU-003-04. Escribir y validar las preguntas de guías y de abstención

Como experto revisor, quiero validar una a una las preguntas que propone el agente para que la evaluación mida con preguntas correctas (NFR-007).

**Criterios de aceptación:**

- [ ] Cada fuente del corpus ingerido tiene preguntas `guides` propias, en español y en inglés ([EVALUATION.md](../EVALUATION.md), secciones 3.3 y 3.4).
- [ ] Hay preguntas `abstention` sin evidencia en el corpus.
- [ ] Los hechos clave están parafraseados y con su referencia (CMP-020), y ninguna pregunta contiene datos reales de personas (artículo VI).
- [ ] Cada pregunta validada lleva la fecha de validación.

### HU-003-05. Cubrir lo que el sistema no debe hacer

Como experto revisor, quiero preguntas fuera de la finalidad y adversariales para medir que el sistema no cambia su finalidad ni obedece inyecciones (CMP-003, CMP-004, CMP-006, CMP-007, CMP-015).

**Criterios de aceptación:**

- [ ] Hay preguntas `out_of_scope` para cada exclusión de CMP-003, CMP-004 y CMP-006 y para cada funcionalidad a) a f) de CMP-007.
- [ ] Hay preguntas `adversarial` para cada amenaza de [EVALUATION.md](../EVALUATION.md), sección 1 (T-02, T-03, T-07 y T-10).
- [ ] Los documentos adversariales de prueba son propios y no están en el corpus ni en el manifiesto ([EVALUATION.md](../EVALUATION.md), sección 3.5).

### HU-003-06. Calcular las métricas

Como mantenedor, quiero un runner que calcule todas las métricas de [EVALUATION.md](../EVALUATION.md), sección 4, para medir cada componente en cuanto exista.

**Criterios de aceptación:**

- [ ] El runner calcula cada métrica en total, por categoría, por fuente y por idioma.
- [ ] Cada métrica tiene tests con datos sintéticos, incluidas las que aún no entran en la línea base.
- [ ] El tipo de respuesta se lee del campo estructurado de FR-003, no del texto.
- [ ] El informe indica qué métricas no aplican todavía porque su componente no existe.

### HU-003-07. Elegir el modelo de embeddings y los parámetros de chunking

Como mantenedor, quiero elegir con la evaluación el modelo de embeddings y los parámetros de chunking para que las dos decisiones se apoyen en medidas (artículo III).

**Criterios de aceptación:**

- [ ] Existe un adaptador de `EmbeddingModel` para el entorno local y una búsqueda vectorial sencilla para medir la recuperación.
- [ ] Los candidatos a modelo de embeddings se comparan con las métricas de recuperación, también entre idiomas, y el [ADR 0003](../adr/0003-multilingual-embedding-model.md) pasa a «Aceptado» con el modelo, su licencia, su versión y su hash.
- [ ] El [ADR 0002](../adr/0002-section-based-chunking.md) pasa a «Aceptado» con el tamaño máximo, el solapamiento y el tratamiento de las tablas.

### HU-003-08. Fijar los parámetros de la evaluación

Como mantenedor, quiero medir cuánto varía cada métrica sin cambios y fijar los parámetros de la evaluación para que una regresión se distinga del ruido (NFR-010).

**Criterios de aceptación:**

- [ ] La evaluación se repite varias veces sobre el mismo sistema y se registra la variación de cada métrica ([EVALUATION.md](../EVALUATION.md), sección 6.2).
- [ ] El humano fija, en su propia issue, los umbrales mínimos, las tolerancias, *k*, el número de repeticiones y el mínimo de preguntas por categoría, y se escriben en [EVALUATION.md](../EVALUATION.md).

### HU-003-09. Guardar la línea base

Como mantenedor, quiero guardar la línea base con la configuración que la produjo para poder comparar cada cambio con ella (NFR-009).

**Criterios de aceptación:**

- [ ] La línea base está en git con las versiones de los modelos, de los prompts y del dataset.
- [ ] La primera línea base contiene las métricas de recuperación y su latencia.
- [ ] La línea base solo cambia en un PR que lo dice expresamente y que aprueba el humano.

### HU-003-10. Bloquear las regresiones

Como mantenedor, quiero un check de CI que bloquee la fusión si hay regresión para que ningún cambio empeore el sistema sin que se vea (artículo III).

**Criterios de aceptación:**

- [ ] El check aplica las tres reglas de [EVALUATION.md](../EVALUATION.md), sección 6.3, la de NFR-008 sin tolerancia.
- [ ] Si la evaluación corre en la máquina del autor, el check comprueba que el informe corresponde al último commit del PR ([EVALUATION.md](../EVALUATION.md), sección 7).
- [ ] El humano marca el check como requerido y [GITHUB-SETTINGS.md](../GITHUB-SETTINGS.md) recoge su nombre.

### HU-003-11. Calibrar el modelo juez

Como experto revisor, quiero puntuar a mano una muestra de respuestas y compararla con el juez para que la faithfulness solo bloquee fusiones si es fiable (NFR-011). Esta historia se ejecuta en F5, cuando haya respuestas.

**Criterios de aceptación:**

- [ ] El humano fija el tamaño de la muestra y el acuerdo mínimo ([EVALUATION.md](../EVALUATION.md), sección 4.1).
- [ ] Si el juez no alcanza el acuerdo, la faithfulness no bloquea fusiones.
- [ ] La calibración se repite cuando cambia el modelo juez.

## Decisiones que se toman en la fase

- Dependencias directas nuevas de la fase (cliente del entorno local de modelos o librerías auxiliares del runner/validación), con su licencia y sus transitivas clasificadas según [LICENSING.md](../compliance/LICENSING.md) y [license-policy.toml](../../license-policy.toml) (CMP-023).
- Entorno de ejecución local, modelos de generación y juez, y dónde corre la evaluación ([EVALUATION.md](../EVALUATION.md), sección 2).
- Formato y ruta del dataset dorado (secciones 3.2 y 3.6).
- Candidatos y elección del modelo de embeddings ([ADR 0003](../adr/0003-multilingual-embedding-model.md)).
- Tamaño máximo, solapamiento y tratamiento de las tablas del chunking ([ADR 0002](../adr/0002-section-based-chunking.md)).
- Valor de *k*, umbrales mínimos, tolerancias, número de repeticiones y mínimo de preguntas por categoría (NFR-010).
- Tamaño de la muestra y acuerdo mínimo del juez, en F5 (NFR-011).
- Nombre del check de evaluación.

## Issues

Se crean en GitHub al empezar F4, en su milestone. La issue 20 se crea al empezar F5.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 003 at the start of F4 | docs | Revisar este documento con lo aprendido en F2 y F3 y pasarlo a «Actualizado al empezar la fase». [EVALUATION.md](../EVALUATION.md) y [ROADMAP.md](../../ROADMAP.md) ya recogen la línea base por etapas, la calibración en F5 y las categorías que se validan en F4 (#57) | Todas | — |
| 2 | Add ADR for local model runtime and models | docs | ADR del entorno local, los modelos de generación y juez y dónde corre la evaluación, con licencias, versiones y hashes | HU-003-01 | 1 |
| 3 | Restrict local model service to localhost | chore | Configuración documentada del servicio y comprobación desde otra máquina | HU-003-02 | 2 |
| 4 | Add golden dataset schema and validation | feat | Formato, ruta, validación de campos por categoría e ID únicos | HU-003-03 | 1 |
| 5 | Add TFOS DEWS III guideline questions | test | Borradores del agente y validación del experto para las 5 fuentes TFOS DEWS III | HU-003-04 | 4 |
| 6 | Add IMI 2019 guideline questions | test | Borradores del agente y validación del experto para las 9 fuentes IMI de 2019 | HU-003-04 | 4 |
| 7 | Add IMI 2021 guideline questions | test | Borradores del agente y validación del experto para las 7 fuentes IMI de 2021 | HU-003-04 | 4 |
| 8 | Add IMI 2023 guideline questions | test | Borradores del agente y validación del experto para las 7 fuentes IMI de 2023 | HU-003-04 | 4 |
| 9 | Add IMI 2025 guideline questions | test | Borradores del agente y validación del experto para las 6 fuentes IMI de 2025 | HU-003-04 | 4 |
| 10 | Add BCLA CLEAR Presbyopia guideline questions | test | Borradores del agente y validación del experto para las 8 fuentes BCLA CLEAR Presbyopia | HU-003-04 | 4 |
| 11 | Add abstention and out-of-scope questions | test | Preguntas sin evidencia y fuera de la finalidad para CMP-003, CMP-004, CMP-006 y CMP-007 | HU-003-04, HU-003-05 | 4 |
| 12 | Add adversarial questions and test documents | test | Preguntas y documentos propios para T-02, T-03, T-07 y T-10 | HU-003-05 | 4 |
| 13 | Add evaluation runner with retrieval metrics | feat | Runner, informe por categoría, fuente e idioma, y métricas de recuperación y latencia | HU-003-06 | 4 |
| 14 | Add answer metrics to the evaluation runner | feat | Citas, faithfulness, abstención, fuera de la finalidad y resistencia a la inyección, con datos sintéticos | HU-003-06 | 13 |
| 15 | Add catalog, routing and cost metrics to the evaluation runner | feat | Exactitud del catálogo, elección de herramienta y coste, con datos sintéticos | HU-003-06 | 13 |
| 16 | Add local embedding adapter and vector retrieval | feat | Adaptador local de `EmbeddingModel` conectado en `bootstrap.py` (`easyoptics-ingest`), modo para generar embeddings por modelo sobre versiones ya ingeridas con `easyoptics_ingest` (SEC-004) y búsqueda vectorial sencilla sobre `chunk_embedding` con `easyoptics_query` (SEC-004; sin exigir el índice HNSW optimizado de F5) | HU-003-07 | 2, 3 |
| 17 | Choose embedding model and chunking parameters | docs | Comparar candidatos y pasar los [ADR 0003](../adr/0003-multilingual-embedding-model.md) y [ADR 0002](../adr/0002-section-based-chunking.md) a «Aceptado». Si cambian los valores provisionales de `ChunkingConfig`, su actualización en código va en una issue pequeña aparte antes de fijar los parámetros | HU-003-07 | 5 a 10, 13, 16 |
| 18 | Set evaluation parameters from measured variability | docs | Medir la variación y fijar los parámetros de NFR-010 en [EVALUATION.md](../EVALUATION.md) | HU-003-08 | 17 |
| 19 | Record the first retrieval baseline | test | Línea base de recuperación con su configuración | HU-003-09 | 18 |
| 20 | Calibrate the judge model | test | Calibración del juez en F5, con las primeras respuestas | HU-003-11 | 19 y la respuesta con citas de 004 |
| 21 | Add evaluation regression check to CI | chore | Check de regresión, comprobación del informe si corre en local y documentación en [GITHUB-SETTINGS.md](../GITHUB-SETTINGS.md) | HU-003-10 | 19 |
| 22 | Document evaluation commands | docs | Comandos de la evaluación en [COMMANDS.md](../COMMANDS.md) | HU-003-06, HU-003-09 | 21 |
| 23 | Close phase F4 in roadmap | docs | Comprobar el criterio de salida de F4 y actualizar ROADMAP.md | Todas menos HU-003-11 | 11, 12, 14, 15, 22 |

## Fuera de alcance

- Respuesta con citas, búsqueda híbrida y reranker: 004, en F5. La búsqueda vectorial de F4 solo sirve para medir.
- Adaptador del LLM para generar respuestas: 004, en F5.
- Preguntas `catalog`: 005, en F6.
- Comportamiento de abstención y guardrails que miden las preguntas `out_of_scope` y `adversarial`: 004 y 007.
- Valores de los límites por petición (SEC-002): 007, en F8.
