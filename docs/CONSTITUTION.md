# Constitución de EasyOptics

- **Versión:** 2.0.0
- **Fecha:** 2026-12-11

Estos son los principios no negociables de EasyOptics. Obligan a todas las personas y a todos los agentes de IA que trabajan en el proyecto, y también al asistente que resulta de él. Si una tarea choca con un artículo, la tarea se detiene y se pregunta al humano. Un artículo solo cambia mediante una enmienda (ver [Gobernanza](#gobernanza)).

Cada artículo tiene tres partes: el principio, su justificación y cómo se verifica. Algunos mecanismos de verificación llegan en fases posteriores. Mientras no existen, la verificación es la revisión humana del PR.

## Artículo I. Finalidad prevista limitada

**Principio.** EasyOptics se limita a la finalidad descrita en [docs/INTENDED-PURPOSE.md](INTENDED-PURPOSE.md). Para cambiarla hay que enmendar esta constitución y rehacer los análisis MDR y AI Act.

**Justificación.** La finalidad prevista determina si el sistema es software sanitario y en qué categoría de riesgo entra en el AI Act. Una ampliación sin análisis podría crear obligaciones normativas que el proyecto no cumple.

**Verificación.**
- Revisión humana: el checklist del PR pregunta si el cambio altera la finalidad.
- Desde F4, la evaluación incluye preguntas fuera de la finalidad prevista.

## Artículo II. Fundamentación

**Principio.** Toda afirmación clínica lleva una cita verificable. Sin evidencia suficiente, la respuesta es: «No encuentro evidencia en las fuentes disponibles».

**Justificación.** El usuario es un profesional que tiene que poder comprobar la fuente. Una respuesta sin fuente, o inventada, puede inducir a error en la práctica clínica.

**Verificación.**
- Desde F4, la evaluación mide faithfulness, exactitud de las citas y tasa de abstención correcta.
- Desde F5, tests comprueban que toda respuesta clínica lleva cita y que, sin evidencia, se devuelve el texto literal de este artículo.

## Artículo III. Evaluación primero

**Principio.** Ningún cambio en la recuperación, los prompts o los modelos se fusiona sin pasar la evaluación y sin regresión frente a la línea base.

**Justificación.** Los cambios en un sistema RAG tienen efectos difíciles de prever. Solo una medición sistemática permite saber si un cambio mejora o empeora el sistema.

**Verificación.** Desde F4, un check de CI requerido compara con la línea base y bloquea la fusión si hay regresión. Los umbrales se definen en [EVALUATION.md](EVALUATION.md).

## Artículo IV. Datos estructurados en SQL

**Principio.** Los datos estructurados, como los catálogos de productos, viven en SQL y se consultan con consultas parametrizadas. Nunca se usa text-to-SQL libre.

**Justificación.** Las consultas parametrizadas evitan la inyección SQL y dan resultados exactos y reproducibles. El text-to-SQL libre deja que el LLM genere consultas arbitrarias sobre la base de datos.

**Verificación.**
- Desde F2, Bandit detecta SQL construido con cadenas.
- Desde F6, tests de la herramienta de catálogo.
- Revisión humana.

## Artículo V. Seguridad por diseño

**Principio.** La seguridad se diseña según el OWASP Top 10 for LLM Applications. Los documentos ingeridos y las salidas del LLM se tratan como no confiables.

**Justificación.** Un sistema RAG expone superficies de ataque propias: inyección de prompt directa e indirecta, envenenamiento de datos y manejo inseguro de la salida, entre otras.

**Verificación.**
- Siempre: modelo de amenazas en [security/THREAT-MODEL.md](security/THREAT-MODEL.md).
- Desde F2: gitleaks, pip-audit, Bandit y CodeQL en la CI.
- Desde F4: preguntas adversariales en la evaluación.
- Desde F8: tests de los guardrails.

## Artículo VI. Privacidad desde el diseño

**Principio.** EasyOptics no trata datos personales ni de salud. Los datos identificativos que escriba el usuario se detectan y no se guardan ni se registran.

**Justificación.** La finalidad prevista no necesita datos de pacientes. No tratarlos elimina el riesgo de exponer datos de salud.

**Verificación.**
- Desde F8, tests de detección de PII que comprueban que no queda nada guardado ni en los logs.
- Revisión humana de los logs.

## Artículo VII. Trazabilidad y licencias de las fuentes

**Principio.** Ningún documento entra al corpus sin su entrada en el manifiesto de fuentes. El corpus no se sube a git.

**Justificación.** Cada fuente tiene su licencia y, en su caso, su reserva de minería de textos y datos. Para respetarlas hay que saber de dónde viene cada documento y con qué condiciones se puede usar.

**Verificación.**
- Exclusiones locales de git (`.git/info/exclude`) documentadas en [CONTRIBUTING.md](../CONTRIBUTING.md): `data/` salvo el manifiesto y los secretos.
- Revisión humana de la lista de archivos de cada PR.
- Desde F2, gitleaks.
- Desde F3, la ingesta rechaza todo documento sin entrada en el manifiesto, con su test.

## Artículo VIII. Humano en el bucle

**Principio.** Un agente de IA no fusiona, no hace push a `main` ni a `staging`, no toca secretos y no desactiva checks. Trabaja con el ciclo de entrega de [AGENTS.md](../AGENTS.md): deja la spec, el plan y las tareas en la issue y entrega el trabajo en un PR que revisa el humano. La fusión de `staging` en `main` solo ocurre cuando el humano la pide, y la hace el humano.

**Justificación.** El proyecto se construye con agentes de IA. La supervisión humana es la garantía de que lo que entra en `staging`, y después en `main`, es correcto y está autorizado.

**Verificación.**
- Protección de `main` y de `staging` en GitHub: PR obligatorio y sin push directo, también para administradores.
- Desde F2, un check de CI requerido en `main` rechaza todo PR cuya rama de origen no sea `staging`.
- Revisión humana de la spec en la issue y de cada PR.

## Artículo IX. Fases secuenciales; una issue, una rama y un PR por tarea

**Principio.** Las fases se ejecutan en orden y una fase no empieza hasta que se cierra la anterior. Cada tarea, incluidos los cambios no planificados, tiene su issue, su rama `número-tipo-descripcion` y su PR.

`staging` es la rama de trabajo y de integración. Las ramas de las issues se crean desde `staging` actualizada y su PR se abre contra `staging`. `main` solo recibe la fusión de `staging`, cuando el humano la pide. Ningún PR de una tarea va contra `main`.

**Justificación.** Así cada cambio es pequeño, se puede revisar y queda trazado. El estado del proyecto vive en GitHub y no depende de la conversación con un agente.

**Verificación.**
- Milestones de GitHub y `ROADMAP.md`.
- `staging` es la rama por defecto del repositorio, de modo que los PR la usan como base salvo que se indique otra.
- Revisión humana: el PR incluye «Closes #<número>» y su base es `staging`.
- Desde F2, el check de CI del artículo VIII.

## Artículo X. Arquitectura en capas

**Principio.** El código sigue la arquitectura en capas descrita en [ARCHITECTURE.md](ARCHITECTURE.md). Se aplica YAGNI: no se construye nada que no haga falta todavía.

**Justificación.** Separar las capas permite cambiar el LLM, los embeddings o el almacenamiento sin reescribir el sistema. YAGNI mantiene el código pequeño y revisable.

**Verificación.**
- Revisión humana.
- Desde F2, un test de dependencias entre capas. La herramienta concreta se decide en F2.

## Artículo XI. Calidad como puerta

**Principio.** Desde la Fase 2, los tests, el tipado, el lint y el escaneo de seguridad bloquean la fusión.

**Justificación.** Las puertas automáticas detectan errores que la revisión humana puede pasar por alto, y son iguales para todos los agentes.

**Verificación.** Desde F2, checks requeridos en `main`: tests, mypy, Ruff y escaneo de seguridad.

## Artículo XII. Independencia del agente de IA

**Principio.** [AGENTS.md](../AGENTS.md) es la referencia común para cualquier agente y recoge las reglas propias del proyecto. El ciclo de entrega de las tareas lo define el paquete [delivery-workflow](https://github.com/venturars/delivery-workflow), con su versión fijada en el repositorio. Solo trabajan en el proyecto los agentes que admite ese paquete: Claude Code, Cursor, Codex y opencode.

**Justificación.** Un solo ciclo, versionado y común a todos los agentes admitidos, permite cambiar de agente entre tareas sin perder reglas ni contexto. Las reglas críticas se siguen haciendo cumplir con git y CI, no con funciones de un agente.

**Verificación.** Revisión humana. Los adaptadores de cada agente (por ejemplo, `CLAUDE.md`) solo remiten a `AGENTS.md`. La versión del paquete solo cambia en su propia issue.

## Artículo XIII. Datos escalables y trazables

**Principio.** Añadir una categoría, un fabricante, un mercado o miles de productos o documentos se hace con datos y esquemas nuevos, no con cambios de arquitectura ni de código del router. Toda fila del catálogo y todo fragmento del corpus guarda su fuente, su versión, su mercado y su estado de revisión. La ingesta es incremental e idempotente.

**Justificación.** Los catálogos actuales solo son el arranque. Si el modelo de datos no está preparado para crecer, cada ampliación obligaría a rehacer el sistema.

**Verificación.**
- Desde F3 y F6, tests de idempotencia de la ingesta y del esquema. El esquema exige fuente, versión, mercado y estado de revisión.
- Desde F9, pruebas de carga contra los objetivos de [DATA-MODEL.md](DATA-MODEL.md).

## Artículo XIV. Nada inventado

**Principio.**
- **En el desarrollo,** ningún agente escribe un dato, una cifra, una referencia legal, un parámetro o una decisión sin fuente o sin confirmación humana. Toda duda se convierte en pregunta y el trabajo se detiene hasta tener respuesta.
- **En el producto,** el asistente solo afirma lo que está en sus fuentes (artículo II) y nunca completa un parámetro del catálogo que no esté publicado.

**Justificación.** Un dato inventado en la documentación o en el producto es indistinguible de uno verificado y puede propagarse sin que nadie lo detecte.

**Verificación.**
- Revisión humana de cada spec y de cada PR.
- En el producto, la misma verificación que el artículo II, más tests que comprueban que el catálogo no devuelve parámetros no publicados (desde F6).

## Datos personales

Este análisis no constituye asesoramiento jurídico.

- **Rol en el tratamiento:** responsable. El responsable es el autor del proyecto, titular del repositorio (usuario de GitHub `RaulSantamaria1994`).
- **Interesados:** los profesionales que usan la herramienta.
- **Categorías especiales de datos:** no. Se prohíbe introducir datos de pacientes (ver [docs/INTENDED-PURPOSE.md](INTENDED-PURPOSE.md), CMP-005).
- **Estado de la DPIA:** no es obligatoria con la finalidad y los hechos actuales. La justificación y los disparadores de revisión están en [compliance/DPIA.md](compliance/DPIA.md).

## Gobernanza

- **Versionado semántico** de esta constitución:
  - **MAJOR** si se elimina un artículo o se cambia su sentido.
  - **MINOR** si se añade un artículo o se amplía uno de forma sustancial.
  - **PATCH** si solo se aclara la redacción.
- **Enmiendas.** Cada enmienda va en su propia issue `docs` titulada «Amend constitution: …». Explica qué cambia y por qué, y la aprueba el humano al fusionar su PR.
- **Registro de cambios.** Cada enmienda añade una entrada al registro de cambios de este documento con la versión, la fecha y un resumen.

## Registro de cambios

| Versión | Fecha | Cambio |
|---|---|---|
| 1.0.0 | 2026-12-03 | Versión inicial (#7). |
| 1.0.1 | 2026-12-03 | PATCH: enlace a `AGENTS.md` en el artículo XII (#9). |
| 1.1.0 | 2026-12-03 | MINOR: rama de integración `staging` en los artículos VIII y IX (#11). |
| 1.1.1 | 2026-12-03 | PATCH: la verificación del artículo VII usa exclusiones locales en lugar de `.gitignore` (#14). |
| 1.1.2 | 2026-12-03 | PATCH: estado de la DPIA y enlace a su análisis (#17). |
| 1.1.3 | 2026-12-03 | PATCH: enlaces a la arquitectura y al modelo de datos en los artículos X y XIII (#21). |
| 1.1.4 | 2026-12-04 | PATCH: enlaces al plan de evaluación y al modelo de amenazas en los artículos III y V (#32). |
| 2.0.0 | 2026-12-11 | MAJOR: el ciclo de entrega pasa a ser el paquete delivery-workflow. El agente ya no espera el visto bueno al plan antes de trabajar (artículo VIII) y solo trabajan los agentes que admite el paquete (artículo XII) (#245). |
