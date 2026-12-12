# 008. Observabilidad y despliegue

- **Fase:** F9 ([milestone F9 Observabilidad](https://github.com/RaulSantamaria1994/EasyOptics/milestone/10)).
- **Estado del documento:** Actualizado al empezar la fase.

## Objetivo

Operar EasyOptics con visibilidad y comprobar que cumple los objetivos de volumen, que es el objetivo de F9 en [ROADMAP.md](../../ROADMAP.md). Al terminar, hay trazas y métricas, las pruebas de carga cumplen los objetivos del corpus y de la recuperación de [DATA-MODEL.md](../DATA-MODEL.md) (NFR-003, NFR-004 y NFR-006) y el sistema está desplegado.

El alcance lo confirmó el humano en la issue #55:

- **Despliegue.** EasyOptics se despliega en la máquina del autor, con PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo, y sin exponer la API fuera de local ([ADR 0013](../adr/0013-local-deployment.md), decisión de #253). Es coherente con los modelos locales ([ADR 0006](../adr/0006-llm-provider-abstraction.md)) y con un único usuario. Las issues condicionales de control de acceso, límite de frecuencia y almacenamiento de datos no se crean, porque la API no se expone y el sistema no sale de la máquina.
- **Trazas y métricas.** Se guardan en local y no se envían a ningún servicio externo. Enviarlas fuera, o guardar direcciones IP u otros identificadores, activaría la revisión de [DPIA.md](../compliance/DPIA.md), sección 8.
- **Pruebas de carga.** Usan datos sintéticos generados por un script del repositorio, en una base de datos aparte, sin mezclarlos con los datos reales y sin subirlos a git. El entorno de medida y los resultados están en [DATA-MODEL.md](../DATA-MODEL.md).
- **Puesta en servicio.** F9 deja comprobados los requisitos previos a la primera puesta en servicio y hace las revisiones que dispara. Empezar a usar EasyOptics en la práctica profesional lo decide el humano después de cerrar F9, sin issue.

Punto de partida al empezar F9:

- **No hay catálogo ni router.** F6 y F7 son fases futuras (#223, sección 3.1 de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md)). La base de datos solo tiene las tablas del corpus y de los embeddings ([migrations/versions](../../migrations/versions)), y el endpoint llama directamente al caso de uso de guías ([007](007-guardrails.md)). Sin router no hay herramienta que registrar en las trazas.
- **Servicios en local.** [compose.yaml](../../compose.yaml) solo arranca PostgreSQL, enlazado a `127.0.0.1`. La API se arranca con `uv run --env-file .env easyoptics-api` y escucha en `127.0.0.1:8000`. Ollama se ejecuta fuera de Docker y escucha en `127.0.0.1:11434` ([COMMANDS.md](../COMMANDS.md), [ADR 0012](../adr/0012-local-model-runtime-and-models.md)).
- **Logs.** La aplicación no tiene logs propios. Solo escribe uvicorn, con una línea de acceso por petición y nunca el cuerpo. Los fallos devuelven HTTP 503 sin detalles y no dejan traza en los logs. `tests/test_log_hygiene.py` comprueba que ningún log contiene la pregunta, un dato bloqueado, texto generado ni secretos (decisión de #233 en [007](007-guardrails.md)).
- **Límites de SEC-002.** F8 dejó tres (#232). Una pregunta de más de 1000 caracteres recibe HTTP 422 sin que se repita su texto. Una salida cortada por longitud pasa a abstención con el motivo `output_limit`. Si ningún fragmento cabe en el coste por consulta, el sistema se abstiene con el motivo `cost_limit` sin llamar al modelo. El límite de llamadas a herramientas no aplica hasta F7.
- **Evaluación.** La línea base con todos los guardrails está medida, y la comprobación de cierre de F8, con 5 pasadas, no muestra regresión ([ROADMAP.md](../../ROADMAP.md), F8). [SYSTEM-CARD.md](../SYSTEM-CARD.md) aún no recoge esos resultados: su sección 8 los deja para cuando existan y su identificación da el estado «En desarrollo (F0 Documentación)».

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| NFR-003, NFR-004 | Pruebas de carga del corpus con 1 000 documentos y 500 000 fragmentos con embedding ([DATA-MODEL.md](../DATA-MODEL.md)) |
| NFR-006 | Latencia p95 de la recuperación vectorial del modelo activo (la que usa la API), sin generación, con el volumen de NFR-003 y NFR-004 |
| SEC-001 | La API sigue solo en local (T-01, [ADR 0013](../adr/0013-local-deployment.md)) |
| SEC-008 | Las trazas registran las fuentes recuperadas y la versión de los modelos, sin secretos ni texto que no haya pasado la detección de datos personales (T-08, T-16). La parte de los logs es de 007 |
| CMP-010 | [SYSTEM-CARD.md](../SYSTEM-CARD.md) documenta las capacidades, las limitaciones y los riesgos conocidos del sistema y del modelo elegido antes de la puesta en servicio ([AI-ACT.md](../compliance/AI-ACT.md)) |

Las pruebas de carga del catálogo (NFR-001, NFR-002 y NFR-005) son de F6.

Además, esta funcionalidad comprueba antes de la puesta en servicio lo que dejaron otras: CMP-008 y CMP-009 ([004](004-guideline-qa.md)) y CMP-019 ([002](002-source-ingestion.md)).

## Historias de usuario

### HU-008-01. Decidir el despliegue

Como mantenedor, quiero decidir el despliegue en un ADR y revisar los documentos que ese cambio dispara para que el despliegue no deje riesgos sin analizar (SEC-001, SEC-012).

**Criterios de aceptación:**

- [ ] Un ADR decide dónde y cómo se despliega EasyOptics y si la API se expone fuera de local.
- [ ] El [modelo de amenazas](../security/THREAT-MODEL.md) se revisa en su propia issue, porque decidir el despliegue es un disparador de su sección 11.
- [ ] Si el ADR decide sacar el sistema de la máquina, un ADR nuevo decide la evolución del almacenamiento de datos ([ADR 0011](../adr/0011-data-storage-location.md)). No aplica: el [ADR 0013](../adr/0013-local-deployment.md) lo mantiene en la máquina del autor.

### HU-008-02. Trazar cada consulta

Como mantenedor, quiero una traza de cada consulta con las fuentes recuperadas, las versiones de los modelos, el tipo de respuesta, los tokens y la latencia para poder reconstruir qué produjo una respuesta (SEC-008, T-16).

**Criterios de aceptación:**

- [ ] Cada traza registra las fuentes recuperadas, las versiones de los modelos, el tipo de respuesta (`ResponseType`), el motivo de abstención si lo hay (`AbstentionReason`), los tokens y la latencia de cada paso. La herramienta usada se registra cuando exista el router (F7).
- [ ] Las trazas no contienen secretos ni texto que no haya pasado la detección de datos personales. Un test lo comprueba con los mismos casos que `tests/test_log_hygiene.py`: consulta, bloqueo, fuera de la finalidad, inyección, pregunta rechazada con HTTP 422, error y fallo de la validación de salida (T-08).
- [ ] Las trazas se guardan en local y no se envían a ningún servicio externo.
- [ ] El humano revisa una muestra de trazas reales y deja constancia en el PR.

### HU-008-03. Medir la operación

Como mantenedor, quiero métricas de latencia, errores, consumo y límites alcanzados para saber cómo se comporta el sistema en uso.

**Criterios de aceptación:**

- [ ] Hay métricas de latencia por paso, errores, tokens consumidos y peticiones cortadas por los límites de SEC-002: preguntas de más de 1000 caracteres (HTTP 422 con el error `string_too_long`) y abstenciones con los motivos `output_limit` y `cost_limit`.
- [ ] Las métricas se guardan en local y no contienen datos personales.

### HU-008-04. Comprobar los objetivos de volumen

Como mantenedor, quiero pruebas de carga con datos sintéticos al volumen de los objetivos del corpus y de la recuperación para saber si el sistema los cumple (NFR-003, NFR-004 y NFR-006, artículo XIII de la [constitución](../CONSTITUTION.md)).

**Criterios de aceptación:**

- [ ] Un script del repositorio genera datos sintéticos al volumen de NFR-003 y NFR-004 en una base de datos aparte. Los datos generados no se suben a git.
- [ ] Las pruebas miden la latencia p95 de la recuperación (NFR-006).
- [ ] Los resultados se anotan con el entorno de medida, hardware y configuración ([DATA-MODEL.md](../DATA-MODEL.md)).
- [ ] Si un objetivo no se cumple, se abre una issue para ajustar los índices, por ejemplo los parámetros de HNSW ([ADR 0001](../adr/0001-pgvector-over-dedicated-vector-db.md)).

### HU-008-05. Desplegar

Como mantenedor, quiero desplegar EasyOptics según el ADR para usarlo de forma estable.

**Criterios de aceptación:**

- [ ] El sistema arranca con la configuración del ADR, con los secretos solo en el entorno (SEC-010).
- [ ] La API y el servicio de modelos siguen escuchando solo en local, como decide el [ADR 0013](../adr/0013-local-deployment.md) (SEC-001, SEC-013).
- [ ] Si el ADR decide exponer la API, antes hay un control de acceso y un límite de frecuencia delante, con tests (issue condicional). No aplica: el [ADR 0013](../adr/0013-local-deployment.md) no la expone.
- [ ] [COMMANDS.md](../COMMANDS.md) recoge cómo arrancar, parar y actualizar el despliegue.

### HU-008-06. Dejar lista la puesta en servicio

Como mantenedor, quiero comprobar los requisitos previos a la primera puesta en servicio y hacer las revisiones que dispara para poder decidir el primer uso profesional con todo cumplido ([AI-ACT.md](../compliance/AI-ACT.md), sección 10, y [COPYRIGHT.md](../compliance/COPYRIGHT.md)).

**Criterios de aceptación:**

- [ ] [SYSTEM-CARD.md](../SYSTEM-CARD.md) documenta las capacidades, las limitaciones y los riesgos conocidos del sistema y del modelo elegido, y recoge los resultados de la evaluación (CMP-010).
- [ ] Se comprueba que se cumplen CMP-008 y CMP-009.
- [ ] El listado de fuentes no comerciales de 002 no muestra ninguna con contenido publicado, salvo las que tienen permiso o un análisis aprobado (CMP-019).
- [ ] El análisis del AI Act y el de protección de datos se revisan en su propia issue (CMP-011).

**Resultado de la comprobación previa a la puesta en servicio (2026-12-12):**

- **CMP-008.** Cumple.
- **CMP-009.** Cumple.
- **CMP-019.** No cumple: hay 25 fuentes no comerciales con contenido publicado y 0 con permiso. No se ejecutó `retire`.

## Decisiones que se toman en la fase

- Destino y forma del despliegue, y si la API se expone fuera de local. **Decidido en el [ADR 0013](../adr/0013-local-deployment.md):** en la máquina del autor, con PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo, sin exponer la API. Los datos siguen en la carpeta local `data/`.
- Mecanismo de control de acceso y valores del límite de frecuencia, solo si se expone la API. **No aplica:** la API no se expone ([ADR 0013](../adr/0013-local-deployment.md)).
- Herramientas de trazas y de métricas, con su licencia (CMP-023), y dónde se guardan en local. **Decidido para las trazas el 2026-12-12:** código propio del repositorio que escribe un objeto JSON por línea con la biblioteca estándar, sin dependencia nueva (CMP-023). Destino `data/traces/queries.jsonl`, relativo al directorio de trabajo. No se envían a ningún servicio externo. La herramienta del router sigue en F7. **Decidido para las métricas el 2026-12-12:** se calculan a partir de las trazas, sin dependencia nueva ni licencia que revisar (CMP-023), y sus datos se guardan en las propias trazas. Se consultan con un script local, [query_metrics.py](../../scripts/query_metrics.py), que no guarda ni envía el resultado. El comando y lo que cuenta cada métrica están en [COMMANDS.md](../COMMANDS.md), sección «Métricas de operación».
- Si las trazas guardan el texto de la pregunta o de la respuesta. **Decidido el 2026-12-12:** no se guarda el texto de la pregunta ni el de la respuesta. La línea registra metadatos: resultado de la petición (`status`), fuentes recuperadas sin `content`, versiones de los modelos cuando se usaron, tipo de respuesta, motivo de abstención, tokens de generación y latencia de `retrieval` y `generation`. De una petición rechazada con HTTP 422 solo se guardan la fecha y `status`, que distingue la pregunta demasiado larga de los demás rechazos. Guardar consultas activaría la revisión de [DPIA.md](../compliance/DPIA.md), sección 8, y el detector de F8 no detecta un nombre suelto sin contexto ([007](007-guardrails.md)).
- Cuánto tiempo se conservan las trazas y las métricas. **Decidido para las trazas el 2026-12-12:** se conservan hasta que el humano las borra a mano. F9 no añade caducidad, rotación ni borrado automático. **Decidido para las métricas el 2026-12-12:** la misma conservación, porque se calculan a partir de las trazas. Al borrar las trazas se pierden sus métricas.
- Forma de los datos sintéticos y del script que los genera. **Decidido por el humano el 2026-12-12:**
  - **Destino:** una base de datos aparte, `easyoptics_volume`, en el mismo contenedor que la real. [generate_volume_data.py](../../scripts/generate_volume_data.py) solo escribe en una base de datos vacía cuyo nombre termina en `_volume` y es distinto del de la real y del de la de tests. Se crea y se borra a mano; el script no borra nada.
  - **Datos:** vectores sintéticos de 1024 dimensiones y norma 1, agrupados por documento y sección, y texto inventado, con semilla fija. La forma se ajusta con cifras agregadas de la base de datos real, medidas en solo lectura.
  - **Estado:** todos los fragmentos publicados y vigentes, con un modelo activo registrado como `synthetic`.
  - **Índice HNSW:** lo crea la migración del proyecto después de la carga, en un solo proceso y con 3 GB de `maintenance_work_mem` solo en las sesiones del script.
  - **Límites:** 500 fragmentos por documento de media, frente a 129,6 en la base de datos real, y ninguna versión retirada. Las consultas de las pruebas de carga tienen que salir de la misma distribución que los vectores. El detalle, los comandos y las medidas están en [COMMANDS.md](../COMMANDS.md), sección «Datos de volumen».
- Herramienta de las pruebas de carga. **Decidido:** [measure_volume_retrieval.py](../../scripts/measure_volume_retrieval.py) mide `retrieve()` en secuencia, con el embedding real en Ollama y vectores sintéticos de la misma distribución que los datos. No usa una herramienta de carga externa: no se mide concurrencia. Los resultados y el entorno están en [DATA-MODEL.md](../DATA-MODEL.md); el comando, en [COMMANDS.md](../COMMANDS.md), sección «Datos de volumen».
- Si la línea de acceso de uvicorn mantiene la IP del cliente cuando la API se exponga fuera de local. Hoy se escribe en la consola, no se guarda y siempre es `127.0.0.1` (#233). Guardarla activaría la revisión de [DPIA.md](../compliance/DPIA.md), sección 8. **No aplica:** la API no se expone ([ADR 0013](../adr/0013-local-deployment.md)).
- Copias de seguridad de `data/` y de la base de datos. **Decidido por el humano el 2026-12-12:** se hacen a mano en un disco externo, después de cada cambio del corpus y antes de cada actualización, y se guardan las dos últimas comprobadas. No incluyen `.env` ni `data/traces/`, y no se exige cifrar el disco. El riesgo de copia única no se acepta: se mitiga con estas copias ([modelo de amenazas](../security/THREAT-MODEL.md), sección 12). El procedimiento está en [COMMANDS.md](../COMMANDS.md#copias-de-seguridad).
- Si la API arranca sola con el equipo, y qué rama sigue el despliegue. **Decidido por el humano el 2026-12-12:** la API se arranca a mano y el despliegue sigue `staging` ([COMMANDS.md](../COMMANDS.md#despliegue)).

## Issues

Se crean en GitHub al empezar F9, en su milestone. Las marcadas como «conditional» no se crean, porque el [ADR 0013](../adr/0013-local-deployment.md) no expone la API ni saca el sistema de la máquina.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 008 at the start of F9 | docs | Revisar este documento con lo aprendido en F8 y con F6 y F7 pospuestas, y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add deployment ADR | docs | ADR del destino y la forma del despliegue | HU-008-01 | 1 |
| 3 | Review threat model for deployment | docs | Revisión del [modelo de amenazas](../security/THREAT-MODEL.md) por el disparador del despliegue | HU-008-01 | 2 |
| 4 | Add query tracing | feat | Trazas locales con fuentes, versiones, tipo de respuesta, motivo de abstención, tokens y latencia, con test de que no contienen datos personales ni secretos | HU-008-02 | 1 |
| 5 | Add operational metrics | feat | Métricas locales de latencia, errores, consumo y límites alcanzados | HU-008-03 | 4 |
| 6 | Add synthetic volume data generator | test | Script que genera datos sintéticos al volumen de NFR-003 y NFR-004 en una base de datos aparte | HU-008-04 | 1 |
| 7 | Add retrieval load tests | test | Pruebas de NFR-003, NFR-004 y NFR-006 con resultados y entorno anotados | HU-008-04 | 6 |
| 8 | Deploy EasyOptics | chore | Despliegue según el ADR y comandos en [COMMANDS.md](../COMMANDS.md) | HU-008-05 | 3 |
| 9 | Add access control and rate limiting (conditional) | feat | **No se crea.** Control de acceso y límite de frecuencia delante de la API, con tests | HU-008-05 | 3 |
| 10 | Add data storage evolution ADR (conditional) | docs | **No se crea.** ADR nuevo sobre el almacenamiento de datos ([ADR 0011](../adr/0011-data-storage-location.md)) | HU-008-01 | 2 |
| 11 | Complete the system card | docs | [SYSTEM-CARD.md](../SYSTEM-CARD.md) con capacidades, limitaciones, riesgos y resultados de la evaluación | HU-008-06 | 7 |
| 12 | Check pre-service requirements | docs | Comprobación de CMP-008, CMP-009 y CMP-019, con el resultado en HU-008-06 | HU-008-06 | 11 |
| 13 | Review AI Act and data protection analyses | docs | Revisión de [AI-ACT.md](../compliance/AI-ACT.md) y [DPIA.md](../compliance/DPIA.md) antes de la puesta en servicio (CMP-011) | HU-008-06 | 12 |
| 14 | Close phase F9 in roadmap | docs | Comprobar el criterio de salida de F9 y actualizar ROADMAP.md | Todas | 5, 8 y 13 |

## Fuera de alcance

- La puesta en servicio en sí: la decide el humano después de cerrar F9.
- Interfaz de usuario: no hay ninguna prevista (decisión de #39).
- Router y registro de la herramienta usada en cada consulta: F7, fase futura (#223).
- Uso por terceros, varios usuarios o actividad comercial: son disparadores de revisión de [AI-ACT.md](../compliance/AI-ACT.md), [DPIA.md](../compliance/DPIA.md) y [MDR.md](../compliance/MDR.md) y exigen su propia issue.
- Proveedores externos de modelos: exigen su propio ADR ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).
