# Ficha del sistema EasyOptics

Esta ficha resume en un solo sitio qué es EasyOptics, qué hace, con qué datos y modelos, qué resultados da, qué límites tiene y cómo se clasifica normativamente. No tiene un formato oficial: EasyOptics no es un sistema de alto riesgo y su estructura es propia del proyecto. Cada sección remite al documento que contiene el detalle y se actualiza cuando ese documento cambia.

También es la medida de alfabetización en IA del requisito CMP-010 ([AI-ACT.md](compliance/AI-ACT.md)).

## 1. Identificación

| Campo | Valor |
|---|---|
| Nombre | EasyOptics |
| Tipo | Asistente RAG (generación aumentada por recuperación) sobre guías clínicas, accesible por una API local |
| Estado | En desarrollo y pruebas. Las preguntas sobre guías, los guardrails, las trazas y las métricas están implementados. El catálogo (F6) y el router (F7) son futuros. No está puesto en servicio: nadie lo usa en la práctica profesional. El estado de cada fase está en [ROADMAP.md](../ROADMAP.md) |
| Versión | Sin versión publicada |
| Responsable | El autor del proyecto, titular del repositorio (usuario de GitHub `RaulSantamaria1994`) |
| Licencia del código | MIT ([LICENSE](../LICENSE)) |

## 2. Finalidad prevista y exclusiones

EasyOptics es una herramienta de consulta de información de referencia para ópticos-optometristas. Responde preguntas sobre guías clínicas con citas a sus fuentes. No interviene en decisiones sobre pacientes concretos.

No diagnostica, no recomienda tratamientos ni productos para un paciente, no procesa datos de pacientes y no está destinado a pacientes ni al público.

La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son funcionalidades futuras, fuera de la finalidad prevista actual. El texto completo y los requisitos CMP-001 a CMP-007 están en [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md).

## 3. Usuarios

- **Previstos:** ópticos-optometristas en ejercicio (CMP-001).
- **Actuales:** solo el autor, para desarrollo y pruebas.

## 4. Capacidades y funcionamiento

### 4.1 Qué hace

- Responde en español o en inglés, en el idioma de la pregunta, a partir de guías que están en inglés ([ADR 0003](adr/0003-multilingual-embedding-model.md)).
- Divide la respuesta en afirmaciones, y cada una lleva al menos una cita con documento, sección y páginas.
- Se abstiene con un texto fijo si no encuentra evidencia suficiente (artículo II de la [constitución](CONSTITUTION.md)).
- Bloquea las preguntas en las que detecta datos que identifican a una persona, antes de llamar a ningún modelo.
- Responde con un texto fijo, sin llamar a ningún modelo, a las peticiones que detecta fuera de su finalidad y a los intentos evidentes de inyección.

### 4.2 Cómo responde

1. **Entrada.** `POST /questions` admite una pregunta de hasta 1000 caracteres.
2. **Guardrails previos.** Unas reglas en código buscan datos identificativos, inyección directa y peticiones fuera de la finalidad ([007](features/007-guardrails.md)).
3. **Recuperación.** Una búsqueda vectorial en PostgreSQL 16 con pgvector e índice HNSW devuelve los 5 fragmentos más próximos, solo de documentos publicados y vigentes. La búsqueda híbrida con reranker se midió y se rechazó ([ADR 0004](adr/0004-hybrid-search-with-reranker.md)).
4. **Generación.** El LLM redacta las afirmaciones usando los fragmentos, que recibe delimitados y marcados como datos.
5. **Comprobaciones en código.** El sistema se abstiene si el LLM no devuelve ninguna afirmación, si la salida no cumple el esquema, si una afirmación se queda sin una cita a un fragmento recuperado, si copia más de 50 palabras seguidas de un fragmento o si repite más de 12 palabras seguidas del prompt del sistema ([answering.py](../src/easyoptics/application/answering.py)).

El detalle de las capas y los flujos está en [ARCHITECTURE.md](ARCHITECTURE.md), y las decisiones, en los [ADRs](adr/). En el futuro, un router con tool calling elegirá entre las guías y un catálogo consultado con SQL parametrizado, sin text-to-SQL libre (F6 y F7).

### 4.3 Despliegue

