# Análisis previo de la evaluación de impacto relativa a la protección de datos (DPIA)

Este análisis no constituye asesoramiento jurídico.

> **Nota (2026-12-11).** La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son ahora funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 3.1). Lo que este análisis dice de ellas se aplicará cuando se incorporen, y la enmienda que las incorpore lo revisará.

> **Revisión CMP-011 (2026-12-12).** Revisión programada porque F9 fijó el despliegue, las trazas, las métricas y la conservación. Esta revisión no es la puesta en servicio ni un disparador de la sección 8.

Este documento decide si EasyOptics necesita una evaluación de impacto relativa a la protección de datos (DPIA, o EIPD en la terminología de la AEPD). No es una DPIA completa: es el análisis previo que justifica por qué no hace falta en las situaciones descritas, y qué cambios obligarían a hacerla.

## 1. Fuentes

| Fuente | Identificador | Versión usada | Consulta |
|---|---|---|---|
| Reglamento (UE) 2016/679 (Reglamento General de Protección de Datos, RGPD) | CELEX 32016R0679 | Versión consolidada de 2016-05-04, CELEX 02016R0679-20160504. EUR-Lex no muestra ningún acto que lo modifique | 2026-12-12 |
| Decisión de Ejecución (UE) 2023/1795 de la Comisión, relativa a la adecuación del Marco de Privacidad de Datos UE-EE. UU. | CELEX 32023D1795 | En vigor. Versión consolidada de 2023-09-20, CELEX 02023D1795-20230920, ELI `http://data.europa.eu/eli/dec_impl/2023/1795/2023-09-20` | 2026-12-12 |
| AEPD, «Listas de tipos de tratamientos de datos que requieren evaluación de impacto relativa a protección de datos (art 35.4)» | `https://www.aepd.es/documento/listas-dpia-es-35-4.pdf` | El documento no indica fecha | 2026-12-12 |

Salvo que se diga otra cosa, cada artículo citado en este documento es del RGPD.

## 2. Hechos de partida

Los ha confirmado el humano o los fijan los documentos del proyecto:

- **Usuario:** un único usuario, el autor del proyecto. Nadie más usa EasyOptics.
- **Datos guardados:** EasyOptics no guarda datos personales. Las trazas de más abajo son metadatos de la petición, sin el texto de la pregunta ni de la respuesta.
- **Datos de pacientes:** está prohibido introducirlos. Los datos identificativos que escriba el usuario se detectan y no se guardan ni se registran (CMP-005 de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md) y artículo VI de la [constitución](../CONSTITUTION.md)).
- **Contenido del corpus y del catálogo:** guías clínicas, fichas técnicas y catálogos de productos. No contienen datos de pacientes.
- **Modelos:** de momento, el LLM, el modelo de embeddings y el reranker se ejecutan en local, en la máquina del autor (decisión del humano, [ADR 0006](../adr/0006-llm-provider-abstraction.md)). Si en el futuro se usa un proveedor externo, estará establecido en la Unión Europea o en Estados Unidos.
- **Despliegue:** máquina del autor, PostgreSQL en Docker Compose, API con uv y Ollama en el equipo. La API no está expuesta: escucha en `127.0.0.1` ([ADR 0013](../adr/0013-local-deployment.md)).
- **Trazas:** metadatos de cada consulta en `data/traces/queries.jsonl` (código propio, un objeto JSON por línea). Finalidad: reconstruir qué produjo una respuesta (SEC-008). Conservación: hasta borrado a mano, sin caducidad ni rotación. Campos que se guardan: `recorded_at` y `status`; en peticiones que no son HTTP 422, además tipo de respuesta, motivo de abstención, fuentes recuperadas sin `content`, versiones de los modelos cuando se usaron, tokens de generación y latencia de `retrieval` y `generation`. Campos que no se guardan: texto de la pregunta, texto de la respuesta, secretos, direcciones IP ni otros identificadores.
- **Métricas:** derivadas de esas trazas con [query_metrics.py](../../scripts/query_metrics.py), que no guarda ni envía el resultado. Misma conservación.
- **Copias de seguridad:** a mano en disco externo, sin `.env` ni `data/traces/` ([COMMANDS.md](../COMMANDS.md)).
- **Medidas de seguridad de esos registros:** máquina del autor; API en `127.0.0.1`; trazas solo en local y sin envío a un servicio externo; copias de seguridad sin `data/traces/` ni `.env`; modelos en local, sin transferencia internacional de consultas.

