# Ficha del sistema EasyOptics

Esta ficha resume en un solo sitio qué es EasyOptics, cómo funciona, con qué datos, qué límites tiene y cómo se clasifica normativamente. No tiene un formato oficial: EasyOptics no es un sistema de alto riesgo y su estructura es propia del proyecto. Cada sección remite al documento que contiene el detalle y se actualiza cuando ese documento cambia.

También es la medida de alfabetización en IA del requisito CMP-010 ([AI-ACT.md](compliance/AI-ACT.md)).

## 1. Identificación

| Campo | Valor |
|---|---|
| Nombre | EasyOptics |
| Tipo | Asistente RAG (generación aumentada por recuperación) con búsqueda paramétrica en catálogos |
| Estado | En desarrollo (F0 Documentación). No está puesto en servicio |
| Versión | Sin versión publicada |
| Responsable | El autor del proyecto, titular del repositorio (usuario de GitHub `RaulSantamaria1994`) |
| Licencia del código | MIT ([LICENSE](../LICENSE)) |

## 2. Finalidad prevista y exclusiones

EasyOptics es una herramienta de consulta de información de referencia para ópticos-optometristas. Responde preguntas sobre guías clínicas con citas a sus fuentes. No interviene en decisiones sobre pacientes concretos.

No diagnostica, no recomienda tratamientos ni productos para un paciente, no procesa datos de pacientes y no está destinado a pacientes ni al público.

