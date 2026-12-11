# 006. Router

- **Fase:** F7 ([milestone F7 Router](https://github.com/RaulSantamaria1994/EasyOptics/milestone/8)).
- **Estado del documento:** Aprobado.

## Objetivo

Dirigir cada consulta a las guías o a los catálogos con tool calling, que es el objetivo de F7 en [ROADMAP.md](../../ROADMAP.md). Al terminar, la evaluación mide si el router elige la herramienta correcta y no muestra regresión frente a la línea base.

El router se pone delante de los casos de uso de [004](004-guideline-qa.md) y [005](005-catalog-search.md), con el mismo endpoint y el mismo esquema de respuesta ([ARCHITECTURE.md](../ARCHITECTURE.md), flujo de consulta). El alcance lo confirmó el humano en la issue #51:

- **Sustituye al campo temporal.** En F6 un campo de la petición elige la función. En F7 el router lo sustituye y el campo se retira. La API solo se usa en local (SEC-001), así que retirarlo no afecta a nadie de fuera.
- **Una herramienta o ninguna.** El router llama como mucho a una herramienta por pregunta, igual que el campo «Herramienta esperada» del dataset ([EVALUATION.md](../EVALUATION.md), sección 3.2). Las preguntas que mezclen guías y catálogo se tratan en su propia issue si aparecen.
- **Sin herramienta, abstención.** Si el router no elige ninguna herramienta, la respuesta es el texto literal del artículo II de la [constitución](../CONSTITUTION.md). La detección de lo que está fuera de la finalidad es de 007, en F8.
- **Modelo.** El router decide con el modelo de generación del ADR de F4, a través de `LLMClient` ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| SEC-003 | El router solo ejecuta las herramientas de una lista permitida, todas de solo lectura. La parte de los fragmentos como datos es de 004 |
| SEC-005 | Cada llamada a una herramienta se valida contra el esquema de esa herramienta antes de ejecutarse (T-06 del [modelo de amenazas](../security/THREAT-MODEL.md)) |

## Historias de usuario

### HU-006-01. Preguntar sin elegir la función

Como óptico-optometrista, quiero hacer cualquier pregunta en el mismo endpoint y que el sistema elija entre las guías y el catálogo para no tener que saber qué función atiende cada consulta (CMP-002).

**Criterios de aceptación:**

- [ ] El router elige la herramienta de guías, la de catálogo o ninguna.
- [ ] Llama como mucho a una herramienta por pregunta.
- [ ] Si no elige ninguna, la respuesta es el texto literal del artículo II.
- [ ] El campo temporal de F6 se retira y el esquema de respuesta no cambia.

### HU-006-02. Ejecutar solo lo permitido

Como mantenedor, quiero que el router solo ejecute las herramientas de la lista permitida, con llamadas validadas, para que el LLM no pueda pedir una acción no prevista (SEC-003, SEC-005, T-06).

**Criterios de aceptación:**

- [ ] La lista permitida contiene solo las dos herramientas de lectura.
- [ ] Una llamada a una herramienta que no está en la lista no se ejecuta.
- [ ] Una llamada con argumentos que no cumplen el esquema de la herramienta no se ejecuta.
- [ ] Una segunda llamada en la misma pregunta no se ejecuta.
- [ ] Hay un test para cada caso, con un adaptador falso del LLM.

### HU-006-03. Mantener el contrato de las herramientas

Como mantenedor, quiero exponer al router las herramientas de 004 y 005 sin cambiar su contrato para que añadir una categoría siga sin tocar el router ([ADR 0005](../adr/0005-sql-catalog-with-tool-calling.md), [ADR 0007](../adr/0007-extensible-catalog-model.md)).

**Criterios de aceptación:**

- [ ] La definición de cada herramienta para el LLM sale de su esquema. La de catálogo, del registro de atributos.
- [ ] El test de categoría de prueba de 005 sigue pasando sin modificar el router.

### HU-006-04. Medir la elección de herramienta

Como mantenedor, quiero meter la elección de herramienta en la línea base y comprobar que el resto no empeora para cerrar F7 con medidas (artículo III, criterio de salida de F7).

**Criterios de aceptación:**

- [ ] La evaluación deja de rellenar el campo temporal y mide la elección de herramienta con todas las preguntas del dataset.
- [ ] La métrica entra en la línea base en un PR que lo dice expresamente (NFR-009).
- [ ] Las demás métricas no muestran regresión frente a la línea base.

## Decisiones que se toman en la fase

- Definición de las herramientas para el LLM y prompt del router.
- Cómo se informa en la respuesta de una llamada rechazada, sin revelar el prompt del sistema (T-10).

## Issues

Se crean en GitHub al empezar F7, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 006 at the start of F7 | docs | Revisar este documento con lo aprendido en F6 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add tool definitions and allowlist | feat | Definiciones de las dos herramientas a partir de sus esquemas y lista permitida | HU-006-02, HU-006-03 | 1 |
| 3 | Add tool calling router | feat | Router con el modelo de generación, una herramienta o ninguna, y abstención sin herramienta | HU-006-01 | 2 |
| 4 | Reject disallowed and invalid tool calls | feat | Rechazo de herramientas fuera de la lista, argumentos inválidos y segundas llamadas, con tests | HU-006-02 | 3 |
| 5 | Route the question endpoint through the router | feat | Conectar el endpoint al router y retirar el campo temporal de F6 | HU-006-01 | 4 |
| 6 | Add tool choice metric to the baseline | test | Evaluación sin campo temporal y elección de herramienta en la línea base | HU-006-04 | 5 |
| 7 | Close phase F7 in roadmap | docs | Comprobar el criterio de salida de F7, actualizar ROADMAP.md y los comandos afectados de [COMMANDS.md](../COMMANDS.md) | Todas | 6 |

## Fuera de alcance

- Preguntas que necesitan varias herramientas.
- Detección de preguntas fuera de la finalidad, datos personales e inyección directa, y límites por petición: 007, en F8.
- Herramientas nuevas o de escritura. SEC-003 solo admite herramientas de solo lectura.
