# Cumplimiento normativo de EasyOptics

Este análisis no constituye asesoramiento jurídico.

Esta carpeta reúne los análisis normativos de EasyOptics. Todos parten de la finalidad descrita en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md). Si la finalidad cambia, hay que rehacerlos (artículo I de la [constitución](../CONSTITUTION.md)).

## Documentos

| Documento | Norma o tema | Encargo | Estado |
|---|---|---|---|
| [AI-ACT.md](AI-ACT.md) | Reglamento (UE) 2024/1689 (AI Act) | F0-07 | Escrito |
| [DPIA.md](DPIA.md) | Reglamento (UE) 2016/679 (RGPD): análisis previo de la DPIA | F0-07 | Escrito |
| [MDR.md](MDR.md) | Reglamento (UE) 2017/745 (productos sanitarios) | F0-08 | Escrito |
| `COPYRIGHT.md` | Derechos de autor | F0-09 | Pendiente |
| `LICENSING.md` | Licencias | F0-09 | Pendiente |
| `DATA-SOURCES.md` | Fuentes de datos | F0-09 | Pendiente |

La [ficha del sistema](../SYSTEM-CARD.md) resume las conclusiones de todos estos documentos.

## Requisitos de cumplimiento

| ID | Resumen | Documento |
|---|---|---|
| CMP-001 a CMP-007 | Usuarios, uso previsto y exclusiones | [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md) |
| CMP-008 | Informar de que se interactúa con una IA | [AI-ACT.md](AI-ACT.md) |
| CMP-009 | Marcar cada respuesta como generada por IA en formato legible por máquina | [AI-ACT.md](AI-ACT.md) |
| CMP-010 | Documentar capacidades y limitaciones como medida de alfabetización en IA | [AI-ACT.md](AI-ACT.md) |
| CMP-011 | Revisar los análisis cuando ocurra un disparador | [AI-ACT.md](AI-ACT.md) |
| CMP-012 | Detectar datos personales antes de llamar a un servicio externo | [DPIA.md](DPIA.md) |
| CMP-013 | Justificar las transferencias si el proveedor está fuera de la UE | [DPIA.md](DPIA.md) |
| CMP-014 | No atribuir a EasyOptics ninguna finalidad médica en la documentación ni en la interfaz | [MDR.md](MDR.md) |
| CMP-015 | No adaptar las respuestas a un caso o paciente concreto | [MDR.md](MDR.md) |
| CMP-016 | Revisar el análisis MDR cuando ocurra un disparador | [MDR.md](MDR.md) |

## Normas para estos documentos

- Todo documento legal empieza con «Este análisis no constituye asesoramiento jurídico».
- Las normas europeas se citan con su CELEX o ELI y la fecha de consulta de la versión consolidada en EUR-Lex.
- El resto de normas de estilo están en [STYLE.md](../STYLE.md).