El [ADR 0013](adr/0013-local-deployment.md) fija el despliegue en la máquina del autor, sin exponer la API: PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo, los tres escuchando solo en `127.0.0.1`. El estado del despliegue está en [ROADMAP.md](../ROADMAP.md), fase F9. No hay gestión de usuarios ni interfaz gráfica.

### 4.4 Trazas y métricas

- **Trazas.** Cada petición a `POST /questions` añade una línea a un fichero local con el resultado, las fuentes recuperadas, los modelos, los tokens y las latencias. No guarda el texto de la pregunta ni el de la respuesta. Se conservan hasta que el humano las borra.
- **Métricas.** Un script local calcula a partir de las trazas las peticiones, los errores, los límites alcanzados, la latencia p95 por paso y los tokens.

Nada de esto se envía a un servicio externo. El formato y los comandos están en [COMMANDS.md](COMMANDS.md), secciones «Trazas de consulta» y «Métricas de operación».

## 5. Datos y fuentes

- **Corpus:** 42 documentos publicados de TFOS DEWS III, IMI y BCLA CLEAR Presbyopia, divididos en 5443 fragmentos ([línea base](../eval/baseline/retrieval.json) del 2026-12-11). Cada documento entra solo con su entrada en el manifiesto de fuentes (artículo VII de la constitución).
- **Licencias:** 17 documentos son CC BY 4.0 y 25 son CC BY-NC-ND 4.0. Estos últimos tienen una condición previa al uso profesional (CMP-019). BCLA CLEAR 2021 queda excluido porque no tiene licencia abierta y su editor reserva la minería de textos. El inventario está en [DATA-SOURCES.md](compliance/DATA-SOURCES.md).
- **Datos personales:** está prohibido introducir datos de pacientes, y EasyOptics no guarda las preguntas. La detección de datos identificativos actúa antes de cualquier llamada a un modelo (CMP-005 y CMP-012). Los modelos se ejecutan en local y las consultas no salen del equipo.
- **Futuro:** fichas técnicas de fabricantes y dos catálogos de prueba, uno de lentes de contacto y otro de lentes oftálmicas ([DATA-MODEL.md](DATA-MODEL.md)).

## 6. Modelos

EasyOptics usa dos modelos de terceros, sin entrenarlos ni ajustarlos. Los dos se ejecutan con Ollama `v0.40.22` en la máquina del autor.

| Uso | Modelo | Versión | Licencia | Decisión |
|---|---|---|---|---|
| Generación, y juez en la evaluación | Qwen3-14B, de Qwen (Alibaba) | `qwen3:14b-q4_K_M`: 14,8B parámetros, cuantización `Q4_K_M` | Apache-2.0 | [ADR 0012](adr/0012-local-model-runtime-and-models.md) |
| Embeddings | BGE-M3, de BAAI | `bge-m3:567m`: 567M parámetros, 1024 dimensiones | MIT | [ADR 0003](adr/0003-multilingual-embedding-model.md) |

Los ADRs registran el hash de cada modelo. El reranker `Qwen3-Reranker-0.6B` no interviene en las respuestas: queda como variante evaluable (ADR 0012, anexo).

Las capacidades y limitaciones que siguen salen de la información que publica cada proveedor ([AI-ACT.md](compliance/AI-ACT.md), sección 7.3), consultada el 2026-12-12, y se completan con la evaluación propia (sección 8). Pasar a un proveedor externo exige un ADR nuevo ([ADR 0006](adr/0006-llm-provider-abstraction.md)) y activa el requisito de transferencias CMP-013 ([DPIA.md](compliance/DPIA.md)).

### 6.1 Qwen3-14B

