# Funcionalidades de EasyOptics

Esta carpeta contiene el desglose de F1: un documento por funcionalidad, con sus historias de usuario, sus criterios de aceptación y la lista de issues en que se divide ([ROADMAP.md](../../ROADMAP.md)). La lista de funcionalidades, los roles y las reglas de esta página las confirmó el humano en la issue #39.

## Índice

Hay una funcionalidad por fase de implementación. Un documento se enlaza cuando existe.

| Nº | Funcionalidad | Fase | Documento |
|---|---|---|---|
| 001 | Cimientos técnicos (`project-foundations`): esqueleto, base de datos, CI y puertas de calidad | F2 | [001-project-foundations.md](001-project-foundations.md) |
| 002 | Ingesta de fuentes (`source-ingestion`): manifiesto, loaders, chunking e ingesta incremental | F3 | [002-source-ingestion.md](002-source-ingestion.md) |
| 003 | Evaluación (`evaluation`): dataset dorado, runner y línea base | F4 | [003-evaluation.md](003-evaluation.md) |
| 004 | Preguntas sobre guías (`guideline-qa`): búsqueda híbrida, reranker, respuesta con citas y aviso | F5 | [004-guideline-qa.md](004-guideline-qa.md) |
| 005 | Búsqueda en catálogos (`catalog-search`): modelo de catálogo, importador y herramienta de búsqueda | F6 | [005-catalog-search.md](005-catalog-search.md) |
| 006 | Router (`query-router`): tool calling entre guías y catálogos | F7 | [006-query-router.md](006-query-router.md) |
| 007 | Guardrails (`guardrails`): datos personales, inyección de prompt, abstención y límites | F8 | [007-guardrails.md](007-guardrails.md) |
| 008 | Observabilidad y despliegue (`observability-deployment`): trazas, métricas, pruebas de carga y despliegue | F9 | [008-observability-deployment.md](008-observability-deployment.md) |

## Cómo se escribe un documento

- Se copia [TEMPLATE.md](TEMPLATE.md) como `NNN-nombre.md`, con el nombre en inglés de la tabla.
- Cada documento va en su propia issue y su propio PR, en orden de 001 a 008.
- **Roles de las historias de usuario.** Hoy todos los ocupa el autor, con papeles distintos:
  - **óptico-optometrista:** usa EasyOptics para consultar (CMP-001);
  - **experto revisor:** valida los datos, las fuentes y el dataset dorado ([EVALUATION.md](../EVALUATION.md));
  - **mantenedor:** desarrolla, prueba y opera el sistema.
- **Historias.** Cada historia tiene un ID `HU-NNN-XX`, donde `NNN` es el número de la funcionalidad, y criterios de aceptación verificables.
- **Issues.** El documento lista las issues con su título en inglés, su tipo, su alcance, las historias que cubre y sus dependencias. Cada issue debe caber en un único PR pequeño (criterio de salida de F1).
- **Cuándo se crean en GitHub.** Las issues no se crean en F1. Se crean al empezar su fase, en su milestone. Antes, el documento se revisa con lo aprendido en las fases anteriores, en una issue de esa fase.
- **Nada se resuelve por suposición.** Lo que se decide durante la fase, como los ADR propuestos o los parámetros de la evaluación, se lista como decisión abierta.

## Trazabilidad de requisitos

Cada requisito de [REQUIREMENTS.md](../REQUIREMENTS.md) está asignado al menos a una funcionalidad, o se indica por qué no. Los documentos de cada funcionalidad detallan qué parte cubren.

### Requisitos asignados

| Requisito | Funcionalidades |
|---|---|
| FR-001 | 004 |
| FR-003 | 004, con su uso en la evaluación en 003 |
| NFR-001, NFR-002 | 005, comprobados con las pruebas de carga de F6 |
| NFR-003, NFR-004 | 002, comprobados con las pruebas de carga de 008 |
| NFR-005 | 005, comprobado con las pruebas de carga de F6 |
| NFR-006 | 004 y 008 |
| NFR-007 a NFR-011 | 003 |
| SEC-001 | 001 (la API escucha solo en local) y 008 (la API sigue solo en local, [ADR 0013](../adr/0013-local-deployment.md)) |
| SEC-002 | 007 |
| SEC-003 | 004 (fragmentos como datos) y 006 (lista permitida de herramientas) |
| SEC-004 | 001 (usuarios de base de datos), 002 (uso de `easyoptics_ingest` en la ingesta), 003 (consulta vectorial con `easyoptics_query` y embeddings con `easyoptics_ingest`) y 005 |
| SEC-005 | 004 (salida del LLM) y 006 (llamadas a herramientas) |
| SEC-006, SEC-007 | 004 |
| SEC-008 | 007 y 008 |
| SEC-009 | 001 (dependencias y SBOM), 002, 003 y 004 (modelos) |
| SEC-010 | 001 |
| SEC-013 | 003 (se elige el entorno de ejecución local en F4) |
| CMP-002 | 004 y 005 |
| CMP-003, CMP-004, CMP-006, CMP-007 | 003 (preguntas fuera de la finalidad) y 007 (abstención) |
| CMP-005, CMP-012 | 007 |
| CMP-008, CMP-009 | 004, comprobados en 008 antes de la puesta en servicio |
| CMP-020 | 004 |
| CMP-010 | 008 (antes de la puesta en servicio) |
| CMP-015 | 003 y 007 |
| CMP-017, CMP-018 | 002 |
| CMP-019 | 002, comprobado en 008 antes de la puesta en servicio |
| CMP-021 | 005 |
| CMP-023 | 001 y toda funcionalidad que añada dependencias o modelos |
| SEC-012, CMP-011 | 008 programa las revisiones que disparan el despliegue y la puesta en servicio. Cualquier otro disparador se revisa en su propia issue |

### Requisitos sin funcionalidad

| Requisito | Motivo |
|---|---|
| FR-002 | No hay interfaz de usuario prevista: EasyOptics es una API. El cuaderno de `notebooks/` es un cliente de demostración, no esa interfaz. FR-002 se aplica cuando exista una interfaz de producto, que exigirá su propia funcionalidad y su fase (decisión del humano en #39) |
| SEC-011 | Regla del proceso de desarrollo, en [AGENTS.md](../../AGENTS.md) |
| CMP-016, CMP-022 | Revisiones de documentos cuando ocurre un disparador. Se hacen en su propia issue |
| CMP-001 | Define los usuarios previstos. Lo aplican los roles de esta página y la finalidad de todo el sistema |
| CMP-013 | Solo se aplica si se pasa a un proveedor externo ([ADR 0006](../adr/0006-llm-provider-abstraction.md)) |
| CMP-014 | Se aplica a toda la documentación y al material de presentación. Se comprueba en la revisión de cada PR |
