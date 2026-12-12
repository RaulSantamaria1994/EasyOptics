# Análisis del Reglamento de Inteligencia Artificial (AI Act)

Este análisis no constituye asesoramiento jurídico.

> **Nota (2026-12-11).** La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son ahora funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 3.1). Lo que este análisis dice de ellas se aplicará cuando se incorporen, y la enmienda que las incorpore lo revisará.

> **Revisión CMP-011 (2026-12-12).** Revisión programada porque F9 fijó el despliegue, las trazas, las métricas y la conservación. Esta revisión no es la puesta en servicio ni un disparador de la sección 8 de [DPIA.md](DPIA.md).

Este documento analiza cómo se aplica el Reglamento de Inteligencia Artificial a EasyOptics con la finalidad descrita en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md). Si la finalidad cambia, el análisis deja de valer y hay que rehacerlo (artículo I de la [constitución](../CONSTITUTION.md)).

## 1. Fuentes

Todas las fuentes se consultaron en EUR-Lex (eur-lex.europa.eu) el 2026-12-12.

| Norma | Identificador | Versión usada |
|---|---|---|
| Reglamento (UE) 2024/1689 (Reglamento de Inteligencia Artificial) | CELEX 32024R1689 | Versión consolidada de 2026-07-27, CELEX 02024R1689-20260727, ELI `http://data.europa.eu/eli/reg/2024/1689/2026-07-27` |
| Reglamento (UE) 2026/1744 («Ómnibus digital sobre IA»), de 8 de julio de 2026, que modifica el anterior | CELEX 32026R1744 | Texto publicado. Sus cambios ya están en la versión consolidada |

Salvo que se diga otra cosa, cada artículo citado en este documento es del Reglamento (UE) 2024/1689 en su versión consolidada de 2026-07-27.

## 2. Resumen

| Pregunta | Situación actual: desarrollo personal | Situación futura: uso profesional del autor |
|---|---|---|
| ¿Se aplica el AI Act? | No. Exclusión del artículo 2.8 | Sí |
| Papel del autor | Ninguno mientras dure la exclusión | Proveedor y responsable del despliegue |
| ¿Práctica prohibida (artículo 5)? | No | No |
| ¿Alto riesgo? | No aplica | No por el anexo III. No por el anexo I, porque EasyOptics no es un producto sanitario ([MDR.md](MDR.md)) |
| Obligaciones | Ninguna | Transparencia (artículo 50.1, 50.2 y 50.5) y alfabetización en IA (artículo 4) |

Esta revisión confirma las conclusiones de F0: el AI Act no clasifica EasyOptics como alto riesgo, ni por el anexo I ni por el anexo III. Los hechos de F9 no reclasifican.

El primer uso profesional sigue bloqueado por las licencias de las fuentes, no por el AI Act. El estado de CMP-019 está en [008-observability-deployment.md](../features/008-observability-deployment.md) (HU-008-06) y en [COPYRIGHT.md](COPYRIGHT.md). El análisis de derechos de autor queda en ese documento.

## 3. EasyOptics como sistema de IA

El artículo 3.1 define «sistema de IA» como un sistema basado en una máquina que, para objetivos explícitos o implícitos, infiere de la información de entrada la manera de generar resultados de salida, como contenidos o recomendaciones. EasyOptics genera respuestas con un LLM a partir de la pregunta y de los fragmentos recuperados, así que este análisis lo trata como sistema de IA.

EasyOptics integra un modelo de IA de uso general de un tercero (artículo 3.63). Por eso el autor sería además «proveedor posterior» (artículo 3.68): el proveedor de un sistema de IA que integra un modelo de IA, aunque lo proporcione otra entidad.

## 4. Papel del autor y exclusiones

### 4.1 Definiciones que deciden el papel

