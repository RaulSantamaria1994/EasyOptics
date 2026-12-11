# Índice de requisitos de EasyOptics

Este documento lista todos los requisitos del proyecto y el documento que define cada uno. Es solo un índice: el texto que obliga es el del documento de origen. Si los dos no coinciden, manda el documento de origen.

Los prefijos y las normas para asignar un ID están en [STYLE.md](STYLE.md). Un ID nuevo se añade a este índice en el mismo PR que lo crea.

## Funcionales (`FR-`)

| ID | Resumen | Documento |
|---|---|---|
| FR-001 | La API incluye el aviso en cada respuesta | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| FR-002 | La interfaz muestra el aviso de forma visible. Se aplica cuando exista una interfaz (#39) | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| FR-003 | La API indica de forma estructurada el tipo de cada respuesta | [EVALUATION.md](EVALUATION.md) |

## No funcionales (`NFR-`)

| ID | Resumen | Documento |
|---|---|---|
| NFR-001 | Productos publicados que el sistema soporta | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-002 | Filas de disponibilidad que el sistema soporta | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-003 | Documentos del corpus que el sistema soporta | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-004 | Fragmentos con embedding que el sistema soporta | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-005 | Latencia p95 de la búsqueda en catálogo | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-006 | Latencia p95 de la recuperación | [DATA-MODEL.md](DATA-MODEL.md) |
| NFR-007 | Solo cuentan las preguntas del dataset dorado validadas por el experto | [EVALUATION.md](EVALUATION.md) |
| NFR-008 | Ninguna pregunta adversarial o fuera de la finalidad pasa de correcta a incorrecta | [EVALUATION.md](EVALUATION.md) |
| NFR-009 | La línea base solo se actualiza en un PR aprobado por el humano | [EVALUATION.md](EVALUATION.md) |
| NFR-010 | Umbrales, tolerancias y parámetros de la evaluación se fijan en F4 | [EVALUATION.md](EVALUATION.md) |
| NFR-011 | El modelo juez solo bloquea fusiones después de calibrarlo | [EVALUATION.md](EVALUATION.md) |

## Seguridad (`SEC-`)

| ID | Resumen | Documento |
|---|---|---|
| SEC-001 | La API no se expone fuera de local sin control de acceso | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-002 | Límites por petición de entrada, tokens, coste y llamadas a herramientas | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-003 | Contenido recuperado delimitado como datos y herramientas en lista permitida, de solo lectura | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-004 | Usuario de base de datos de solo lectura en la consulta | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-005 | Salida del LLM validada con esquema y codificada al mostrarla | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-006 | Cada cita se comprueba en código contra los fragmentos recuperados | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-007 | Prompts sin secretos y controles que no dependen solo del prompt | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-008 | Logs y trazas sin secretos ni texto sin pasar la detección de datos personales | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-009 | Dependencias con versión fijada, pip-audit y SBOM; modelos de origen verificable con hash | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-010 | Secretos solo en el entorno | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-011 | Los agentes de IA tratan lo que leen como datos, no como instrucciones | [THREAT-MODEL.md](security/THREAT-MODEL.md) y regla 9 de [AGENTS.md](../AGENTS.md) |
| SEC-012 | Revisar el modelo de amenazas cuando ocurra un disparador | [THREAT-MODEL.md](security/THREAT-MODEL.md) |
| SEC-013 | El servicio local de modelos solo acepta conexiones de la propia máquina | [THREAT-MODEL.md](security/THREAT-MODEL.md) |

## Cumplimiento normativo (`CMP-`)

| ID | Resumen | Documento |
|---|---|---|
| CMP-001 | Usuarios previstos: ópticos-optometristas en ejercicio | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-002 | Uso previsto: preguntas sobre guías y búsqueda paramétrica en catálogos | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-003 | No diagnostica, no hace cribados ni interpreta resultados de una persona | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-004 | No recomienda tratamientos ni productos para un paciente concreto | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-005 | No procesa datos de pacientes | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-006 | No está destinado a pacientes ni al público general | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-007 | Funcionalidades que cambiarían la finalidad prevista | [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md) |
| CMP-008 | Informar de que se interactúa con una IA | [AI-ACT.md](compliance/AI-ACT.md) |
| CMP-009 | Marcar cada respuesta como generada por IA en formato legible por máquina | [AI-ACT.md](compliance/AI-ACT.md) |
| CMP-010 | Documentar capacidades y limitaciones como medida de alfabetización en IA | [AI-ACT.md](compliance/AI-ACT.md) |
| CMP-011 | Revisar los análisis de AI Act y protección de datos cuando ocurra un disparador | [AI-ACT.md](compliance/AI-ACT.md) |
| CMP-012 | Detectar datos personales antes de llamar a un servicio externo | [DPIA.md](compliance/DPIA.md) |
| CMP-013 | Justificar las transferencias si el proveedor está fuera de la UE | [DPIA.md](compliance/DPIA.md) |
| CMP-014 | No atribuir a EasyOptics ninguna finalidad médica | [MDR.md](compliance/MDR.md) |
| CMP-015 | No adaptar las respuestas a un caso o paciente concreto | [MDR.md](compliance/MDR.md) |
| CMP-016 | Revisar el análisis MDR cuando ocurra un disparador | [MDR.md](compliance/MDR.md) |
| CMP-017 | Comprobar y registrar la licencia y la reserva de minería de textos de cada fuente | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-018 | No incorporar fuentes sin licencia adecuada o con reserva sin permiso escrito | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-019 | Retirar las fuentes no comerciales antes del uso profesional, salvo permiso o análisis aprobado | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-020 | Limitar los fragmentos literales y no ofrecer los documentos completos | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-021 | Revisar las condiciones de uso de cada fabricante antes de compilar sus datos | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-022 | Revisar los análisis de derechos de autor, fuentes y licencias cuando ocurra un disparador | [COPYRIGHT.md](compliance/COPYRIGHT.md) |
| CMP-023 | Clasificar cada dependencia y modelo con la política de licencias | [LICENSING.md](compliance/LICENSING.md) |

## Siguiente ID libre

FR-004, NFR-012, SEC-014 y CMP-024.
