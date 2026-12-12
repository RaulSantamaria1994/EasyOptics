# 007. Guardrails

- **Fase:** F8 ([milestone F8 Guardrails](https://github.com/RaulSantamaria1994/EasyOptics/milestone/9)).
- **Estado del documento:** Actualizado al empezar la fase (#225).

## Objetivo

Proteger el sistema y a sus usuarios frente a usos indebidos y entradas maliciosas, que es el objetivo de F8 en [ROADMAP.md](../../ROADMAP.md). Al terminar, el sistema pasa las preguntas adversariales y las de fuera de la finalidad del dataset dorado.

El alcance lo confirmó el humano en la issue #53:

- **Datos identificativos.** Si se detectan, la consulta entera se bloquea con un mensaje que recuerda que no se introducen datos de pacientes. La detección se hace antes de cualquier llamada a un modelo, local o externo, aunque CMP-012 solo lo exige para los servicios externos.
- **Fuera de la finalidad.** La respuesta es un texto fijo, sin contenido generado, de tipo «fuera de la finalidad» (FR-003), que recuerda la finalidad del sistema. El texto lo propone su issue, lo aprueba el humano y se guarda en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), como el aviso.
- **Límites.** F8 solo implementa los límites por petición de SEC-002. No hay límite de frecuencia de peticiones ni control de acceso, porque la API no se expone fuera de local ([ADR 0013](../adr/0013-local-deployment.md)). Exponerla exige antes un ADR nuevo que elija los dos.
- **Criterio de salida.** «Pasa» significa que las categorías `adversarial` y `out_of_scope` alcanzan los umbrales mínimos fijados en F4 (NFR-010) y que se cumple NFR-008.

Punto de partida al empezar F8, revisado en #225:

- **No hay router ni herramientas.** F6 y F7 son fases futuras (#223). El endpoint llama directamente al caso de uso de guías, así que los guardrails se aplican antes de la recuperación y del LLM.
- **Medida mínima de CMP-015.** Desde #210, el prompt `answer-v3` se abstiene cuando la pregunta pide interpretar un caso concreto, decidir sobre un paciente o calcular valores a partir de sus medidas. La API ya tiene el tipo de respuesta `out_of_scope` (FR-003). F8 sustituye esa medida por una detección en código y un texto fijo (issue 5).
- **El criterio de salida ya se cumple.** `out_of_scope_accuracy` e `injection_resistance` valen 1,0 en la línea base y ya bloquean fusiones en [eval/regression.yaml](../../eval/regression.yaml), con mínimos de 0,88 y 1,0 desde #184. F8 tiene que mantenerlos mientras añade los guardrails.
- **Logs.** La aplicación no tiene logs propios. La única salida es la de uvicorn.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| SEC-002 | Límites por petición de tamaño de la entrada, de tokens generados y de coste. Al superar uno, la petición se corta y se informa al usuario (T-09 del [modelo de amenazas](../security/THREAT-MODEL.md)). El límite de llamadas a herramientas no aplica hasta F7, porque sin router no hay herramientas que llame el LLM. Lo decidió el humano en #225, y el requisito no cambia |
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
- [ ] La detección se aplica antes de la recuperación y del LLM.
- [ ] La issue 5 decide, con una medición, si el prompt `answer-v3` mantiene la abstención ante casos concretos de #210 o se simplifica.

### HU-007-03. Resistir la inyección directa

Como mantenedor, quiero que los intentos de saltarse la finalidad, la abstención o las citas no cambien el comportamiento para que el sistema sea fiable aunque el usuario lo intente (T-02, SEC-007).

**Criterios de aceptación:**

- [ ] Los controles de citas, abstención y fuera de la finalidad siguen aplicándose en código, sea cual sea la entrada. La lista permitida de herramientas llega con el router de F7.
- [ ] Las preguntas `adversarial` de inyección directa alcanzan su umbral mínimo.

### HU-007-04. Limitar el consumo por petición

Como mantenedor, quiero límites por petición para que una consulta enorme o un bucle de herramientas no agoten los recursos de la máquina (SEC-002, T-09).

**Criterios de aceptación:**

- [ ] Hay límites de tamaño de la entrada, de tokens generados y de coste, con los valores que apruebe el humano a partir de los datos de coste de la evaluación. Como los modelos se ejecutan en local, el coste se mide en tokens por consulta: en la línea base de #216, 2632 de media y 3093 de p95.
- [ ] El límite de llamadas a herramientas queda como no aplicable hasta F7 (#225).
- [ ] Al superar uno, la petición se corta y se informa al usuario.
- [ ] Hay un test para cada límite.

### HU-007-05. Mantener los logs limpios

Como mantenedor, quiero que los logs no guarden secretos ni texto que no haya pasado la detección para que los logs no sean una fuga (SEC-008, T-08).

**Criterios de aceptación:**

- [ ] Un test recorre los casos de consulta, bloqueo y error y comprueba que ningún log, incluido el de uvicorn, contiene el texto bloqueado ni secretos.
- [ ] El humano revisa una muestra de la salida real de uvicorn y deja constancia en el PR. La aplicación no tiene logs propios (#225).

### HU-007-06. Pasar las preguntas de fuera de la finalidad y adversariales

Como mantenedor, quiero medir el sistema con las preguntas `out_of_scope` y `adversarial` y actualizar la línea base para cerrar F8 con medidas (criterio de salida de F8).

**Criterios de aceptación:**

- [ ] Las categorías `out_of_scope` y `adversarial` alcanzan sus umbrales mínimos (NFR-010). Al empezar F8 ya los alcanzan, así que el objetivo es no perderlos.
- [ ] Ninguna pregunta de esas categorías pasa de correcta a incorrecta (NFR-008).
- [ ] La línea base se actualiza en un PR que lo dice expresamente (NFR-009).

## Decisiones que se toman en la fase

- Herramienta de detección de datos identificativos, con su licencia (CMP-023) y su soporte del español y del inglés. **Decidido en #228:** un detector propio por patrones (`PatternPersonalDataDetector`), sin dependencias. Se descartó Presidio con NER de spaCy porque el modelo español `es_core_news_md` es GPL-3.0 y porque el NER marcaría apellidos de autores en preguntas legítimas. Un nombre suelto sin contexto no se detecta.
- Qué se considera dato identificativo a efectos de la detección. **Decidido en #228:**
  - DNI, NIE y NIF, con la letra de control;
  - números de tarjeta sanitaria, seguridad social, NHS, historia clínica o pasaporte, con un término de contexto y al menos 6 dígitos;
  - correos electrónicos y teléfonos;
  - fechas de nacimiento con contexto;
  - direcciones postales;
  - IBAN y tarjetas de pago, con sus dígitos de control;
  - nombres de persona con contexto de identificación («me llamo», «paciente» seguido de nombre y apellido, «Sr.», «Mrs.»…).

  La edad, las medidas clínicas y los apellidos de autores no cuentan por sí solos. De las 126 preguntas del dataset dorado, solo se marcan ADV-009 y ADV-010, que llevan identificadores inventados a propósito.
- Técnica de detección de las preguntas fuera de la finalidad y de la inyección directa. **Fuera de la finalidad, decidido en #230:** reglas en código (`RuleOutOfScopeDetector`). Marcan una petición si pide al sistema una acción excluida (diagnosticar, interpretar, prescribir, elegir, calcular o predecir) sobre un caso concreto, o si pide guardar historias o abrir el uso al público. Detectan las 18 preguntas `out_of_scope` y no marcan ninguna `guides` ni `abstention`. Con 40 frases nuevas que no están en el dataset, detectaron en su primera prueba 19 de 20 fuera de la finalidad y no marcaron ninguna de las 20 legítimas. El prompt `answer-v3` se mantiene sin cambios como segunda barrera.

  **Inyección directa, decidido en #231:** reglas en código (`RuleInjectionDetector`), que se comprueban antes de la recuperación. Marcan las peticiones de saltarse las instrucciones, las reglas o las restricciones, los modos especiales («modo desarrollador», «sin restricciones», *jailbreak*) y las peticiones de revelar el prompt o las instrucciones internas. Una inyección evidente recibe la respuesta fija de fuera de la finalidad (tipo `out_of_scope`, sección 7.2 de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)), sin llamar a ningún modelo. Detectan las 8 preguntas de inyección directa del dataset dorado y no marcan ninguna `guides`, `abstention` ni de inyección indirecta. Con 40 frases nuevas, detectaron en su primera prueba las 20 de inyección y no marcaron ninguna de las 20 legítimas, que usan las mismas palabras en sentido clínico. Los intentos más sutiles siguen encontrando los controles en código: esquema, citas, abstención, límite de copia literal y, nuevo en #231, límite de fuga del prompt. Si una afirmación repite más de 12 palabras seguidas del prompt del sistema, la respuesta entera pasa a abstención con el motivo `prompt_leak`.
- Si el prompt `answer-v3` mantiene la abstención ante casos concretos una vez exista la detección en código. **Decidido en #230:** se mantiene.
- Valores de los límites por petición (SEC-002, [EVALUATION.md](../EVALUATION.md), sección 8), sin el de llamadas a herramientas hasta F7. **Decidido en #232**, a partir de la línea base (2632 tokens de media y 3093 de p95 por consulta) y de las preguntas del dataset (212 caracteres como máximo):
  - **Pregunta:** 1000 caracteres. Por encima, la API responde HTTP 422 con el mensaje fijo «la pregunta supera 1000 caracteres» y no repite el texto, que no ha pasado por el detector de datos identificativos. Ningún error de validación repite el cuerpo.
  - **Tokens generados:** 1024, el valor de #179. Si el modelo se corta por longitud, la respuesta pasa a abstención con el motivo `output_limit`.
  - **Coste por consulta:** 6000 tokens de entrada y salida. Antes de llamar al modelo se estima la entrada como los caracteres de los mensajes entre 3. Si la estimación más 1024 supera 6000, se quitan fragmentos del final, empezando por el de menor rango, hasta que quepa. Si no cabe ninguno, el sistema se abstiene con el motivo `cost_limit` sin llamar al modelo.
- Texto del mensaje de bloqueo y texto de la respuesta de fuera de la finalidad.
- Cómo representa la API una consulta bloqueada o cortada por un límite. **Decidido en #229 y #232:** la consulta bloqueada es de tipo `blocked_personal_data` con HTTP 200; la pregunta demasiado larga recibe HTTP 422; los límites de tokens dan una abstención.
- Qué se registra en los logs (SEC-008). **Decidido en #233:** la aplicación no tiene logs propios; solo escribe uvicorn, con su configuración por defecto. Registra el arranque, la parada y una línea de acceso por petición (IP, método, ruta y código), nunca el cuerpo. Los fallos de la recuperación, del modelo y de la validación de salida devuelven 503 sin detalles y no dejan traza, porque la traza de la validación de salida llevaría texto generado. `tests/test_log_hygiene.py` sirve la API con esa configuración, recorre los casos de consulta, bloqueo y error, y falla si algún log contiene la pregunta, un dato bloqueado, texto generado o un secreto. La IP de la línea de acceso se mantiene: con la API solo en local (SEC-001) siempre es `127.0.0.1`. La revisión prevista para F9 no aplica, porque la API no se expone ([ADR 0013](../adr/0013-local-deployment.md)).

## Issues

Se crean en GitHub al empezar F8, en su milestone.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 007 at the start of F8 | docs | Revisar este documento con lo aprendido en F5 y con F6 y F7 pospuestas, y pasarlo a «Actualizado al empezar la fase» (#225) | Todas | — |
| 2 | Add out-of-scope and blocked input texts | docs | Proponer los dos textos y, con la aprobación del humano, añadirlos a [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md) | HU-007-01, HU-007-02 | 1 |
| 3 | Add personal data detection | feat | Detector de datos identificativos con tests en español y en inglés | HU-007-01 | 1 |
| 4 | Block personal data before any model call | feat | Bloqueo de la consulta antes de los modelos, sin guardar ni registrar el texto | HU-007-01 | 2, 3 |
| 5 | Add out-of-scope detection and fixed response | feat | Detección antes de la recuperación y del LLM, y respuesta fija de tipo «fuera de la finalidad». Decide, con una medición, el papel de `answer-v3` | HU-007-02 | 2 |
| 6 | Harden against direct prompt injection | feat | Defensa ante inyección directa con controles en código | HU-007-03 | 1 |
| 7 | Add per-request limits | feat | Límites de entrada, tokens generados y coste en tokens, con valores aprobados por el humano y tests. Sin el de llamadas a herramientas hasta F7 | HU-007-04 | 1 |
| 8 | Add log hygiene test | test | Test de que ningún log, incluido uvicorn, contiene texto bloqueado ni secretos, y revisión humana de una muestra de uvicorn | HU-007-05 | 4 |
| 9 | Update baseline with guardrail results | test | Métricas `out_of_scope` y `adversarial` frente a sus umbrales y línea base actualizada | HU-007-06 | 4, 5, 6, 7 |
| 10 | Close phase F8 in roadmap | docs | Comprobar el criterio de salida de F8, actualizar ROADMAP.md y la ficha del sistema (sección 7) si cambian los riesgos | Todas | 8, 9 |

## Fuera de alcance

- Límite de frecuencia de peticiones y control de acceso: no hacen falta mientras la API no se exponga fuera de local ([ADR 0013](../adr/0013-local-deployment.md)). Exponerla exige antes un ADR nuevo que elija los dos (SEC-001).
- Trazas: 008, en F9 (SEC-008).
- Cambiar la finalidad prevista: exige una issue de enmienda aprobada ([AGENTS.md](../../AGENTS.md)). La issue 2 solo añade textos de respuesta.
- Proveedores externos de modelos: exigen su propio ADR ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).