- **Proveedor** (artículo 3.3): quien desarrolle un sistema de IA y lo introduzca en el mercado o lo ponga en servicio con su propio nombre o marca, previo pago o gratuitamente.
- **Responsable del despliegue** (artículo 3.4): quien utilice un sistema de IA bajo su propia autoridad, salvo cuando su uso se enmarque en una actividad personal de carácter no profesional.
- **Introducción en el mercado** (artículo 3.9): la primera comercialización en el mercado de la Unión. La **comercialización** (artículo 3.10) es el suministro en el transcurso de una actividad comercial.
- **Puesta en servicio** (artículo 3.11): el suministro de un sistema de IA para su primer uso directamente al responsable del despliegue **o para uso propio** en la Unión para su finalidad prevista.

### 4.2 Situación actual: desarrollo, pruebas y portfolio

EasyOptics es un proyecto personal, no comercial, de aprendizaje y portfolio ([README](../../README.md)). Nadie lo usa todavía para su finalidad prevista.

Se despliega en la máquina del autor: PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo. La API escucha solo en local ([ADR 0013](../adr/0013-local-deployment.md)). Los modelos se ejecutan en local y las consultas no se envían a un tercero.

- El **artículo 2.8** dice que el reglamento no se aplica a ninguna actividad de investigación, prueba o desarrollo relativa a sistemas de IA antes de su introducción en el mercado o puesta en servicio. Las pruebas en condiciones reales no están cubiertas por esa exclusión.
- No hay introducción en el mercado porque no hay actividad comercial (artículos 3.9 y 3.10).

**Conclusión:** mientras EasyOptics solo se desarrolle y se pruebe, el AI Act no le impone obligaciones.

### 4.3 Situación futura: uso en la práctica profesional del autor

El autor es óptico-optometrista. Si usa EasyOptics en su ejercicio profesional:

El despliegue es el mismo que en la situación actual ([ADR 0013](../adr/0013-local-deployment.md)): máquina del autor, PostgreSQL en Docker Compose, API con uv y Ollama en el equipo, API solo en local.

- Hay **puesta en servicio para uso propio** (artículo 3.11). El autor ha desarrollado el sistema y lo usa con su propio nombre, así que es **proveedor** (artículo 3.3).
- El uso es profesional, así que el autor es también **responsable del despliegue** (artículo 3.4). La exclusión del artículo 2.10, para personas físicas que usan sistemas de IA en una actividad puramente personal de carácter no profesional, no se aplica.
- Sigue sin haber introducción en el mercado mientras no haya actividad comercial.

### 4.4 Licencia libre y de código abierto

El código se publica con licencia MIT. El **artículo 2.12** excluye los sistemas de IA divulgados con licencias libres y de código abierto, **a menos que** se introduzcan en el mercado o se pongan en servicio como sistemas de alto riesgo o como sistemas que entren en el ámbito del artículo 5 o del artículo 50.

EasyOptics interactúa directamente con personas y genera texto, así que entra en el ámbito del artículo 50 (sección 7). Por tanto, la licencia MIT no evita las obligaciones de transparencia en la situación futura.

## 5. Prácticas prohibidas (artículo 5)

Se ha revisado cada letra del artículo 5.1:
- a) técnicas subliminales o manipuladoras;
- b) explotación de vulnerabilidades;
- b bis) y b ter) generación de material sexual;
- c) puntuación ciudadana;
- d) predicción de delitos;
- e) bases de datos de reconocimiento facial;
- f) inferencia de emociones en el trabajo o en la educación;
- g) categorización biométrica;
- h) identificación biométrica remota en tiempo real.

La finalidad prevista no encaja en ninguna. EasyOptics responde con citas a guías y fichas técnicas y busca productos por parámetros publicados. No trata datos biométricos y no evalúa ni clasifica personas.

## 6. Clasificación de riesgo

### 6.1 Vía del anexo I (artículo 6.1)

Un sistema es de alto riesgo por el artículo 6.1 cuando se cumplen las dos condiciones:
- está destinado a ser componente de seguridad de un producto regulado por la legislación del anexo I, o es él mismo uno de esos productos;
- ese producto debe someterse a una evaluación de la conformidad por un tercero.

