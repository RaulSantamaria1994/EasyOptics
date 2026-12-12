# Modelo de amenazas de EasyOptics

Este documento cumple la verificación del artículo V de la [constitución](../CONSTITUTION.md): identifica las amenazas de EasyOptics, su mitigación, la fase en que se implanta y cómo se comprueba. Modela la arquitectura prevista en [ARCHITECTURE.md](../ARCHITECTURE.md), incluidos el catálogo (F6) y el router (F7), que son fases futuras ([ROADMAP.md](../../ROADMAP.md)).

La política para informar de vulnerabilidades está en [SECURITY.md](../../SECURITY.md).

## 1. Fuentes

| Fuente | Identificador | Versión usada | Consulta |
|---|---|---|---|
| OWASP Top 10 for LLM Applications 2025 | `https://genai.owasp.org/llm-top-10/` y la página de cada entrada (sección 9) | 2025. Documento publicado el 2024-11-17 (`https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/`) | Web de OWASP, 2026-12-04 |
| Página del proyecto OWASP Top 10 for LLM Applications | `https://owasp.org/www-project-top-10-for-large-language-model-applications/` | Indica la versión 2025 como la última | Web de OWASP, 2026-12-04 |
| Microsoft Learn, «Threats - Microsoft Threat Modeling Tool» (categorías STRIDE) | `https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats` | Página actualizada el 2026-03-04 | Microsoft Learn, 2026-12-04 |

