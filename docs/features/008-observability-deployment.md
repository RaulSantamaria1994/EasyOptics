# 008. Observabilidad y despliegue

- **Fase:** F9 ([milestone F9 Observabilidad](https://github.com/RaulSantamaria1994/EasyOptics/milestone/10)).
- **Estado del documento:** Aprobado.

## Objetivo

Operar EasyOptics con visibilidad y comprobar que cumple los objetivos de volumen, que es el objetivo de F9 en [ROADMAP.md](../../ROADMAP.md). Al terminar, hay trazas y métricas, las pruebas de carga cumplen los objetivos de [DATA-MODEL.md](../DATA-MODEL.md) y el sistema está desplegado.

El alcance lo confirmó el humano en la issue #55:

- **Despliegue.** Este documento parte de un despliegue en la máquina del autor, con Docker Compose y sin exponer la API fuera de local, coherente con los modelos locales ([ADR 0006](../adr/0006-llm-provider-abstraction.md)) y con un único usuario. El ADR de despliegue de F9 lo confirma o lo cambia. Las issues de control de acceso, límite de frecuencia y almacenamiento de datos son condicionales: solo se crean si ese ADR decide exponer la API o sacar el sistema de la máquina.
- **Trazas y métricas.** Se guardan en local y no se envían a ningún servicio externo. Enviarlas fuera, o guardar direcciones IP u otros identificadores, activaría la revisión de [DPIA.md](../compliance/DPIA.md), sección 8.
- **Pruebas de carga.** Usan datos sintéticos generados por un script del repositorio, en una base de datos aparte, sin mezclarlos con los datos reales y sin subirlos a git. El entorno de medida se anota junto a los resultados.
- **Puesta en servicio.** F9 deja comprobados los requisitos previos a la primera puesta en servicio y hace las revisiones que dispara. Empezar a usar EasyOptics en la práctica profesional lo decide el humano después de cerrar F9, sin issue.

## Requisitos que cubre

| ID | Qué cubre esta funcionalidad |
|---|---|
| NFR-001, NFR-002 | Pruebas de carga del catálogo con 10 000 productos publicados y 1 000 000 de filas de disponibilidad ([DATA-MODEL.md](../DATA-MODEL.md)) |
| NFR-003, NFR-004 | Pruebas de carga del corpus con 1 000 documentos y 500 000 fragmentos con embedding |
| NFR-005 | Latencia p95 de la búsqueda en catálogo, sin LLM, con el volumen de NFR-001 y NFR-002 |
| NFR-006 | Latencia p95 de la recuperación, híbrida y con reranker, sin generación, con el volumen de NFR-003 y NFR-004 |
| SEC-001 | La API sigue solo en local. Si el ADR de despliegue decide exponerla, antes se pone un control de acceso delante, con límite de frecuencia (T-01) |
| SEC-008 | Las trazas registran las fuentes recuperadas y la versión de los modelos, sin secretos ni texto que no haya pasado la detección de datos personales (T-08, T-16). La parte de los logs es de 007 |
| CMP-010 | [SYSTEM-CARD.md](../SYSTEM-CARD.md) documenta las capacidades, las limitaciones y los riesgos conocidos del sistema y del modelo elegido antes de la puesta en servicio ([AI-ACT.md](../compliance/AI-ACT.md)) |

Además, esta funcionalidad comprueba antes de la puesta en servicio lo que dejaron otras: CMP-008 y CMP-009 ([004](004-guideline-qa.md)) y CMP-019 ([002](002-source-ingestion.md)).

## Historias de usuario

### HU-008-01. Decidir el despliegue

Como mantenedor, quiero decidir el despliegue en un ADR y revisar los documentos que ese cambio dispara para que el despliegue no deje riesgos sin analizar (SEC-001, SEC-012).

**Criterios de aceptación:**

- [ ] Un ADR decide dónde y cómo se despliega EasyOptics y si la API se expone fuera de local.
- [ ] El [modelo de amenazas](../security/THREAT-MODEL.md) se revisa en su propia issue, porque decidir el despliegue es un disparador de su sección 11.
- [ ] Si el ADR decide sacar el sistema de la máquina, un ADR nuevo decide la evolución del almacenamiento de datos ([ADR 0011](../adr/0011-data-storage-location.md)).

### HU-008-02. Trazar cada consulta

Como mantenedor, quiero una traza de cada consulta con las fuentes recuperadas, la herramienta usada, las versiones de los modelos, los tokens y la latencia para poder reconstruir qué produjo una respuesta (SEC-008, T-16).

**Criterios de aceptación:**

- [ ] Cada traza registra las fuentes recuperadas, la herramienta, las versiones de los modelos, los tokens y la latencia de cada paso.
- [ ] Las trazas no contienen secretos ni texto que no haya pasado la detección de datos personales, y un test lo comprueba (T-08).
- [ ] Las trazas se guardan en local y no se envían a ningún servicio externo.
- [ ] El humano revisa una muestra de trazas reales y deja constancia en el PR.

### HU-008-03. Medir la operación

Como mantenedor, quiero métricas de latencia, errores, consumo y límites alcanzados para saber cómo se comporta el sistema en uso.

**Criterios de aceptación:**

- [ ] Hay métricas de latencia por paso, errores, tokens consumidos y peticiones cortadas por los límites de SEC-002.
- [ ] Las métricas se guardan en local y no contienen datos personales.

### HU-008-04. Comprobar los objetivos de volumen

Como mantenedor, quiero pruebas de carga con datos sintéticos al volumen de los objetivos para saber si el sistema los cumple (NFR-001 a NFR-006, artículo XIII de la [constitución](../CONSTITUTION.md)).

**Criterios de aceptación:**

- [ ] Un script del repositorio genera datos sintéticos al volumen de NFR-001 a NFR-004 en una base de datos aparte. Los datos generados no se suben a git.
- [ ] Las pruebas miden la latencia p95 de la búsqueda en catálogo (NFR-005) y de la recuperación (NFR-006).
- [ ] Los resultados se anotan con el entorno de medida, hardware y configuración ([DATA-MODEL.md](../DATA-MODEL.md)).
- [ ] Si un objetivo no se cumple, se abre una issue para ajustar los índices, por ejemplo la columna `numrange` con GiST del [ADR 0008](../adr/0008-structured-power-ranges.md) o los parámetros de HNSW ([ADR 0001](../adr/0001-pgvector-over-dedicated-vector-db.md)).

### HU-008-05. Desplegar

Como mantenedor, quiero desplegar EasyOptics según el ADR para usarlo de forma estable.

**Criterios de aceptación:**

- [ ] El sistema arranca con la configuración del ADR, con los secretos solo en el entorno (SEC-010).
- [ ] La API y el servicio de modelos siguen escuchando solo en local, salvo que el ADR decida otra cosa (SEC-001, SEC-013).
- [ ] Si el ADR decide exponer la API, antes hay un control de acceso y un límite de frecuencia delante, con tests (issue condicional).
- [ ] [COMMANDS.md](../COMMANDS.md) recoge cómo arrancar, parar y actualizar el despliegue.

### HU-008-06. Dejar lista la puesta en servicio

Como mantenedor, quiero comprobar los requisitos previos a la primera puesta en servicio y hacer las revisiones que dispara para poder decidir el primer uso profesional con todo cumplido ([AI-ACT.md](../compliance/AI-ACT.md), sección 10, y [COPYRIGHT.md](../compliance/COPYRIGHT.md)).

**Criterios de aceptación:**

- [ ] [SYSTEM-CARD.md](../SYSTEM-CARD.md) documenta las capacidades, las limitaciones y los riesgos conocidos del sistema y del modelo elegido, y recoge los resultados de la evaluación (CMP-010).
- [ ] Se comprueba que se cumplen CMP-008 y CMP-009.
- [ ] El listado de fuentes no comerciales de 002 no muestra ninguna con contenido publicado, salvo las que tienen permiso o un análisis aprobado (CMP-019).
- [ ] El análisis del AI Act y el de protección de datos se revisan en su propia issue (CMP-011).

## Decisiones que se toman en la fase

- Destino y forma del despliegue, y si la API se expone fuera de local.
- Mecanismo de control de acceso y valores del límite de frecuencia, solo si se expone la API.
- Herramientas de trazas y de métricas, con su licencia (CMP-023), y dónde se guardan en local.
- Cuánto tiempo se conservan las trazas y las métricas.
- Forma de los datos sintéticos y del script que los genera.
- Herramienta de las pruebas de carga.
- Si la línea de acceso de uvicorn mantiene la IP del cliente cuando la API se exponga fuera de local. Hoy se escribe en la consola, no se guarda y siempre es `127.0.0.1` (#233). Guardarla activaría la revisión de [DPIA.md](../compliance/DPIA.md), sección 8.

## Issues

Se crean en GitHub al empezar F9, en su milestone. Las marcadas como «conditional» solo se crean si el ADR de despliegue decide exponer la API o sacar el sistema de la máquina.

| # | Título (inglés) | Tipo | Alcance | Historias | Depende de |
|---|---|---|---|---|---|
| 1 | Review feature document 008 at the start of F9 | docs | Revisar este documento con lo aprendido en F8 y pasarlo a «Actualizado al empezar la fase» | Todas | — |
| 2 | Add deployment ADR | docs | ADR del destino y la forma del despliegue | HU-008-01 | 1 |
| 3 | Review threat model for deployment | docs | Revisión del [modelo de amenazas](../security/THREAT-MODEL.md) por el disparador del despliegue | HU-008-01 | 2 |
| 4 | Add query tracing | feat | Trazas locales con fuentes, herramienta, versiones, tokens y latencia, con test de que no contienen datos personales ni secretos | HU-008-02 | 1 |
| 5 | Add operational metrics | feat | Métricas locales de latencia, errores, consumo y límites alcanzados | HU-008-03 | 4 |
| 6 | Add synthetic volume data generator | test | Script que genera datos sintéticos al volumen de NFR-001 a NFR-004 en una base de datos aparte | HU-008-04 | 1 |
| 7 | Add catalog load tests | test | Pruebas de NFR-001, NFR-002 y NFR-005 con resultados y entorno anotados | HU-008-04 | 6 |
| 8 | Add retrieval load tests | test | Pruebas de NFR-003, NFR-004 y NFR-006 con resultados y entorno anotados | HU-008-04 | 6 |
| 9 | Deploy EasyOptics | chore | Despliegue según el ADR y comandos en [COMMANDS.md](../COMMANDS.md) | HU-008-05 | 3 y, si existe, 10 |
| 10 | Add access control and rate limiting (conditional) | feat | Control de acceso y límite de frecuencia delante de la API, con tests | HU-008-05 | 3 |
| 11 | Add data storage evolution ADR (conditional) | docs | ADR nuevo sobre el almacenamiento de datos ([ADR 0011](../adr/0011-data-storage-location.md)) | HU-008-01 | 2 |
| 12 | Complete the system card | docs | [SYSTEM-CARD.md](../SYSTEM-CARD.md) con capacidades, limitaciones, riesgos y resultados de la evaluación | HU-008-06 | 7, 8 |
| 13 | Check pre-service requirements | docs | Comprobación de CMP-008, CMP-009 y CMP-019, con el resultado en la issue | HU-008-06 | 12 |
| 14 | Review AI Act and data protection analyses | docs | Revisión de [AI-ACT.md](../compliance/AI-ACT.md) y [DPIA.md](../compliance/DPIA.md) antes de la puesta en servicio (CMP-011) | HU-008-06 | 13 |
| 15 | Close phase F9 in roadmap | docs | Comprobar el criterio de salida de F9 y actualizar ROADMAP.md | Todas | 5, 9, 14 y, si existen, 10 y 11 |

## Fuera de alcance

- La puesta en servicio en sí: la decide el humano después de cerrar F9.
- Interfaz de usuario: no hay ninguna prevista (decisión de #39).
- Uso por terceros, varios usuarios o actividad comercial: son disparadores de revisión de [AI-ACT.md](../compliance/AI-ACT.md), [DPIA.md](../compliance/DPIA.md) y [MDR.md](../compliance/MDR.md) y exigen su propia issue.
- Proveedores externos de modelos: exigen su propio ADR ([ADR 0006](../adr/0006-llm-provider-abstraction.md)).