El anexo I, sección A, incluye el Reglamento (UE) 2017/745 sobre los productos sanitarios (MDR). Por tanto, la clasificación por esta vía depende de si EasyOptics es un producto sanitario y de qué clase. Esa pregunta la responde el análisis MDR, [MDR.md](MDR.md): con su finalidad prevista, EasyOptics no es un producto sanitario. **Conclusión:** no es de alto riesgo por el anexo I. Si se añadiera una funcionalidad de CMP-007 que lo convirtiera en producto sanitario de clase IIa o superior, sí lo sería (sección 7 de [MDR.md](MDR.md)).

El Ómnibus añadió el artículo 6.1 bis: los sistemas de IA usados solo para aspectos no relacionados con la seguridad, como la asistencia al usuario, la eficiencia del servicio o la comodidad, no se consideran componentes de seguridad. El artículo 6.1 ter lo matiza: sí se consideran componentes de seguridad los sistemas cuyo fallo pueda poner en peligro la salud y la seguridad.

### 6.2 Vía del anexo III (artículo 6.2)

Se ha revisado cada ámbito del anexo III:
1. biometría;
2. infraestructuras críticas;
3. educación y formación profesional;
4. empleo;
5. acceso a servicios esenciales;
6. garantía del cumplimiento del Derecho;
7. migración, asilo y fronteras;
8. administración de justicia y procesos democráticos.

El único con relación sanitaria es el punto 5:
- la letra a) se refiere a la admisibilidad para servicios de asistencia pública, incluida la sanitaria, evaluada por autoridades públicas o en su nombre;
- la letra d) se refiere al triaje de pacientes en la asistencia sanitaria de urgencia.

EasyOptics no hace ninguna de las dos cosas. **Conclusión:** no es de alto riesgo por el anexo III.

## 7. Obligaciones en la situación futura

### 7.1 Transparencia (artículo 50)

- **Interacción con una IA (artículo 50.1).** El proveedor garantiza que el sistema se diseña de forma que las personas sepan que interactúan con un sistema de IA, salvo que resulte evidente para una persona razonablemente informada, atenta y perspicaz. El aviso actual de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md) no lo dice expresamente. Se corrige en ese aviso.
- **Contenido sintético (artículo 50.2).** Los proveedores de sistemas de IA que generan contenido sintético de texto velan por que la salida esté marcada en un formato legible por máquina y sea detectable como generada de manera artificial. No se aplica cuando el sistema solo apoya la edición estándar o no altera sustancialmente los datos de entrada. Una respuesta de EasyOptics reformula y combina los fragmentos recuperados, así que no encaja con claridad en esa excepción. Por decisión del humano, el proyecto aplica la interpretación prudente y trata el artículo 50.2 como aplicable.
- **Momento (artículo 50.5).** La información se facilita de manera clara y distinguible, a más tardar en la primera interacción, y cumple los requisitos de accesibilidad aplicables.
- **No aplica el artículo 50.4.** Se refiere a los responsables del despliegue que publican texto generado para informar al público sobre asuntos de interés público, y EasyOptics no publica nada.

### 7.2 Alfabetización en IA (artículo 4)

En la redacción del Ómnibus, los proveedores y responsables del despliegue adoptan medidas para apoyar la promoción de la alfabetización en IA de las personas que manejan el sistema en su nombre. La obligación no exige garantizar un nivel concreto de alfabetización. En la situación futura, la única persona que maneja EasyOptics es el propio autor.

### 7.3 Modelos de IA de uso general

Las obligaciones del artículo 53 recaen en el proveedor del modelo de uso general, no en EasyOptics. Entre ellas está la de entregar documentación a los proveedores de sistemas que integran el modelo (artículo 53.1.b). Esa documentación es una fuente para la ficha del sistema ([SYSTEM-CARD.md](../SYSTEM-CARD.md)).

De momento, EasyOptics usa un modelo que se ejecuta en local ([ADR 0006](../adr/0006-llm-provider-abstraction.md), [ADR 0013](../adr/0013-local-deployment.md)). Usarlo en local no cambia el papel del autor: sigue integrando un modelo de un tercero y sería «proveedor posterior» (artículo 3.68, sección 3).