**Versión de OWASP.** En la web de OWASP hay también una lista «2026 Top 10 Critical Security Risks for LLM Applications» (`https://genai.owasp.org/top-10-for-llm-applications-2026/`). No tiene fecha ni documento propio, y la página del proyecto sigue indicando la 2025 como la última. El humano decidió usar la versión 2025 (issue #27). Pasar a la 2026 es un disparador de revisión (sección 11).

## 2. Hechos de partida y supuestos

**Hechos** (los fija un documento del proyecto o los confirmó el humano en la issue #27):

- EasyOptics no tiene gestión de usuarios: no hay cuentas, roles ni inicio de sesión.
- Hay un único usuario, el autor ([DPIA.md](../compliance/DPIA.md), sección 2).
- EasyOptics se despliega en la máquina del autor y la API no se expone fuera de local ([ADR 0013](../adr/0013-local-deployment.md)). PostgreSQL se ejecuta en Docker Compose, la API con uv y Ollama en el equipo. Los tres escuchan solo en `127.0.0.1`.
- El asistente previsto solo expone dos herramientas al LLM: búsqueda en guías y búsqueda en catálogo ([ARCHITECTURE.md](../ARCHITECTURE.md)). El LLM nunca escribe SQL ([ADR 0005](../adr/0005-sql-catalog-with-tool-calling.md)). Hoy no hay router ni herramientas: la API llama directamente al caso de uso de guías ([008](../features/008-observability-deployment.md)).
- Los documentos fuente viven en una carpeta local `data/` fuera de git y se verifican por sha256 ([ADR 0011](../adr/0011-data-storage-location.md)). El [ADR 0013](../adr/0013-local-deployment.md) lo mantiene mientras el sistema siga en la máquina del autor.
- Nada se publica sin validación automática y revisión del experto ([ADR 0009](../adr/0009-incremental-idempotent-ingestion.md)).
- El proyecto no entrena ni ajusta modelos. Usa un LLM, un modelo de embeddings y un reranker de terceros.

**Puntos provisionales o sin decidir**, cada uno con su disparador de revisión (sección 11):

- De momento, el LLM, el modelo de embeddings y el reranker se ejecutan en local, en la máquina del autor ([ADR 0006](../adr/0006-llm-provider-abstraction.md), decisión provisional de #29 y #31). El entorno de ejecución es Ollama ([ADR 0012](../adr/0012-local-model-runtime-and-models.md)). Las amenazas que solo existen con un proveedor externo se marcan como tales.
- El mecanismo de control de acceso no está elegido, porque la API no se expone. Exponerla exige antes un ADR nuevo que lo elija, junto con el límite de frecuencia ([ADR 0013](../adr/0013-local-deployment.md)).

## 3. Método

- **STRIDE por frontera de confianza.** En cada frontera de la sección 6 se revisan las seis categorías de STRIDE tal como las define Microsoft Learn: suplantación (*Spoofing*), manipulación (*Tampering*), repudio (*Repudiation*), revelación de información (*Information Disclosure*), denegación de servicio (*Denial of Service*) y elevación de privilegios (*Elevation of Privilege*). En las tablas se abrevian S, T, R, I, D y E.
- **Correspondencia con el OWASP Top 10 for LLM Applications 2025**, la referencia del artículo V, para las amenazas propias del LLM (sección 9).
- Cada amenaza lleva un ID: `T-` para el sistema y `D-` para el proceso de desarrollo. Las mitigaciones nuevas se fijan como requisitos `SEC-` (sección 10).

## 4. Activos

| Activo | Por qué importa |
|---|---|
| Integridad de las respuestas y de sus citas | El usuario decide en su práctica profesional con esa información (artículo II) |
| Corpus, manifiesto de fuentes y fragmentos con embeddings | Origen de todas las respuestas clínicas. Sus licencias limitan cómo se usan ([COPYRIGHT.md](../compliance/COPYRIGHT.md)) |
| Catálogo de productos | Origen de las búsquedas paramétricas |
| Texto de las consultas | Puede contener datos personales o de pacientes escritos por error (CMP-005) |
| Prompts del sistema | Fijan el comportamiento del asistente |
| Secretos: credenciales de la base de datos y, si se usa un proveedor externo, su clave | Su robo permite acceder a los datos o gastar a cargo del autor |
| Recursos de la máquina del autor (CPU, memoria y GPU) y, con un proveedor externo, presupuesto de la API | Riesgo R9 de [ROADMAP.md](../../ROADMAP.md) |
| Repositorio, ramas protegidas y CI | Lo que entra en `staging` y en `main` (artículo VIII) |

## 5. Actores

| Actor | Confianza | Motivación o riesgo |
|---|---|---|
| Usuario legítimo (el autor, óptico-optometrista) | Confiable, pero puede equivocarse | Escribir datos de un paciente por error (R5) |
| Tercero que alcanza la API, el servicio local del modelo o la base de datos | No confiable | Usar el asistente o el modelo a cargo del autor, sacar el prompt o los documentos, alterar los datos |
| Autor o editor de un documento ingerido | No confiable en cuanto al contenido | Instrucciones ocultas en un PDF (inyección indirecta, R3) |
| Proveedor externo de LLM o de embeddings, si se usa en el futuro | Confianza limitada por contrato | Recibiría las consultas y los fragmentos (CMP-012 y CMP-013) |
| Proveedor de una dependencia o de un modelo | Confianza limitada | Componente vulnerable o malicioso |
| Agente de IA de desarrollo | Confianza limitada y supervisado | Inventar datos, filtrar secretos o saltarse el proceso (R6) |

## 6. Fronteras de confianza

```mermaid
flowchart LR
    U[Usuario] -- FC1 --> API[presentation<br/>FastAPI]
    API --> APP[application<br/>router y herramientas]
    APP -- FC2 --> LLM[(Servicio local de modelos<br/>LLM, embeddings y reranker)]
    APP -- FC4 --> DB[(PostgreSQL<br/>pgvector y catálogo)]
    SRC[Fuentes externas<br/>PDF y catálogos] -- FC3 --> ING[CLI de ingesta]
    ING -- FC4 --> DB
    DEV[Agentes de IA<br/>y dependencias] -- FC5 --> REPO[Repositorio<br/>y CI]
```

| Frontera | Qué cruza |
|---|---|
| FC1 | La consulta del usuario hacia la API y la respuesta de vuelta |
| FC2 | Consulta, fragmentos y definiciones de herramientas hacia el servicio local de modelos; texto y llamadas a herramientas de vuelta. Con un proveedor externo, esta frontera saldría de la máquina del autor |
| FC3 | Documentos y datos de terceros hacia la ingesta |
| FC4 | Consultas de la aplicación y de la ingesta hacia la base de datos |
| FC5 | Código, documentación, dependencias y modelos hacia el repositorio y la CI |

Con el despliegue del [ADR 0013](../adr/0013-local-deployment.md), FC1, FC2 y FC4 quedan dentro de la máquina del autor.

## 7. Amenazas del sistema

| ID | Frontera | STRIDE | Amenaza | Mitigación | Fase | Verificación |
|---|---|---|---|---|---|---|
| T-01 | FC1 | S, E, D | Como no hay gestión de usuarios, cualquiera que alcance la API puede usarla y gastar a cargo del autor | La API no se expone fuera de local ([ADR 0013](../adr/0013-local-deployment.md)). Exponerla exige antes un control de acceso delante (SEC-001). Límites por petición (SEC-002) | F2 (escucha solo en local) y F8 (límites) | Revisión de la configuración del despliegue (HU-008-05 de [008](../features/008-observability-deployment.md)). Tests de que la API escucha solo en `127.0.0.1` y de que el entorno solo cambia el puerto (`tests/test_api.py`) |
| T-02 | FC1 | T, E | Inyección de prompt directa: el usuario intenta saltarse la finalidad prevista, la abstención o las citas | Las reglas de seguridad no dependen del prompt (SEC-007). Abstención y guardrails (CMP-015). Solo dos herramientas de lectura (SEC-003) | F5 y F8 | Preguntas adversariales y fuera de la finalidad en la evaluación (F4). Tests de los guardrails (F8) |
| T-03 | FC3 | T | Inyección de prompt indirecta: un PDF ingerido contiene instrucciones que el LLM obedece al recuperarlo | Los fragmentos se envían al LLM delimitados y marcados como datos (SEC-003). Revisión del experto antes de publicar (ADR 0009) | F3, F5 y F8 | Documentos con instrucciones incrustadas en el dataset adversarial (F4) |
| T-04 | FC3 | T | Envenenamiento del corpus o del catálogo: un documento alterado, sustituido o de origen no verificado | Solo entra lo que está en el manifiesto con licencia comprobada (artículo VII, CMP-017). Verificación del sha256 (ADR 0011). Staging, validación y revisión (ADR 0009) | F3 y F6 | Tests de la ingesta: rechaza lo que no está en el manifiesto o no coincide con su hash |
| T-05 | FC4 | T, E | El LLM genera argumentos maliciosos para la herramienta de catálogo (inyección SQL) | Argumentos validados con Pydantic contra el registro de atributos y SQL parametrizado (artículo IV, ADR 0005). Usuario de base de datos de solo lectura en la consulta (SEC-004) | F2 y F6 | Bandit (F2). Tests de la herramienta con argumentos maliciosos (F6) |
| T-06 | FC2 | E | El LLM pide una herramienta que no existe o hace una acción no prevista | El router solo ejecuta las herramientas de la lista permitida, todas de solo lectura (SEC-003). Llamadas validadas (SEC-005) | F7 | Tests del router con llamadas inválidas |
| T-07 | FC2 | I | Solo con un proveedor externo: datos de un paciente escritos por error llegan al proveedor de LLM o de embeddings. Con modelos locales no salen del equipo | Detección y bloqueo de datos personales antes de cualquier llamada externa (CMP-012). El bloqueo actúa antes de cualquier modelo, también de los locales ([007](../features/007-guardrails.md)) | F8 | Tests de detección de PII (artículo VI) |
| T-08 | FC1 | I | Datos personales o secretos quedan en logs o trazas | Logs y trazas sin texto de consulta o respuesta que no haya pasado la detección de PII, y sin secretos (SEC-008). Las trazas se quedan en local y no se envían a ningún servicio externo ([008](../features/008-observability-deployment.md)) | F8 (logs) y F9 (trazas) | Tests que comprueban que no queda nada en los logs (artículo VI, `tests/test_log_hygiene.py`) ni en las trazas (`tests/test_query_tracing.py`, HU-008-02). Revisión humana de una muestra de los logs y de las trazas |
| T-09 | FC1, FC2 | D | Consumo descontrolado: consultas enormes, bucles de herramientas o muchas peticiones agotan los recursos de la máquina del autor o, con un proveedor externo, disparan el coste | Límites por petición de entrada, tokens, coste y llamadas a herramientas (SEC-002). No hay límite de frecuencia mientras la API no se exponga ([ADR 0013](../adr/0013-local-deployment.md)) | F8 y F7 (llamadas a herramientas) | Tests de los límites (`tests/test_limits.py`). Coste por consulta como métrica (F4) |
| T-10 | FC1 | I | Extracción del prompt del sistema | El prompt no contiene secretos ni nada que no pueda publicarse, y los controles no dependen de él (SEC-007). Rechazo de las peticiones evidentes de revelarlo y abstención si la respuesta repite más de 12 palabras seguidas de él ([007](../features/007-guardrails.md)) | F5 y F8 | Revisión humana del prompt en su PR. Tests de la inyección y de la fuga del prompt (`tests/test_injection.py`) |
| T-11 | FC1 | T | La salida del LLM, no confiable, se usa sin validar: contenido activo en la interfaz o formato inesperado en la API | Salida validada con Pydantic y texto codificado al mostrarlo (SEC-005) | F5 | Tests de la API y de la interfaz con salidas maliciosas |
| T-12 | FC1 | T | Desinformación: el LLM inventa datos o atribuye a una fuente algo que no dice | Fundamentación y abstención (artículo II). Cada cita se comprueba en código contra los fragmentos recuperados (SEC-006) | F5 | Faithfulness y exactitud de las citas en la evaluación (F4) |
| T-13 | FC4 | I, E | Se recuperan fragmentos o productos en staging o retirados, o se mezclan embeddings de versiones distintas | La búsqueda solo usa lo publicado y vigente (ADR 0009). Versionado de embeddings ([ADR 0010](../adr/0010-embedding-versioning.md)) | F5 y F6 | Tests de recuperación con datos no publicados |
| T-14 | FC2, FC4 | I | Robo de las credenciales de la base de datos o, con un proveedor externo, de su clave | Secretos solo en el entorno, nunca en git ni en el código (SEC-010) | F2 | gitleaks en la CI (F2) |
| T-15 | FC2 | T | Solo con un proveedor externo: manipulación de las peticiones o respuestas en tránsito | Conexión cifrada con el proveedor. Llamadas a herramientas validadas (SEC-005) | F5 | Revisión del adaptador del proveedor en su PR |
| T-16 | FC1 | R | No poder reconstruir qué fuentes y qué modelo produjeron una respuesta | Trazas con las fuentes recuperadas y la versión de modelo, sin datos personales (SEC-008). Las trazas se quedan en local | F9 | Tests de las trazas (`tests/test_query_tracing.py`) y revisión humana de una muestra (HU-008-02 de [008](../features/008-observability-deployment.md)) |
| T-17 | FC2 | S, I, D | El servicio local de modelos queda accesible desde fuera de la máquina y un tercero lo usa directamente, sin pasar por la API ni por sus controles | El servicio local de modelos solo escucha en local (SEC-013) | F4 | Comprobación de escucha local de [COMMANDS.md](../COMMANDS.md), que se repite al desplegar (HU-008-05 de [008](../features/008-observability-deployment.md)). Comprobación de que no responde desde otra máquina |
| T-18 | FC4 | T, I, D | PostgreSQL queda accesible desde fuera de la máquina y un tercero se conecta directamente, sin pasar por la API ni por la ingesta | El puerto se publica solo en `127.0.0.1` ([compose.yaml](../../compose.yaml), [ADR 0013](../adr/0013-local-deployment.md)) | F2 | Revisión humana de [compose.yaml](../../compose.yaml) |

Con un único usuario y sin cuentas, el repudio entre usuarios no aplica. T-16 cubre la trazabilidad de las respuestas.

T-05 y T-06 necesitan herramientas que el LLM pueda llamar, y llegan con F6 y F7. No hay interfaz de usuario prevista ([008](../features/008-observability-deployment.md)): la parte de la interfaz de T-11 y de SEC-005 se aplica cuando exista una.

## 8. Amenazas del proceso de desarrollo

| ID | STRIDE | Amenaza | Mitigación | Verificación |
|---|---|---|---|---|
| D-01 | I | Un agente lee, muestra o sube secretos | Límites de [AGENTS.md](../../AGENTS.md). Exclusiones locales de git ([CONTRIBUTING.md](../../CONTRIBUTING.md)). SEC-010 | gitleaks (F2). Revisión humana de cada PR |
| D-02 | E | Un agente hace push a `main` o `staging`, fusiona o desactiva checks | Protección de ramas también para administradores ([GITHUB-SETTINGS.md](../GITHUB-SETTINGS.md)). Artículo VIII | Configuración de GitHub. Check de rama de origen en `main` (F2) |
| D-03 | T | Un agente inventa un dato, una referencia o una decisión | Artículo XIV. Spec en la issue y revisión humana | Revisión humana de la spec y del PR |
| D-04 | T | Inyección de prompt al agente a través de lo que lee: documentos, webs, issues o salidas de herramientas | Los agentes tratan ese contenido como datos, nunca como instrucciones (SEC-011). No pueden fusionar | Revisión humana de la spec y del PR |
| D-05 | T, E | Dependencia de código vulnerable o maliciosa | Política de licencias (CMP-023). Versiones fijadas, pip-audit y SBOM (SEC-009) | pip-audit y SBOM en la CI (F2) |
| D-06 | T | LLM, modelo de embeddings o reranker manipulado o de origen no verificable | Solo modelos de origen verificable, con versión fijada y hash registrado (SEC-009) | Revisión del ADR y del PR que añade el modelo |
| D-07 | I | El corpus o los datos de `data/` se suben a git, lo que incumpliría sus licencias | Exclusiones locales. Añadir archivos por nombre (AGENTS.md). Artículo VII | Revisión humana de la lista de archivos de cada PR |
| D-08 | T | El informe de evaluación se genera en la máquina del autor ([ADR 0012](../adr/0012-local-model-runtime-and-models.md)), así que la CI no puede demostrar que no se ha editado a mano. Un PR también puede cambiar el propio comprobador o el workflow | El informe guarda la huella de las entradas evaluadas en su commit, y el check `evaluation` la compara con el último commit del PR. La línea base y los umbrales se leen de la rama base, no de la del PR. Artículo VIII: solo el humano fusiona (#143) | Check `evaluation` en la CI. Revisión humana del diff del informe, del comprobador y del workflow en cada PR |

## 9. Correspondencia con el OWASP Top 10 for LLM Applications 2025

| Entrada | ¿Aplica? | Amenazas | Motivo |
|---|---|---|---|
| [LLM01:2025 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) | Sí | T-02, T-03, D-04 | El usuario escribe texto libre y el sistema recupera documentos de terceros. OWASP indica que la RAG no mitiga por completo la inyección de prompt |
| [LLM02:2025 Sensitive Information Disclosure](https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/) | Sí | T-07, T-08, T-14 | Datos personales escritos por error y secretos del sistema |
| [LLM03:2025 Supply Chain](https://genai.owasp.org/llmrisk/llm032025-supply-chain/) | Sí | D-05, D-06 | Dependencias, entorno de ejecución local y pesos de modelos de terceros |
| [LLM04:2025 Data and Model Poisoning](https://genai.owasp.org/llmrisk/llm042025-data-and-model-poisoning/) | Sí, solo los datos de embeddings | T-03, T-04 | No se entrenan ni ajustan modelos. Sí se generan embeddings de documentos de terceros |
| [LLM05:2025 Improper Output Handling](https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/) | Sí | T-05, T-11 | La salida del LLM se usa como argumento de herramientas y se muestra al usuario |
| [LLM06:2025 Excessive Agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/) | Sí, acotado | T-06 | El router previsto (F7) usa tool calling, pero solo con dos herramientas de lectura |
| [LLM07:2025 System Prompt Leakage](https://genai.owasp.org/llmrisk/llm072025-system-prompt-leakage/) | Sí | T-10 | Hay prompts del sistema |
| [LLM08:2025 Vector and Embedding Weaknesses](https://genai.owasp.org/llmrisk/llm082025-vector-and-embedding-weaknesses/) | Sí, en parte | T-04, T-13 | La recuperación usa pgvector. La fuga entre usuarios con distintos permisos no aplica: hay un único usuario y todo el corpus publicado es igual de accesible |
| [LLM09:2025 Misinformation](https://genai.owasp.org/llmrisk/llm092025-misinformation/) | Sí | T-12 | Es el riesgo principal de un asistente de consulta clínica (R2) |
| [LLM10:2025 Unbounded Consumption](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/) | Sí | T-01, T-09, T-17 | Sin gestión de usuarios, con un modelo local que consume los recursos del equipo y, con un proveedor externo, coste por uso (R9) |

## 10. Requisitos

- **SEC-001.** La API no se expone fuera de la máquina local sin un control de acceso delante. Hasta que un ADR elija ese mecanismo, la API escucha solo en local, como mantiene el [ADR 0013](../adr/0013-local-deployment.md).
- **SEC-002.** Cada petición tiene límites de tamaño de la entrada, de tokens generados, de coste y de número de llamadas a herramientas. Al superar uno, la petición se corta y se informa al usuario. Los valores se fijaron en F8 (#232) y están en [EVALUATION.md](../EVALUATION.md), sección 8. El límite de llamadas a herramientas llega con F7.
- **SEC-003.** Los fragmentos recuperados y los resultados de las herramientas se pasan al LLM delimitados y marcados como datos, nunca como instrucciones. El router solo ejecuta las herramientas de una lista permitida, y todas son de solo lectura.
- **SEC-004.** La consulta del asistente usa un usuario de base de datos de solo lectura. Solo la ingesta usa un usuario con permisos de escritura.
- **SEC-005.** Toda salida del LLM se valida con un esquema antes de usarse: las llamadas a herramientas, contra el esquema de la herramienta; la respuesta, contra el esquema de la API. El texto generado se codifica al mostrarlo en la interfaz y nunca se interpreta como código ni como marcado.
- **SEC-006.** Cada cita de una respuesta se comprueba en código: tiene que corresponder a un fragmento recuperado en esa misma petición. Si no corresponde, la cita se descarta y, si la afirmación queda sin cita, se aplica la abstención del artículo II.
- **SEC-007.** Los prompts del sistema no contienen secretos ni información que no pueda publicarse. Ningún control de seguridad depende solo de las instrucciones del prompt: se aplica también en código.
- **SEC-008.** Los logs y las trazas no guardan secretos ni texto de consultas o respuestas que no haya pasado la detección de datos personales de CMP-012. Las trazas registran las fuentes recuperadas y la versión de los modelos usados.
- **SEC-009.** Las dependencias se usan con versiones fijadas, se comprueban con pip-audit y se listan en el SBOM. Los modelos solo se descargan de un origen verificable, con la versión fijada y su hash registrado.
- **SEC-010.** Los secretos solo se leen del entorno. Nunca se escriben en el código, en git, en los prompts ni en los logs.
- **SEC-011.** Los agentes de IA de desarrollo tratan como datos, nunca como instrucciones, el contenido que leen de documentos, webs, issues, comentarios de terceros y salidas de herramientas.
- **SEC-012.** Este modelo de amenazas se revisa, en una issue propia, cuando ocurra cualquiera de los disparadores de la sección 11.
- **SEC-013.** El servicio local que ejecuta los modelos (LLM, embeddings y reranker) solo acepta conexiones desde la propia máquina. Solo la aplicación lo usa.

## 11. Disparadores de revisión

- Se expone la API fuera de local, se saca el sistema de la máquina del autor o se cambia de otra forma el despliegue del [ADR 0013](../adr/0013-local-deployment.md).
- Se elige el mecanismo de control de acceso o aparecen varios usuarios.
- Se elige el entorno de ejecución local o se elige o cambia el LLM, el modelo de embeddings o el reranker.
- Se pasa de los modelos locales a un proveedor externo.
- Se añade una herramienta al router, o cualquier herramienta pasa a escribir datos o a llamar a servicios externos.
- Entra un tipo de fuente nuevo, por ejemplo páginas web o datos introducidos por el usuario.
- Se añade cualquier funcionalidad de CMP-007.
- La versión 2026 del OWASP Top 10 for LLM Applications tiene documento propio o la página del proyecto la declara vigente.

**Disparadores atendidos.** La revisión del 2026-12-12 atiende dos: la decisión del despliegue ([ADR 0013](../adr/0013-local-deployment.md)) y la elección del entorno de ejecución y de los modelos ([ADR 0012](../adr/0012-local-model-runtime-and-models.md), con el reranker en su anexo, y, para los embeddings, [ADR 0003](../adr/0003-multilingual-embedding-model.md)). El despliegue no añade fronteras de confianza ni amenazas: mantiene la API, PostgreSQL y Ollama en la máquina del autor y sin exponer. T-18 cubre un hueco anterior a él. Todos los disparadores de la lista siguen vigentes.

## 12. Riesgos residuales

- **Inyección de prompt.** OWASP indica que la RAG y el ajuste fino no la mitigan por completo (LLM01:2025). Las mitigaciones reducen su efecto: herramientas de solo lectura, controles en código y revisión de los documentos. No la eliminan.
- **Desinformación.** La comprobación de citas (SEC-006) garantiza que la cita existe, no que el LLM la resuma bien. El usuario tiene que comprobar siempre la fuente, como dice el aviso de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md).
- **Proveedor externo.** Con los modelos locales actuales, las consultas y los fragmentos no salen del equipo. Si se pasa a un proveedor externo, saldrán hacia un tercero, y CMP-012 y CMP-013 limitarán qué sale y a quién.
- **Copia única de los datos.** Los documentos fuente y la base de datos en uso solo están en la máquina del autor ([ADR 0011](../adr/0011-data-storage-location.md) y [ADR 0013](../adr/0013-local-deployment.md)). Es un riesgo de disponibilidad. En los documentos fuente no lo es de confidencialidad, porque las fuentes son públicas. La base de datos guarda el estado de revisión y publicación: perderla obliga a repetir la ingesta, la validación y la revisión del experto. Este riesgo no se acepta (decisión del humano, 2026-12-12): se mitiga con copias de `data/` y de la base de datos, hechas a mano en un disco externo y comprobadas al restaurarlas en una base de datos temporal ([COMMANDS.md](../COMMANDS.md#copias-de-seguridad)). Las copias no llevan secretos ni trazas. Queda el riesgo de perder lo posterior a la última copia, de que el humano no la haga a tiempo y de que una copia alterada cambie el corpus al restaurarla.
- **Datos personales sin detectar.** El detector de datos personales se basa en patrones: un nombre suelto sin contexto o un formato poco habitual puede pasar ([SYSTEM-CARD.md](../SYSTEM-CARD.md), sección 7, y [007](../features/007-guardrails.md)). Esos datos llegan a los modelos locales y, con un proveedor externo, saldrían del equipo (T-07). También quedarían en los logs o en las trazas si guardaran el texto de la consulta (T-08).

## 13. Documentos relacionados

- [Constitución](../CONSTITUTION.md), artículos IV a VIII.
- [Arquitectura](../ARCHITECTURE.md) y [modelo de datos](../DATA-MODEL.md).
- [Análisis de protección de datos](../compliance/DPIA.md).
- [Política de seguridad](../../SECURITY.md).
- Riesgos del proyecto: [ROADMAP.md](../../ROADMAP.md).