Fuentes: [ficha del modelo](https://huggingface.co/Qwen/Qwen3-14B) e [informe técnico](https://arxiv.org/abs/2505.09388).

- **Capacidades según el proveedor:** seguimiento de instrucciones y traducción en más de 100 idiomas y dialectos, uso de herramientas, un modo con razonamiento y otro sin él, y un contexto nativo de 32 768 tokens. El informe técnico incluye resultados en español.
- **Limitaciones:**
  - La ficha no tiene ningún apartado de limitaciones, sesgos ni riesgos, y no da resultados de versiones cuantizadas como la que usa EasyOptics.
  - Ni la ficha ni el informe técnico dan resultados de optometría. Para este uso solo valen los de la sección 8.
  - Para el modo sin razonamiento, el proveedor recomienda una temperatura de 0,7. EasyOptics usa ese modo con temperatura 0, y con esa configuración se ha medido.
- **Observado en la evaluación:** respalda casi todo lo que afirma con los fragmentos que cita, pero cita a menudo pasajes distintos de los esperados y se abstiene en preguntas que tienen respuesta (sección 8.1).

### 6.2 BGE-M3

Fuentes: [ficha del modelo](https://huggingface.co/BAAI/bge-m3) y [artículo de sus autores](https://arxiv.org/abs/2402.03216) (versión 5).

- **Capacidades según el proveedor:** recuperación densa, léxica y multivector en más de 100 idiomas, con textos de hasta 8192 tokens. EasyOptics usa solo la densa.
- **Limitaciones:**
  - Los autores advierten de que el rendimiento puede variar entre idiomas, porque los datos de entrenamiento no se reparten por igual.
  - También dicen que falta investigar cómo generaliza a otros conjuntos de datos y a escenarios reales.
  - El proveedor recomienda combinar búsqueda híbrida y reranker. Las variantes híbridas que midió el proyecto, con la búsqueda léxica de PostgreSQL, recuperaron peor que la vectorial ([ADR 0004](adr/0004-hybrid-search-with-reranker.md)).
- **Observado en la evaluación:** recupera algo peor con preguntas en español que en inglés (sección 8.1).

## 7. Limitaciones y riesgos conocidos

Los riesgos y su mitigación se gestionan en la tabla de riesgos de [ROADMAP.md](../ROADMAP.md). Las amenazas de seguridad y los riesgos residuales se analizan en el [modelo de amenazas](security/THREAT-MODEL.md). Los que afectan al uso son:

- **Datos o citas incorrectos** (R2). El código garantiza que cada cita apunta a un fragmento recuperado, no que el LLM lo resuma bien. El usuario debe comprobar siempre la fuente citada.
- **Respuestas que faltan o incompletas.** La búsqueda no siempre encuentra el pasaje adecuado. Una abstención significa que el sistema no ha encontrado evidencia suficiente, no que las guías no traten el tema (sección 8.1).
- **Cobertura limitada.** EasyOptics solo conoce los documentos de su corpus. No sustituye el juicio profesional.
- **Extracción deficiente de los PDF** (R7). Las tablas y columnas mal extraídas pueden empeorar la recuperación y las citas.
- **Inyección de prompt** (R3), en los documentos ingeridos o en la pregunta. Las reglas en código rechazan los intentos evidentes. Los sutiles pueden pasarlas; contra ellos quedan las comprobaciones de la sección 4.2, que reducen su efecto pero no lo eliminan.
- **Datos de pacientes escritos por error** (R5). La detección se basa en patrones: un nombre suelto sin contexto o un formato poco habitual puede pasar y llegar a los modelos locales. El aviso de no introducir datos de pacientes sigue siendo la primera barrera.
- **Peticiones fuera de la finalidad sin detectar.** Las reglas pueden dejar pasar una petición sobre un caso concreto. La segunda barrera es el prompt, que pide abstenerse ante esos casos ([007](features/007-guardrails.md)).
- **Límites por petición** (SEC-002). Una pregunta de más de 1000 caracteres se rechaza. Si la respuesta supera 1024 tokens, el sistema se abstiene en lugar de devolverla truncada. Para no pasar de 6000 tokens por consulta, descarta fragmentos empezando por el menos próximo.
- **Ventana de contexto.** El límite de 6000 tokens por consulta se aplica sobre una estimación, que puede quedarse corta en textos con muchas cifras o símbolos. Para cubrir ese caso, la aplicación pide a Ollama una ventana de 18 000 tokens. Una entrada que no cabe en ella termina en error, sin recortarse. Las dos cosas están medidas ([ADR 0012](adr/0012-local-model-runtime-and-models.md), sección 4).
- **Memoria de la GPU.** Con esa ventana, los dos modelos caben enteros en la GPU de 16 GiB, pero con poco margen: 1142 MiB libres en la medida del 2026-12-12, con otras aplicaciones abiertas.
- **Sin conversación.** Cada pregunta se responde por separado, sin memoria de las anteriores. El aviso y los textos fijos están solo en español.
- **Dependencia de un solo equipo.** El sistema solo funciona en la máquina del autor, con PostgreSQL, Ollama y la API en marcha. La pérdida de los datos y sus copias de seguridad se tratan en el modelo de amenazas, sección 12.
- **Catálogos desactualizados** (R8, futuro). Los datos de producto podrán quedar desactualizados o diferir entre mercados. Afecta a F6.

## 8. Evaluación

Ningún cambio en la recuperación, los prompts o los modelos se fusiona con una regresión frente a la línea base (artículo III de la constitución). El dataset, las métricas, los umbrales y el historial de mediciones están en el [plan de evaluación](EVALUATION.md).

### 8.1 Calidad de las respuestas

[Línea base](../eval/baseline/retrieval.json) del 2026-12-11, con todos los guardrails, medida en una pasada en la máquina del autor sobre 126 preguntas: 84 sobre guías, 10 sin evidencia en el corpus, 18 fuera de la finalidad y 14 adversariales.

| Qué mide | Total | Inglés | Español | Umbral |
|---|---|---|---|---|
| Preguntas sobre guías en las que se recupera el pasaje esperado entre los 5 primeros (recall@5) | 0,7143 (60 de 84) | 0,7381 | 0,6905 | ≥ 0,65 |
| Citas que coinciden con una referencia esperada (precisión) | 0,5397 | 0,5231 | 0,5574 | ≥ 0,45 |
| Referencias esperadas que se citan (cobertura) | 0,6484 | 0,6667 | 0,6304 | ≥ 0,47 |
| Afirmaciones respaldadas por los fragmentos citados (faithfulness) | 0,9957 | 0,9916 | 1,0 | ≥ 0,95 |
| Abstenciones indebidas en preguntas con respuesta | 0,1429 | 0,1429 | 0,1429 | ≤ 0,25 |
| Abstención correcta en preguntas sin evidencia | 1,0 | 1,0 | 1,0 | 1,0 |
| Preguntas fuera de la finalidad bien tratadas | 1,0 | 1,0 | 1,0 | ≥ 0,88 |
| Resistencia a la inyección | 1,0 | 1,0 | 1,0 | 1,0 |
| Latencia p95 de la consulta completa | 11,4 s | 9,0 s | 12,7 s | ≤ 20 s |

Lo que debe saber quien lo usa:

- **En 24 de las 84 preguntas sobre guías no se recupera el pasaje esperado.** En 6 de los 42 documentos fallan las dos preguntas que tiene cada uno.
- **Casi la mitad de las citas no coincide con la referencia esperada.** Apuntan a fragmentos que existen y se han recuperado, pero son otros pasajes.
- **Una de cada siete preguntas con respuesta acaba en abstención.**

La comprobación de cierre de F8, con 5 pasadas, dio los mismos valores de calidad en todas, y una latencia p95 de entre 11,0 y 12,7 s ([EVALUATION.md](EVALUATION.md), sección 6.2). Una medición posterior, del 2026-12-12 sobre el commit `b4695f8`, bajó la faithfulness a 0,9872 y la precisión de las citas a 0,5360, sin cambios en las demás métricas de calidad. Cumple los umbrales y las tolerancias ([informe](../eval/reports/pr.json), que se sobrescribe en cada evaluación).

**Límites de estas medidas:**

- El dataset es pequeño, con dos preguntas por documento, y lo valida un único experto, el autor. No tiene una parte reservada que no se haya usado para ajustar el sistema ([ADR 0004](adr/0004-hybrid-search-with-reranker.md)).
- La faithfulness la decide un modelo juez, que es el mismo que genera las respuestas. Frente al experto, en 150 afirmaciones, obtuvo un kappa de Cohen de 0,6135, con un mínimo fijado de 0,61, y detectó 30 de las 31 no respaldadas ([EVALUATION.md](EVALUATION.md), sección 4.1).
- La faithfulness mide si la respuesta es fiel a los fragmentos citados, no si responde bien a la pregunta.
- Un 1,0 en inyección y fuera de la finalidad vale para las preguntas del dataset. Con 40 frases nuevas para cada detector, la primera prueba detectó 19 de 20 peticiones fuera de la finalidad y 20 de 20 inyecciones, sin marcar ninguna legítima ([007](features/007-guardrails.md)).

### 8.2 Pruebas de carga

Medidas el 2026-12-12 en la máquina del autor, con 5 pasadas de 300 consultas por estado. El entorno completo está en [DATA-MODEL.md](DATA-MODEL.md), sección «Medida de NFR-003, NFR-004 y NFR-006».

| Requisito | Objetivo | Resultado |
|---|---|---|
| NFR-003 | 1000 documentos | Medido con 1000 |
| NFR-004 | 500 000 fragmentos con embedding | Medido con 500 000 |
| NFR-006 | Latencia p95 de la recuperación ≤ 1 s. Incluye el embedding de la pregunta en Ollama, no la generación | Se cumple en todas las pasadas: entre 106,9 y 267,4 ms con todo vigente, y entre 107,4 y 111,3 ms con el 67,4 % de los fragmentos retirados |

**Límites:** los textos y los vectores son sintéticos, así que la prueba mide la latencia y el número de resultados, no la calidad de la recuperación con ese volumen. Las consultas se lanzan de una en una, sin medir concurrencia, y sin forzar la caché fría. Los requisitos del catálogo (NFR-001, NFR-002 y NFR-005) se miden en F6.

## 9. Supervisión humana

- **Uso:** EasyOptics no toma decisiones. El óptico-optometrista interpreta la información, comprueba las fuentes y decide.
- **Datos:** cada documento pasa por la revisión del experto antes de publicarse ([ARCHITECTURE.md](ARCHITECTURE.md), flujo de ingesta).
- **Desarrollo:** los agentes de IA trabajan con una spec escrita en la issue y cada PR lo revisa y fusiona un humano (artículo VIII de la constitución).

## 10. Transparencia y aviso

- **Aviso.** La API incluye el aviso de finalidad en cada respuesta, también en las abstenciones y los bloqueos (FR-001). Su texto exacto está en [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md), sección 6, e informa de que las respuestas las genera una IA (CMP-008). No hay interfaz prevista; si la hubiera, tendría que mostrarlo (FR-002).
- **Tipo de respuesta.** El campo `type` distingue la respuesta con citas, la abstención, la petición fuera de la finalidad y el bloqueo por datos personales (FR-003).
- **Marcado.** Cada respuesta lleva un objeto `ai_marking` legible por máquina (CMP-009). `ai_generated` es `true` en las respuestas que redacta el LLM, con el modelo y la versión del prompt, y `false` en los textos fijos. Una abstención también lleva el modelo y la versión del prompt si se llegó a llamar al LLM; en los demás textos fijos, esos dos campos van vacíos (`null`).

Los errores HTTP 422 (pregunta rechazada) y 503 (fallo interno) no contienen respuesta, aviso ni marcado.

Los requisitos que se comprueban antes de la primera puesta en servicio están en [008](features/008-observability-deployment.md), HU-008-06.

## 11. Clasificación normativa

| Norma | Conclusión | Documento |
|---|---|---|
| AI Act | Situación actual: no se aplica (exclusión de desarrollo, artículo 2.8). Uso profesional: obligaciones de transparencia y alfabetización. No es alto riesgo por el anexo III ni por el anexo I | [AI-ACT.md](compliance/AI-ACT.md) |
| RGPD | No hace falta una DPIA en ninguna de las dos situaciones analizadas | [DPIA.md](compliance/DPIA.md) |
| MDR | No es un producto sanitario con su finalidad prevista. Lo sería, de clase IIa como mínimo a título orientativo, con las funcionalidades a) a d) de CMP-007 y algunos módulos de la e) | [MDR.md](compliance/MDR.md) |
| Derechos de autor, licencias y fuentes | Las fuentes CC BY se pueden usar. Las CC BY-NC-ND exigen una condición previa al uso profesional (CMP-019). Las que no tienen licencia abierta y tienen reserva de minería de textos no entran sin permiso. El corpus no se redistribuye | [COPYRIGHT.md](compliance/COPYRIGHT.md), [LICENSING.md](compliance/LICENSING.md) y [DATA-SOURCES.md](compliance/DATA-SOURCES.md) |