El **artículo 53.2** dice que las obligaciones del apartado 1, letras a) y b), no se aplican a los proveedores de modelos que se divulguen con una licencia libre y de código abierto que permita el acceso, la utilización, la modificación y la distribución del modelo, y cuyos parámetros, incluidos los pesos, la información sobre la arquitectura y la información sobre el uso del modelo se pongan a disposición del público. La excepción no se aplica a los modelos de uso general con riesgo sistémico. Consulta del artículo en la versión consolidada de 2026-07-27 en EUR-Lex: 2026-12-04. EUR-Lex no muestra una versión consolidada posterior.

Por tanto, si el modelo elegido cumple esas condiciones, su proveedor no tiene que entregar la documentación del artículo 53.1.b. La ficha del sistema usará entonces la información sobre el uso del modelo que el propio artículo 53.2 exige publicar, completada con los resultados de la evaluación. Si el modelo cumple o no esas condiciones se comprueba con su licencia, en el ADR que lo elija (F4).

## 8. Calendario de aplicación (artículo 113)

| Desde | Qué se aplica |
|---|---|
| 2025-02-02 | Capítulos I (disposiciones generales, incluido el artículo 4) y II (prácticas prohibidas) |
| 2026-08-02 | El resto del reglamento, salvo las excepciones de esta tabla. Incluye el artículo 50 |
| 2027-12-02 | Requisitos de los sistemas de alto riesgo del anexo III |
| 2028-08-02 | Requisitos de los sistemas de alto riesgo del anexo I |

La tabla omite las fechas que no afectan a EasyOptics (artículo 113, letras b y d, y las letras b bis y b ter del artículo 5.1).

## 9. Requisitos

Estos requisitos se aplican antes de la primera puesta en servicio, es decir, antes de cualquier uso profesional.

- **CMP-008.** EasyOptics informa al usuario, de forma clara y distinguible y a más tardar en la primera interacción, de que interactúa con un sistema de IA y de que las respuestas las genera una IA (artículos 50.1 y 50.5). El texto se fija en el aviso de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md).
- **CMP-009.** Cada respuesta generada de la API se marca como generada por IA en un formato legible por máquina (artículo 50.2). La solución técnica se decidió en F5: un objeto `ai_marking` en el cuerpo JSON de cada respuesta ([004-guideline-qa.md](../features/004-guideline-qa.md)).
- **CMP-010.** Antes de la puesta en servicio se documentan en [SYSTEM-CARD.md](../SYSTEM-CARD.md) las capacidades, las limitaciones y los riesgos conocidos del sistema y del modelo elegido, como medida de alfabetización en IA (artículo 4).
- **CMP-011.** Este análisis y el de protección de datos ([DPIA.md](DPIA.md)) se revisan, en una issue propia, cuando ocurra cualquiera de los disparadores de la sección 10.

## 10. Disparadores de revisión

Hay que rehacer este análisis si ocurre cualquiera de estas cosas:

- **Primera puesta en servicio:** el autor empieza a usar EasyOptics en su práctica profesional. Antes, CMP-008, CMP-009 y CMP-010 deben estar cumplidos.
- **Uso por terceros:** otras personas usan EasyOptics, sea gratis o de pago. Cambian los papeles y puede haber introducción en el mercado.
- **Actividad comercial** relacionada con EasyOptics.
- **Cambio de finalidad:** cualquier funcionalidad de CMP-007 o cualquier cambio de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md).
- **Cambio de la conclusión del análisis MDR** ([MDR.md](MDR.md)), que hoy dice que EasyOptics no es un producto sanitario.
- **Cambio de modelo o de proveedor:** se elige o se cambia el modelo de uso general, o se pasa de un modelo local a un proveedor externo.
- **Nueva versión consolidada** del Reglamento (UE) 2024/1689 en EUR-Lex, posterior a la de 2026-07-27.

## 11. Documentos relacionados

- [Finalidad prevista](../INTENDED-PURPOSE.md).
- [Análisis de protección de datos](DPIA.md).
- [Análisis de derechos de autor](COPYRIGHT.md).
- [Ficha del sistema](../SYSTEM-CARD.md).
- [Análisis de producto sanitario](MDR.md).
- [Despliegue local](../adr/0013-local-deployment.md).
