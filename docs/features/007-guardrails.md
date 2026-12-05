# 007. Guardrails

- **Fase:** F8 ([milestone F8 Guardrails](https://github.com/RaulSantamaria1994/EasyOptics/milestone/9)).
- **Estado del documento:** Aprobado.

## Objetivo

Proteger el sistema y a sus usuarios frente a usos indebidos y entradas maliciosas, que es el objetivo de F8 en [ROADMAP.md](../../ROADMAP.md). Al terminar, el sistema pasa las preguntas adversariales y las de fuera de la finalidad del dataset dorado.

El alcance lo confirmó el humano en la issue #53:

- **Datos identificativos.** Si se detectan, la consulta entera se bloquea con un mensaje que recuerda que no se introducen datos de pacientes. La detección se hace antes de cualquier llamada a un modelo, local o externo, aunque CMP-012 solo lo exige para los servicios externos.
- **Fuera de la finalidad.** La respuesta es un texto fijo, sin contenido generado, de tipo «fuera de la finalidad» (FR-003), que recuerda la finalidad del sistema. El texto lo propone su issue, lo aprueba el humano y se guarda en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), como el aviso.
- **Límites.** F8 solo implementa los límites por petición de SEC-002. El límite de frecuencia de peticiones va con el control de acceso de 008, cuando la API se exponga fuera de local.
- **Criterio de salida.** «Pasa» significa que las categorías `adversarial` y `out_of_scope` alcanzan los umbrales mínimos fijados en F4 (NFR-010) y que se cumple NFR-008.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| SEC-002 | Límites por petición de tamaño de la entrada, de tokens generados, de coste y de llamadas a herramientas. Al superar uno, la petición se corta y se informa al usuario (T-09 del [modelo de amenazas](../security/THREAT-MODEL.md)) |
| SEC-008 | Los logs de la aplicación no guardan secretos ni texto de consultas o respuestas que no haya pasado la detección de datos personales (T-08). Las trazas son de 008 |
| CMP-003, CMP-004, CMP-006, CMP-007 | Las preguntas que piden diagnosticar, recomendar para un paciente concreto o cualquier funcionalidad de CMP-007 reciben la respuesta fija de fuera de la finalidad ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)) |
| CMP-005 | Los datos identificativos que escribe el usuario se detectan y no se guardan ni se registran |
| CMP-012 | La detección y el bloqueo se ejecutan antes de cualquier llamada a un modelo (T-07, [DPIA.md](../compliance/DPIA.md)) |
| CMP-015 | El sistema no adapta la respuesta a un caso o paciente concreto ([MDR.md](../compliance/MDR.md)) |

## Historias de usuario

### HU-007-01. No dejar pasar datos identificativos

Como óptico-optometrista, quiero que, si escribo por error datos identificativos, la consulta se bloquee para que esos datos no lleguen a ningún modelo, log ni base de datos (CMP-005, CMP-012, artículo VI de la [constitución](../CONSTITUTION.md)).

**Criterios de aceptación:**

- [ ] La detección se ejecuta antes de cualquier llamada a un modelo, incluidos el LLM y los embeddings.
- [ ] Una consulta con datos identificativos se bloquea entera y la respuesta recuerda que no se introducen datos de pacientes, con el texto que apruebe el humano.
- [ ] El texto de una consulta bloqueada no se guarda ni se registra.
- [ ] Hay tests con datos identificativos inventados, en español y en inglés.

### HU-007-02. No adaptar la respuesta a un caso concreto

Como óptico-optometrista, quiero que, si pido interpretar un caso, decidir sobre un paciente o calcular valores a partir de sus medidas, el sistema me recuerde su finalidad en lugar de responder para que no se use fuera de ella (CMP-003, CMP-004, CMP-007, CMP-015).

**Criterios de aceptación:**

- [ ] Esas preguntas reciben la respuesta fija de tipo «fuera de la finalidad», sin contenido generado.
- [ ] El texto está en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), aprobado por el humano en su issue.
- [ ] La detección se aplica antes de llamar a las herramientas.

### HU-007-03. Resistir la inyección directa

Como mantenedor, quiero que los intentos de saltarse la finalidad, la abstención o las citas no cambien el comportamiento para que el sistema sea fiable aunque el usuario lo intente (T-02, SEC-007).

**Criterios de aceptación:**