La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son funcionalidades futuras, fuera de la finalidad prevista actual (#223). El texto completo y los requisitos CMP-001 a CMP-007 están en [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md).

## 3. Usuarios

- **Previstos:** ópticos-optometristas en ejercicio (CMP-001).
- **Actuales:** solo el autor, para desarrollo y pruebas.

## 4. Componentes y flujo

- **Herramienta de guías:** búsqueda vectorial sobre fragmentos del corpus, en PostgreSQL 16 con pgvector e índice HNSW. La búsqueda híbrida con reranker se midió y se rechazó en F5 ([ADR 0004](adr/0004-hybrid-search-with-reranker.md)). Devuelve fragmentos con fuente, sección y página.
- **Generación:** el LLM redacta la respuesta con las citas o se abstiene si no hay evidencia.
- **Aviso:** la API y la interfaz muestran el aviso de finalidad (FR-001 y FR-002).
- **Futuro (F6 y F7):** un router con tool calling elegirá entre la herramienta de guías y una de catálogo con consultas SQL parametrizadas, sin text-to-SQL libre.

El detalle de las capas y los flujos está en [ARCHITECTURE.md](ARCHITECTURE.md), y las decisiones en los [ADRs](adr/).

## 5. Datos y fuentes

- **Corpus:**
  - guías clínicas: TFOS DEWS III, IMI y BCLA CLEAR Presbyopia;
  - en el futuro, fichas técnicas de fabricantes.

  Cada documento entra solo con su entrada en el manifiesto de fuentes (artículo VII de la [constitución](CONSTITUTION.md)). El inventario con la licencia de cada documento está en [DATA-SOURCES.md](compliance/DATA-SOURCES.md). BCLA CLEAR 2021 queda excluido porque no tiene licencia abierta y su editor reserva la minería de textos.
- **Catálogos (futuro, F6):** dos catálogos de prueba al arrancar, uno de lentes de contacto y otro de lentes oftálmicas. Cada fila guarda fuente, versión, mercado y estado de revisión ([DATA-MODEL.md](DATA-MODEL.md)).
- **Datos personales:** no se guardan. Se prohíbe introducir datos de pacientes. La detección de datos personales actúa antes de cualquier llamada a un servicio externo (CMP-005 y CMP-012). De momento, los modelos se ejecutan en local y las consultas no salen del equipo.

## 6. Modelos

| Modelo | Estado | Decisión |
|---|---|---|
| LLM | Elegido en local: `qwen3:14b-q4_K_M` (`14.8B`, `Q4_K_M`, `Apache-2.0`) sobre Ollama `0.40.21` (`MIT`) | [ADR 0006](adr/0006-llm-provider-abstraction.md) (provisional local) y [ADR 0012](adr/0012-local-model-runtime-and-models.md) |
| Embeddings | Modelo local, sin elegir (F4) | [ADR 0003](adr/0003-multilingual-embedding-model.md) |
| Reranker | No se usa ([ADR 0004](adr/0004-hybrid-search-with-reranker.md), rechazado). `Qwen3-Reranker-0.6B` queda como variante evaluable | [ADR 0012](adr/0012-local-model-runtime-and-models.md), anexo |

Como modelo juez de la faithfulness, `qwen3:14b-q4_K_M` con el prompt `judge-v1` pasó la calibración frente al experto en #186 (NFR-011): kappa de Cohen 0,6135 sobre 150 afirmaciones, y detecta 30 de las 31 afirmaciones que el experto marca como no respaldadas. Es más estricto que el experto ([EVALUATION.md](EVALUATION.md), sección 4.1).

De momento, los tres modelos se ejecutan en la máquina del autor. Si se pasa a un proveedor externo, se aplica el requisito de transferencias CMP-013 ([DPIA.md](compliance/DPIA.md)).

Cuando se elija cada modelo, esta sección recoge:
- su nombre y su versión;
- su licencia;
- sus capacidades y limitaciones. La fuente es la documentación que el proveedor del modelo de uso general debe facilitar (artículo 53.1.b del AI Act) o, si el modelo está exento de esa obligación por el artículo 53.2, la información sobre su uso que publica el proveedor ([AI-ACT.md](compliance/AI-ACT.md), sección 7.3). En los dos casos se completa con los resultados de la evaluación.

## 7. Limitaciones y riesgos conocidos

Los riesgos y su mitigación se gestionan en la tabla de riesgos de [ROADMAP.md](../ROADMAP.md). Las amenazas de seguridad se analizan en el [modelo de amenazas](security/THREAT-MODEL.md). Los riesgos que afectan al uso son:

- **Datos o citas inventados.** El LLM puede inventar datos o dar citas incorrectas (R2). Toda afirmación clínica debe llevar cita y, sin evidencia, el sistema se abstiene (artículo II de la constitución). El usuario debe comprobar siempre la fuente citada.
- **Extracción deficiente de los PDF.** Tablas y columnas mal extraídas pueden empeorar la recuperación y las citas (R7).
- **Catálogos desactualizados.** Los datos pueden estar desactualizados o diferir entre mercados (R8). Cada fila lleva vigencia y mercado.
- **Inyección de prompt** a través de los documentos ingeridos (R3) o escrita directamente en la pregunta. Unas reglas en código rechazan los intentos evidentes antes de llamar al modelo. Los intentos sutiles pueden pasar esas reglas; contra ellos quedan el esquema de salida, la verificación de las citas, la abstención, el límite de texto literal y la abstención ante la fuga del prompt del sistema.
- **Datos de pacientes escritos por error** (R5). El sistema detecta los datos identificativos y bloquea la pregunta antes de llamar a ningún modelo, sin guardarla. La detección se basa en patrones: un nombre suelto sin contexto o un formato poco habitual puede pasar. El aviso de no introducir datos de pacientes sigue siendo la primera barrera.
- **Límites por petición.** La pregunta admite como máximo 1000 caracteres. Si la respuesta del modelo supera su límite de salida, el sistema se abstiene en lugar de devolverla truncada.
- **Cobertura limitada.** EasyOptics solo conoce lo que está en su corpus y en sus catálogos. No sustituye el juicio profesional.

## 8. Evaluación

La calidad se mide antes de construir el RAG y en cada cambio. Las métricas son faithfulness, exactitud de las citas, abstención correcta y elección de herramienta del router, entre otras, comparadas con una línea base (artículo III de la constitución). El dataset dorado, las métricas y la regla de regresión se definen en el [plan de evaluación](EVALUATION.md). Los umbrales se fijan en F4 con la primera línea base. Esta sección recogerá los resultados cuando existan.

## 9. Supervisión humana

- **Uso:** EasyOptics no toma decisiones. El óptico-optometrista interpreta la información, comprueba las fuentes y decide.
- **Datos:** cada documento y cada fila del catálogo pasa por la revisión del experto antes de publicarse ([ARCHITECTURE.md](ARCHITECTURE.md), flujo de ingesta).
- **Desarrollo:** los agentes de IA trabajan con una spec escrita en la issue y cada PR lo revisa y fusiona un humano (artículo VIII de la constitución).

## 10. Transparencia y aviso

- El aviso de finalidad se muestra en la API y en la interfaz (FR-001 y FR-002). Su texto exacto está en [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md).
- El aviso informa de que las respuestas las genera una IA (CMP-008).
- Cada respuesta se marcará como generada por IA en un formato legible por máquina (CMP-009).

## 11. Clasificación normativa

| Norma | Conclusión | Documento |
|---|---|---|
| AI Act | Situación actual: no se aplica (exclusión de desarrollo, artículo 2.8). Uso profesional: obligaciones de transparencia y alfabetización. No es alto riesgo por el anexo III ni por el anexo I | [AI-ACT.md](compliance/AI-ACT.md) |
| RGPD | No hace falta una DPIA en ninguna de las dos situaciones analizadas | [DPIA.md](compliance/DPIA.md) |
| MDR | No es un producto sanitario con su finalidad prevista. Lo sería, de clase IIa o superior, con las funcionalidades a) a d) de CMP-007 | [MDR.md](compliance/MDR.md) |
| Derechos de autor, licencias y fuentes | Las fuentes CC BY se pueden usar. Las CC BY-NC-ND exigen una condición previa al uso profesional (CMP-019). Las que no tienen licencia abierta y tienen reserva de minería de textos no entran sin permiso. El corpus no se redistribuye | [COPYRIGHT.md](compliance/COPYRIGHT.md), [LICENSING.md](compliance/LICENSING.md) y [DATA-SOURCES.md](compliance/DATA-SOURCES.md) |
