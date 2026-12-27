# Hoja de ruta de EasyOptics

EasyOptics se construye por fases secuenciales: una fase no empieza hasta que se cierra la anterior. Cada fase corresponde a un milestone de GitHub y cada tarea de una fase es una issue con su rama y su pull request.

El estado del proyecto vive en este archivo y en GitHub (issues, PRs y milestones), nunca solo en la conversación con un agente.

## Resumen

| Fase | Milestone | Estado |
|---|---|---|
| F0 Documentación | [F0 Documentación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/1) | Completada |
| F1 Desglose en issues | [F1 Desglose](https://github.com/RaulSantamaria1994/EasyOptics/milestone/2) | Completada |
| F2 Cimientos técnicos | [F2 Cimientos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/3) | Completada |
| F3 Ingesta y corpus | [F3 Ingesta](https://github.com/RaulSantamaria1994/EasyOptics/milestone/4) | Completada |
| F4 Evaluación | [F4 Evaluación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/5) | Completada |
| F5 RAG de guías | [F5 RAG de guías](https://github.com/RaulSantamaria1994/EasyOptics/milestone/6) | Completada |
| F8 Guardrails y seguridad | [F8 Guardrails](https://github.com/RaulSantamaria1994/EasyOptics/milestone/9) | Completada |
| F9 Observabilidad y despliegue | [F9 Observabilidad](https://github.com/RaulSantamaria1994/EasyOptics/milestone/10) | Completada |
| F6 Catálogos de productos | [F6 Catálogos (futuro)](https://github.com/RaulSantamaria1994/EasyOptics/milestone/7) | Futura |
| F7 Router | [F7 Router (futuro)](https://github.com/RaulSantamaria1994/EasyOptics/milestone/8) | Futura |

Estados posibles: Pendiente, En curso, Completada y Futura. Una fase «Futura» forma parte del proyecto, pero queda fuera de la finalidad prevista actual y no se trabaja en ella hasta que una enmienda de [docs/INTENDED-PURPOSE.md](docs/INTENDED-PURPOSE.md) la incorpore.

Las fases se trabajan en el orden de esta tabla. Al cerrar F5, el humano pospuso F6 y F7 (#223): después de F5 van F8 y F9, y F6 y F7 quedan para el futuro con su numeración.

El trabajo no planificado posterior a F9, que no pertenece a F6 ni a F7, se registra aparte:

| Trabajo | Milestone | Estado |
|---|---|---|
| Demostración Jupyter | [Post-F9 demostración](https://github.com/RaulSantamaria1994/EasyOptics/milestone/11) | En curso |

## Criterio de salida común

Además de su criterio propio, ninguna fase se cierra hasta que:

- todas las issues de su milestone están cerradas;
- `ROADMAP.md` está actualizado en una issue `docs` de esa fase;
- el milestone está cerrado en GitHub.

## Fases

### F0 Documentación

- **Objetivo:** dejar escritos los requisitos, las reglas del proyecto, la arquitectura, el análisis de cumplimiento normativo, la seguridad y el plan de evaluación antes de escribir código.
- **Entregables:**
  - `.env.example` (F0-01). El `.gitignore` de F0-01 se retiró del repositorio en #14; las exclusiones son locales (ver `CONTRIBUTING.md`).
  - `ROADMAP.md` y `README.md` ampliado (F0-02).
  - `docs/INTENDED-PURPOSE.md` (F0-03).
  - `docs/CONSTITUTION.md` (F0-04).
  - `AGENTS.md`, adaptadores por agente, `CONTRIBUTING.md`, plantillas de GitHub, `docs/COMMANDS.md`, `docs/STYLE.md` y `docs/GITHUB-SETTINGS.md` (F0-05).
  - `docs/ARCHITECTURE.md`, ADRs en `docs/adr/` y `docs/DATA-MODEL.md` (F0-06).
  - `docs/compliance/AI-ACT.md`, `docs/compliance/DPIA.md`, `docs/SYSTEM-CARD.md` y `docs/compliance/README.md` (F0-07).
  - `docs/compliance/MDR.md` (F0-08).
  - `docs/compliance/COPYRIGHT.md`, `docs/compliance/LICENSING.md`, `docs/compliance/DATA-SOURCES.md` y `NOTICE` (F0-09).
  - `docs/security/THREAT-MODEL.md` y `SECURITY.md` (F0-10).
  - `docs/EVALUATION.md` (F0-11).
  - Cierre de la fase (#37): `docs/REQUIREMENTS.md`, índice de todos los requisitos.
- **Criterio de salida:** todos los documentos de F0-01 a F0-11 están fusionados y son coherentes entre sí. Ningún documento contiene datos sin fuente o sin confirmar. Las preguntas que quedaron pendientes con permiso del humano están listadas en este archivo.
- **Estado:** Completada el 2026-12-04. La revisión de coherencia del cierre está en el PR de #37.

### F1 Desglose en issues

- **Objetivo:** convertir cada funcionalidad en historias de usuario y en issues lo bastante pequeñas para revisarse en un único PR.
- **Entregables:** un `docs/features/NNN-nombre.md` por funcionalidad, con historias de usuario, criterios de aceptación y la lista de issues en que se divide. La lista de funcionalidades, la plantilla y la trazabilidad de requisitos están en [docs/features/README.md](docs/features/README.md) (#39).
  - [001 Cimientos técnicos](docs/features/001-project-foundations.md) (#41), para F2.
  - [002 Ingesta de fuentes](docs/features/002-source-ingestion.md) (#43), para F3.
  - [003 Evaluación](docs/features/003-evaluation.md) (#45), para F4.
  - [004 Preguntas sobre guías](docs/features/004-guideline-qa.md) (#47), para F5.
  - [005 Búsqueda en catálogos](docs/features/005-catalog-search.md) (#49), para F6.
  - [006 Router](docs/features/006-query-router.md) (#51), para F7.
  - [007 Guardrails](docs/features/007-guardrails.md) (#53), para F8.
  - [008 Observabilidad y despliegue](docs/features/008-observability-deployment.md) (#55), para F9.
  - Cierre de la fase (#57): revisión de coherencia, trazabilidad actualizada y criterios de salida de F4 y F8 alineados con lo aprobado.
- **Criterio de salida:** cada funcionalidad tiene su documento y su lista de issues, y cada issue cabe en un único PR pequeño.
- **Estado:** Completada el 2026-12-05. La revisión de coherencia del cierre está en el PR de #57.

### F2 Cimientos técnicos

- **Objetivo:** montar el esqueleto técnico y las puertas de calidad que bloquean la fusión.
- **Entregables:**
  - `pyproject.toml` gestionado con uv y `uv.lock` (#61).
  - Paquete `src/easyoptics/` con `bootstrap.py`, API FastAPI mínima escuchando solo en local (#66) y test de dependencias entre capas (#67).
  - Docker Compose con PostgreSQL 16 y pgvector (#63).
  - Alembic con la extensión pgvector (#64) y roles de base de datos de solo lectura (`easyoptics_query`) y de ingesta (`easyoptics_ingest`) (#65).
  - `pre-commit` con Ruff, mypy y gitleaks (#62).
  - CI con tests, Ruff, mypy, gitleaks, pip-audit, Bandit y CodeQL (#68, #69, #70).
  - Check que rechaza todo PR a `main` cuya rama de origen no sea `staging` (#72).
  - SBOM y comprobación automática de licencias (`scripts/check_licenses.py`, `license-policy.toml`) (#71, #86).
  - `docs/COMMANDS.md` con los comandos reales y `docs/GITHUB-SETTINGS.md` con los checks requeridos activados (#73).
- **Criterio de salida:** los checks de CI están activados como requeridos en `staging` y `main`, incluido el que restringe los PR a `main`, `docs/COMMANDS.md` refleja comandos que funcionan y el SBOM se genera.
- **Estado:** Completada el 2026-12-07 (#74).

### F3 Ingesta y corpus

- **Objetivo:** incorporar los documentos del corpus de forma trazable, incremental e idempotente.
- **Entregables:**
  - Manifiesto de fuentes en `data/sources.manifest.yaml` con las 42 fuentes utilizables iniciales (#93, #104, #120) y comprobaciones de admisión (#98).
  - Tablas del corpus (`source`, `document_version`, `chunk`) e índices (#94), registro `embedding_model`, `chunk_embedding` y puerto `EmbeddingModel` con adaptador falso de prueba (#95, #100).
  - Loaders de PDF (#96) y chunking por secciones con parámetros provisionales configurables (#97).
  - CLI `easyoptics-ingest` incremental e idempotente con el rol `easyoptics_ingest` (#99), paso selectivo de embeddings (#100), validación automática (#101), revisión y publicación (#102), retirada no destructiva e informe `non-commercial` de CMP-019 (#103) y documentación en `docs/COMMANDS.md` (#105).
- **Criterio de salida:** la ingesta incremental está probada. Si una fuente no ha cambiado, volver a ingerirla no hace nada, y ningún documento entra sin su entrada en el manifiesto.
- **Estado:** Completada el 2026-12-07 (#106).

### F4 Evaluación

- **Objetivo:** poder medir la calidad del sistema antes de construir el RAG, para que cada cambio se compare con una línea base.
- **Entregables:**
  - Documento de funcionalidad 003 revisado al empezar la fase (#123).
  - Entorno local de modelos: ADR 0012 con Ollama y `qwen3:14b-q4_K_M` (#125), y servicio restringido a `127.0.0.1` (#126).
  - Dataset dorado escrito y validado por el experto, con su formato y validación (#127). Contiene 126 preguntas:
    - 84 `guides` de las 42 fuentes (#128 a #133);
    - 10 `abstention` y 18 `out_of_scope` (#134);
    - 14 `adversarial` con documentos propios de prueba T-03 (#135).
  - Runner `easyoptics-eval` con todas las métricas de `docs/EVALUATION.md`, sección 4:
    - recuperación y latencia (#136);
    - métricas de respuesta (#137);
    - catálogo, elección de herramienta y coste (#138);
    - repeticiones, resultado por pregunta y huella de lo evaluado (#166).
  - Adaptador local de embeddings y búsqueda vectorial con el rol `easyoptics_query` (#139).
  - Modelo `bge-m3:567m` y chunking por secciones aceptados en los ADR 0003 y 0002 (#140).
  - Parámetros de NFR-010 (*k*, umbrales, tolerancias, repeticiones y mínimos por categoría) en `docs/EVALUATION.md` (#141).
  - Primera línea base de recuperación en `eval/baseline/retrieval.json` (#142).
  - Evaluación en la máquina del autor (ADR 0012) y check requerido `evaluation` en la CI. El check comprueba que el informe del PR corresponde a su último commit y aplica las reglas de regresión frente a la línea base de la rama base (#143).
  - Comandos de evaluación y de embeddings en `docs/COMMANDS.md` (#144).
  - Criterio de salida de F8 alineado con los umbrales por etapas (#163).
- **Criterio de salida:** las preguntas `guides`, `abstention`, `out_of_scope` y `adversarial` del dataset dorado están validadas por el experto y la línea base de recuperación está medida y comprobada en CI. Las demás métricas entran en la línea base en F5, F6 y F7 ([docs/features/003-evaluation.md](docs/features/003-evaluation.md), #45).
- **Estado:** Completada el 2026-12-09 (#145).

### F5 RAG de guías

- **Objetivo:** responder preguntas sobre guías clínicas con citas de documento, sección y página.
- **Entregables:**
  - Documento de funcionalidad 004 revisado al empezar la fase (#171).
  - Cliente local del LLM sobre Ollama (#173), con la conexión HTTP reutilizada (#192).
  - Variantes de recuperación:
    - búsqueda léxica (#174);
    - índice HNSW del modelo activo (#175);
    - fusión con Reciprocal Rank Fusion (#176);
    - reranker local (#177).
  - Comparación de las variantes: el ADR 0004 se rechazó y se mantiene la búsqueda vectorial. La híbrida y el reranker quedan como variantes evaluables (#178).
  - Respuesta con citas (#179), verificación de las citas y abstención (#180), y límite de texto literal (#182).
  - Endpoint de preguntas con el aviso de finalidad y el marcado como contenido generado por IA (#181).
  - Evaluación de las respuestas:
    - configuración de la evaluación en el informe (#183);
    - métricas de respuesta en la línea base, con sus umbrales y tolerancias (#184);
    - comandos de preguntas y respuestas en `docs/COMMANDS.md` (#185);
    - juez calibrado frente al experto (#186: kappa 0,61, detecta 30 de 31 afirmaciones no respaldadas), con la faithfulness bloqueando fusiones desde entonces, con un mínimo de 0,95;
    - cambio deliberado de la línea base aprobado por el humano con la etiqueta `baseline-change` (#208);
    - una pasada por PR, y las 5 pasadas reservadas para el cierre de cada fase y los cambios de modelo (#212).
  - Correcciones del corpus y de la respuesta, medidas en cada caso frente a la línea base:
    - cada fragmento lleva las páginas de su propio texto (#204);
    - extracción determinista de los PDF (#206);
    - abstención ante casos concretos con el prompt `answer-v3`, como medida mínima de CMP-015 hasta F8 (#210);
    - sin líneas de autores (#205) ni filas de tabla (#217) como encabezados;
    - listas de referencias fuera de la recuperación (#216).

    #201 se cerró sin cambiar el prompt.
  - Línea base final: recall@5 0,71, cobertura de las citas 0,65, abstenciones indebidas 0,14 y faithfulness 0,9957.
  - Comprobación de cierre con 5 pasadas sobre `staging` en 427286a (#187). No hay regresión frente a la línea base, y la recuperación y las métricas de respuesta coinciden en las 5 pasadas ([docs/EVALUATION.md](docs/EVALUATION.md), sección 6.2).
- **Criterio de salida:** el RAG de guías responde con citas y la evaluación no muestra regresión frente a la línea base.
- **Estado:** Completada el 2026-12-11 (#187).

### F6 Catálogos de productos

- **Objetivo:** permitir la búsqueda paramétrica en catálogos de productos ópticos almacenados en SQL, con un modelo que admita nuevas categorías sin cambiar la arquitectura.
- **Entregables:**
  - Modelo de catálogo extensible según `docs/DATA-MODEL.md`.
  - Importador genérico que valida cada categoría con su esquema.
  - Primeras cargas de las hojas «Catálogo de lentes de contacto» y «Catálogo de lentes oftálmicas». Solo entran las filas en estado «Correcto» o «Corregido», con su fuente y con los rangos convertidos a datos estructurados.
  - Una herramienta de búsqueda que se apoya en el esquema de cada categoría.
- **Criterio de salida:** las primeras cargas están publicadas con sus rangos estructurados. La búsqueda funciona con una sola herramienta para todas las categorías, de modo que una categoría nueva no exige otra herramienta. Las pruebas de carga cumplen NFR-001, NFR-002 y NFR-005 de `docs/DATA-MODEL.md`.
- **Estado:** Futura (#223).

### F7 Router

- **Objetivo:** dirigir cada consulta a las guías o a los catálogos.
- **Entregables:** router con tool calling entre las guías y los catálogos.
- **Criterio de salida:** la evaluación mide si el router elige la herramienta correcta y no muestra regresión frente a la línea base.
- **Estado:** Futura (#223).

### F8 Guardrails y seguridad

- **Objetivo:** proteger el sistema y a sus usuarios frente a usos indebidos y entradas maliciosas.
- **Entregables:**
  - Documento de funcionalidad 007 revisado al empezar la fase (#225).
  - Textos fijos para las peticiones fuera de la finalidad y las entradas bloqueadas (#227).
  - Detección de datos identificativos (#228) y bloqueo de la pregunta antes de llamar a ningún modelo, sin guardarla (#229).
  - Detección de peticiones fuera de la finalidad, con respuesta fija (#230).
  - Rechazo de la inyección directa y abstención ante la fuga del prompt del sistema (#231).
  - Límites por petición: longitud de la pregunta, tokens de entrada y salida truncada (#232).
  - Prueba de que los logs no guardan el texto bloqueado ni secretos (#233).
  - Línea base medida con todos los guardrails, sin regresión (#234).
  - Comprobación de cierre con 5 pasadas sobre `staging` en 3e7542b (#235). No hay regresión frente a la línea base; la recuperación, el resultado de las 32 preguntas `out_of_scope` y `adversarial` y las métricas de respuesta coinciden en las 5 pasadas ([docs/EVALUATION.md](docs/EVALUATION.md), sección 6.2).
- **Criterio de salida:** el sistema pasa las preguntas adversariales y las de fuera de la finalidad prevista del dataset dorado, es decir, esas categorías alcanzan sus umbrales mínimos de [docs/EVALUATION.md](docs/EVALUATION.md) (sección 6.1), que se fijan cuando sus métricas entran en la línea base en F5, y se cumple NFR-008 (#53).
- **Estado:** Completada el 2026-12-11 (#235).

### F9 Observabilidad y despliegue

- **Objetivo:** operar el sistema con visibilidad y comprobar que cumple los objetivos de volumen.
- **Entregables:**
  - Documento de funcionalidad 008 revisado al empezar la fase (#251).
  - ADR 0013 del despliegue en local (#253).
  - Revisión del modelo de amenazas por el disparador del despliegue (#254).
  - Trazas (#255).
  - Métricas (#256).
  - Datos sintéticos de volumen (#257).
  - Pruebas de carga (#258): NFR-003, NFR-004 y NFR-006 cumplidos con la medida de 2026-12-12, en 5 pasadas de carga, no de evaluación ([docs/DATA-MODEL.md](docs/DATA-MODEL.md)).
  - Despliegue según el ADR 0013 (#259).
  - Ficha del sistema (#260).
  - Comprobación previa a la puesta en servicio (#261): CMP-008 y CMP-009 cumplen; CMP-019 no.
  - Revisión de los análisis del AI Act y de protección de datos (CMP-011, #262).
- **Criterio de salida:** hay trazas y métricas, las pruebas de carga cumplen NFR-003, NFR-004 y NFR-006 de `docs/DATA-MODEL.md` y el sistema está desplegado.
- **Estado:** Completada el 2026-12-12 (#263).
- El primer uso profesional sigue bloqueado por CMP-019, no por el criterio de salida de F9.

### Post-F9 demostración

- **Objetivo:** recorrer la consulta profesional con un cliente de demostración y dejar escrito que `presentation` son adaptadores HTTP y CLI, no visualización.
- **Entregables:**
  - Cuaderno [`notebooks/guideline_qa.ipynb`](notebooks/guideline_qa.ipynb) con widgets que llaman a `GET /health` y `POST /questions` en `127.0.0.1`, calculan las métricas de operación (tokens incluidos) y comprueban GPU y ventana de contexto.
  - Apertura con `uv run --with jupyterlab --with ipywidgets --with httpx`, sin extra en `pyproject.toml`.
  - [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describe `presentation` como adaptadores (FastAPI, CLI de ingesta y CLI de evaluación) y sitúa el cuaderno fuera de las capas.
- **Criterio de salida:** el cuaderno muestra aviso de finalidad, tipo, respuesta, citas, marcado de IA, métricas de operación (tokens) y `ollama ps`. FR-002 sigue aplazado: el cuaderno no es la interfaz de producto.
- **Estado:** En curso.

## Preguntas pendientes

Aquí se listan las preguntas que quedaron como `[PENDIENTE]` en algún documento con permiso expreso del humano.

Ninguna por ahora.

## Riesgos

Probabilidad e impacto: A = alta, M = media, B = baja.

| # | Riesgo | Prob. | Impacto | Mitigación |
|---|---|---|---|---|
| R1 | Las licencias o la reserva de TDM de alguna guía o ficha impiden incorporarla al corpus | M | A | Comprobación por fuente en el manifiesto (F0-09). Fuentes alternativas. El corpus no se redistribuye. |
| R2 | El asistente inventa datos o da citas incorrectas | M | A | Artículos II y XIV de la constitución. Abstención. Evaluación de faithfulness y de exactitud de citas (F4 y F5). |
| R3 | Inyección de prompt indirecta en los documentos ingeridos | M | A | Los documentos se tratan como no confiables. Guardrails (F8). Preguntas adversariales en el dataset. T-03 y SEC-003 del [modelo de amenazas](docs/security/THREAT-MODEL.md). |
| R4 | La finalidad deriva hacia el diagnóstico o la recomendación a pacientes, lo que convertiría el sistema en software sanitario (MDSW) de alto riesgo | B | A | Finalidad prevista (F0-03). Análisis MDR (F0-08). Cambiarla exige enmendar la constitución. |
| R5 | Los usuarios introducen datos de pacientes | M | A | Aviso. Detección de PII sin guardarla ni registrarla (F8). T-07, T-08 y SEC-008 del modelo de amenazas. |
| R6 | Un agente de IA inventa datos o decisiones durante el desarrollo | M | A | Toda duda es una pregunta. Spec en la issue. Revisión humana de cada PR. D-01 a D-04 del modelo de amenazas. |
| R7 | La extracción de los PDF (tablas, columnas) es deficiente y empeora el chunking y las citas | A | M | ADR de chunking por secciones. Métricas de recuperación por fuente (F3 y F4). |
| R8 | Los datos del catálogo quedan desactualizados o difieren entre mercados | A | M | Vigencia, mercado y estado de revisión en cada fila. Ingesta incremental (F6). |
| R9 | El consumo del LLM se descontrola: agota los recursos de la máquina con el modelo local actual o, con un proveedor externo, dispara el coste de la API | M | M | Límites de tokens y de coste por petición (F8). Coste por consulta como métrica (F4). T-01, T-09, SEC-001 y SEC-002 del modelo de amenazas. |
| R10 | La disponibilidad del experto bloquea el dataset dorado y las revisiones | M | M | Dataset por categorías que crece de forma incremental. Las fases no avanzan sin él. |