## 3. Qué datos personales podrían tratarse

El artículo 4.1 define «datos personales» como toda información sobre una persona física identificada o identificable. En EasyOptics solo pueden aparecer en el texto que escribe el usuario:

| Dato | Interesado | Cuándo |
|---|---|---|
| Las consultas del propio usuario | El autor | Siempre que haya consultas, aunque la mayoría no contendrán datos personales |
| Datos de un paciente escritos por error, aunque esté prohibido | El paciente | Riesgo residual. Pueden incluir datos de salud, que son una categoría especial (artículo 9.1) |

El riesgo residual se reduce con el requisito CMP-012 (sección 7).

## 4. Situación actual: desarrollo personal

El artículo 2.2.c dice que el RGPD no se aplica al tratamiento efectuado por una persona física en el ejercicio de actividades exclusivamente personales o domésticas.

Mientras EasyOptics sea un proyecto personal de aprendizaje, el único que lo usa es el autor y las consultas son de prueba. Con esos hechos, el tratamiento encaja en esa exclusión.

**Conclusión:** en la situación actual no hace falta una DPIA.

## 5. Situación futura: uso profesional del autor

Si el autor usa EasyOptics en su ejercicio profesional como óptico-optometrista, la actividad ya no es exclusivamente personal. La exclusión del artículo 2.2.c deja de aplicarse y el autor es el responsable del tratamiento.

### 5.1 Artículo 35.1 y 35.3

El artículo 35.1 obliga a hacer la DPIA cuando sea probable que el tratamiento entrañe un alto riesgo para los derechos y libertades de las personas físicas. El artículo 35.3 la exige en particular en tres casos:

| Caso | ¿Se da en EasyOptics? |
|---|---|
| a) Evaluación sistemática y exhaustiva de aspectos personales, con decisiones que produzcan efectos jurídicos o similares | No. EasyOptics no evalúa personas ni toma decisiones sobre ellas (CMP-003 y CMP-004) |
| b) Tratamiento a gran escala de categorías especiales de datos o de datos penales | No. Los datos de pacientes están prohibidos y, si aparecen por error, se bloquean antes de salir (CMP-012) |
| c) Observación sistemática a gran escala de una zona de acceso público | No |

### 5.2 Lista de la AEPD (artículo 35.4)

Según la AEPD, hace falta una DPIA en la mayoría de los casos en que el tratamiento cumple **dos o más** criterios de su lista. La AEPD indica que la lista se basa en la guía WP248 del Grupo de Trabajo del Artículo 29 y que no es exhaustiva.

| # | Criterio de la AEPD (resumido) | ¿Se cumple? |
|---|---|---|
| 1 | Perfilado o valoración de sujetos | No |
| 2 | Decisiones automatizadas o que contribuyan en gran medida a ellas | No |
| 3 | Observación, monitorización o control sistemático del interesado, incluido el procesamiento de identificadores únicos de usuarios de servicios web | No. Hay un único usuario y no se guardan datos personales |
| 4 | Categorías especiales de datos (artículo 9.1), datos penales o financieros | No, por la prohibición y por CMP-012 |
| 5 | Datos biométricos para identificar a una persona | No |
| 6 | Datos genéticos | No |
| 7 | Datos a gran escala | No. Hay un único usuario |
| 8 | Asociación o combinación de bases de datos de distintos tratamientos o responsables | No |
| 9 | Sujetos vulnerables | No. El usuario previsto es un profesional (CMP-001) |
| 10 | Nuevas tecnologías o uso innovador de tecnologías consolidadas | Puede considerarse que sí, por el uso de un LLM |
| 11 | Tratamientos que impidan ejercer derechos, usar un servicio o ejecutar un contrato | No |

Se cumple como máximo un criterio (el 10). Con un solo criterio, la lista de la AEPD no exige DPIA.

**Conclusión:** con los hechos de la sección 2, en la situación futura tampoco hace falta una DPIA.