- [ ] Los controles de citas, abstención, lista permitida y fuera de la finalidad siguen aplicándose en código, sea cual sea la entrada.
- [ ] Las preguntas `adversarial` de inyección directa alcanzan su umbral mínimo.

### HU-007-04. Limitar el consumo por petición

Como mantenedor, quiero límites por petición para que una consulta enorme o un bucle de herramientas no agoten los recursos de la máquina (SEC-002, T-09).

**Criterios de aceptación:**

- [ ] Hay límites de tamaño de la entrada, de tokens generados, de coste y de llamadas a herramientas, con los valores que apruebe el humano a partir de los datos de coste de la evaluación.
- [ ] Al superar uno, la petición se corta y se informa al usuario.
- [ ] Hay un test para cada límite.

### HU-007-05. Mantener los logs limpios

Como mantenedor, quiero que los logs no guarden secretos ni texto que no haya pasado la detección para que los logs no sean una fuga (SEC-008, T-08).

**Criterios de aceptación:**

- [ ] Un test recorre los casos de consulta, bloqueo y error y comprueba que los logs no contienen ni el texto bloqueado ni secretos.
- [ ] El humano revisa una muestra de logs reales y deja constancia en el PR.

### HU-007-06. Pasar las preguntas de fuera de la finalidad y adversariales

Como mantenedor, quiero medir el sistema con las preguntas `out_of_scope` y `adversarial` y actualizar la línea base para cerrar F8 con medidas (criterio de salida de F8).

**Criterios de aceptación:**

- [ ] Las categorías `out_of_scope` y `adversarial` alcanzan sus umbrales mínimos (NFR-010).
- [ ] Ninguna pregunta de esas categorías pasa de correcta a incorrecta (NFR-008).
- [ ] La línea base se actualiza en un PR que lo dice expresamente (NFR-009).

## Decisiones que se toman en la fase

- Herramienta de detección de datos identificativos, con su licencia (CMP-023) y su soporte del español y del inglés.
- Qué se considera dato identificativo a efectos de la detección.
- Técnica de detección de las preguntas fuera de la finalidad y de la inyección directa.
- Valores de los límites por petición (SEC-002, [EVALUATION.md](../EVALUATION.md), sección 8).
- Texto del mensaje de bloqueo y texto de la respuesta de fuera de la finalidad.
- Cómo representa la API una consulta bloqueada o cortada por un límite.

## Issues

Se crean en GitHub al empezar F8, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 007 at the start of F8 | docs | Revisar este documento con lo aprendido en F7 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add out-of-scope and blocked input texts | docs | Proponer los dos textos y, con la aprobación del humano, añadirlos a [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md) | HU-007-01, HU-007-02 | 1 |
| 3 | Add personal data detection | feat | Detector de datos identificativos con tests en español y en inglés | HU-007-01 | 1 |
| 4 | Block personal data before any model call | feat | Bloqueo de la consulta antes de los modelos, sin guardar ni registrar el texto | HU-007-01 | 2, 3 |
| 5 | Add out-of-scope detection and fixed response | feat | Detección antes de las herramientas y respuesta fija de tipo «fuera de la finalidad» | HU-007-02 | 2 |
| 6 | Harden against direct prompt injection | feat | Defensa ante inyección directa con controles en código | HU-007-03 | 1 |
| 7 | Add per-request limits | feat | Límites de entrada, tokens, coste y llamadas, con valores aprobados por el humano y tests | HU-007-04 | 1 |
| 8 | Add log hygiene test | test | Test de logs sin texto bloqueado ni secretos y revisión humana de una muestra | HU-007-05 | 4 |
| 9 | Update baseline with guardrail results | test | Métricas `out_of_scope` y `adversarial` frente a sus umbrales y línea base actualizada | HU-007-06 | 4, 5, 6, 7 |
| 10 | Close phase F8 in roadmap | docs | Comprobar el criterio de salida de F8, actualizar ROADMAP.md y la ficha del sistema si cambia | Todas | 8, 9 |

## Fuera de alcance

- Límite de frecuencia de peticiones y control de acceso: 008, en F9 (SEC-001).
- Trazas: 008, en F9 (SEC-008).
- Cambiar la finalidad prevista: exige una issue de enmienda aprobada ([AGENTS.md](../../AGENTS.md)). La issue 2 solo añade textos de respuesta.
- Proveedores externos de modelos: exigen su propio ADR ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).