Esta revisión confirma las conclusiones de F0: con la finalidad y los hechos actuales la DPIA no es obligatoria en la situación de desarrollo personal ni en la de uso profesional del autor. Los hechos de F9 no reclasifican.

El primer uso profesional sigue bloqueado por las licencias de las fuentes, no por la DPIA. El estado de CMP-019 está en [008-observability-deployment.md](../features/008-observability-deployment.md) (HU-008-06) y en [COPYRIGHT.md](COPYRIGHT.md). El análisis de derechos de autor queda en ese documento.

## 6. Proveedor de LLM y transferencias internacionales

**Situación con modelos locales.** Mientras los modelos se ejecuten en la máquina del autor, las consultas no se envían a ningún tercero y no hay transferencia internacional. Las trazas tampoco se envían a un servicio externo. Esta sección se aplica si se pasa a un proveedor externo de LLM o de embeddings.

Con un proveedor externo, las consultas se enviarían a ese proveedor. Si una consulta contuviera datos personales, enviarla a un proveedor fuera de la Unión sería una transferencia internacional.

- **Principio general (artículo 44):** solo se transfieren datos personales a un tercer país si se cumplen las condiciones del capítulo V del RGPD.
- **Decisión de adecuación (artículo 45):** permite transferir sin autorización específica a un país que la Comisión ha declarado adecuado. Para Estados Unidos, la Decisión de Ejecución (UE) 2023/1795 declara adecuado el nivel de protección para los datos transferidos a las entidades estadounidenses que figuran en la lista del Marco de Privacidad de Datos, publicada por el Departamento de Comercio de Estados Unidos (artículo 1 de la Decisión).

Este criterio se aplica al elegir el proveedor de LLM y de embeddings ([ADR 0006](../adr/0006-llm-provider-abstraction.md)). Queda recogido en el requisito CMP-013.

## 7. Requisitos

- **CMP-012.** La detección de datos personales en el texto del usuario, y su bloqueo o enmascarado, se ejecuta antes de cualquier llamada a un servicio externo, incluidos el LLM y los embeddings. Así, ningún dato identificativo sale del sistema. Se implementa en F8.
- **CMP-013.** Si el proveedor de LLM o de embeddings está establecido fuera de la Unión Europea, la elección se justifica conforme al capítulo V del RGPD:
  - si está en Estados Unidos, el proveedor debe figurar en la lista del Marco de Privacidad de Datos (Decisión de Ejecución (UE) 2023/1795);
  - si no, debe aplicarse otra base del capítulo V.

  La justificación se documenta al elegir el proveedor.

CMP-011 ([AI-ACT.md](AI-ACT.md)) obliga a revisar también este análisis cuando ocurra un disparador.

## 8. Disparadores de revisión

Hay que rehacer este análisis, y probablemente hacer una DPIA completa, si ocurre cualquiera de estas cosas:

- **Uso por terceros:** otras personas usan EasyOptics. Habría datos de usuarios, cuentas o registros de uso.
- **Datos personales guardados:** se empieza a guardar cualquier dato personal, por ejemplo consultas, registros con identificadores o direcciones IP.
- **Datos de pacientes:** cualquier funcionalidad de CMP-007, en especial la letra e), que trata datos de pacientes o historias clínicas.
- **Proveedor externo:** se pasa de los modelos locales a un proveedor externo de LLM o de embeddings.
- **Proveedor fuera de la UE:** se elige un proveedor de LLM o de embeddings fuera de la Unión Europea, o la Decisión de Ejecución (UE) 2023/1795 deja de estar en vigor.
- **Cambio de normas o de lista:** cambia el RGPD o la lista de la AEPD.

## 9. Documentos relacionados

- [Finalidad prevista](../INTENDED-PURPOSE.md).
- [Análisis del AI Act](AI-ACT.md).
- [Análisis de derechos de autor](COPYRIGHT.md).
- [Ficha del sistema](../SYSTEM-CARD.md).
- [Modelo de amenazas](../security/THREAT-MODEL.md).
- [Despliegue local](../adr/0013-local-deployment.md).
- [Observabilidad y despliegue](../features/008-observability-deployment.md).
