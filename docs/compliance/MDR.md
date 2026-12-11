# Análisis del Reglamento de productos sanitarios (MDR)

Este análisis no constituye asesoramiento jurídico.

> **Nota (#223, 2026-12-11).** La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son ahora funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 3.1). Lo que este análisis dice de ellas se aplicará cuando se incorporen, y la enmienda que las incorpore lo revisará.

Este documento analiza si EasyOptics, con la finalidad descrita en [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), es un producto sanitario según el Reglamento (UE) 2017/745. Si la finalidad cambia, el análisis deja de valer y hay que rehacerlo (artículo I de la [constitución](../CONSTITUTION.md)).

## 1. Fuentes

Todas las fuentes se consultaron el 2026-12-03.

| Fuente | Identificador | Versión usada | Consulta |
|---|---|---|---|
| Reglamento (UE) 2017/745 sobre los productos sanitarios (MDR) | CELEX 32017R0745 | Versión consolidada de 2026-11-09, CELEX 02017R0745-20261109, ELI `http://data.europa.eu/eli/reg/2017/745/2026-11-09` | EUR-Lex |
| Propuesta de Reglamento que modifica los Reglamentos (UE) 2017/745 y 2017/746 para simplificar y reducir la carga de las normas sobre productos sanitarios, y que modifica el anexo I del Reglamento (UE) 2024/1689 | COM(2025) 1023 final, CELEX 52025PC1023, procedimiento 2025/0404/COD | Propuesta de 2025-12-16. EUR-Lex no muestra ningún acto adoptado. No está en vigor y este documento no la analiza | EUR-Lex |
| MDCG 2019-11 rev.1, «Guidance on Qualification and Classification of Software in Regulation (EU) 2017/745 – MDR and Regulation (EU) 2017/746 – IVDR» | `https://health.ec.europa.eu/document/download/b45335c5-1679-4c71-a91c-fc7a4d37f12b_en?filename=mdcg_2019_11_en.pdf` | Revisión 1, junio de 2025 | Página de guías MDCG de la Comisión Europea |
| MDCG 2025-6 / AIB 2025-1, «Interplay between the Medical Devices Regulation (MDR) & In vitro Diagnostic Medical Devices Regulation (IVDR) and the Artificial Intelligence Act (AIA)» | `https://health.ec.europa.eu/document/download/b78a17d7-e3cd-4943-851d-e02a2f22bbb4_en?filename=mdcg_2025-6_en.pdf` | Junio de 2025 | Página de guías MDCG de la Comisión Europea |

Desde 2024, EUR-Lex lista como actos que modifican el MDR los Reglamentos 2024/568, 2024/1860, 2025/1920, 2025/2457, 2026/1359 y 2026/1451, y la Directiva 2026/2649, que deroga en parte el artículo 117 desde 2028-12-24. Ninguno modifica el artículo 2 ni la regla 11 del anexo VIII.

Las guías MDCG no son vinculantes: ellas mismas dicen que solo el Tribunal de Justicia de la Unión Europea puede dar interpretaciones vinculantes del Derecho de la Unión. Este documento las usa como criterio de interpretación.

Salvo que se diga otra cosa, cada artículo citado en este documento es del Reglamento (UE) 2017/745 en su versión consolidada de 2026-11-09.

## 2. Resumen

| Pregunta | Respuesta |
|---|---|
| ¿Es EasyOptics un producto sanitario con su finalidad prevista? | No. Ninguna de sus dos funciones tiene una finalidad médica dirigida a un paciente concreto (sección 4) |
| ¿Cambia la conclusión con el uso profesional del autor? | No. La calificación depende de la finalidad prevista, no de quién lo use (sección 5) |
| ¿Qué lo convertiría en producto sanitario? | Las funcionalidades a), b), c) y d) de CMP-007, y algunos módulos de la e). Clase orientativa: IIa como mínimo por la regla 11 (sección 6) |
| ¿Es de alto riesgo por la vía del anexo I del AI Act? | No, porque no es un producto sanitario (sección 7) |

## 3. Criterios de calificación

### 3.1 Definiciones del MDR

- **Producto sanitario** (artículo 2.1): todo instrumento, dispositivo, equipo, programa informático, implante, reactivo, material u otro artículo destinado por el fabricante a ser utilizado en personas con alguna de estas finalidades médicas específicas:
  - diagnóstico, prevención, seguimiento, predicción, pronóstico, tratamiento o alivio de una enfermedad;
  - diagnóstico, seguimiento, tratamiento, alivio o compensación de una lesión o de una discapacidad;
  - investigación, sustitución o modificación de la anatomía o de un proceso o estado fisiológico o patológico;
  - obtención de información mediante el examen in vitro de muestras del cuerpo humano.
- **Finalidad prevista** (artículo 2.12): el uso al que se destina un producto según los datos que facilita el fabricante en el etiquetado, en las instrucciones de uso o en el material o las declaraciones de promoción o venta, y según lo que indica el fabricante en la evaluación clínica.

### 3.2 Pasos de MDCG 2019-11 rev.1

La guía califica el software con cinco pasos (sección 3.3, figura 1). Para EasyOptics deciden dos:

- **Paso 3.** El software puede ser producto sanitario si hace una acción sobre los datos que va más allá del almacenamiento, el archivo, la comunicación, la búsqueda simple o la compresión sin pérdida. La sección 3.1 define la **búsqueda simple** como la recuperación de registros comparando sus metadatos con unos criterios de búsqueda, o la recuperación de información, por ejemplo las funciones de biblioteca. Una búsqueda deja de ser simple si contribuye a una finalidad médica, por ejemplo una búsqueda con procesamiento de lenguaje natural que sirve a esa finalidad.
- **Paso 4.** ¿La acción es en beneficio de pacientes individuales? La guía da como ejemplos de software que **no** lo es el que solo agrega datos de población, el que ofrece pautas genéricas de diagnóstico o tratamiento no dirigidas a pacientes individuales, la literatura científica, los atlas médicos, los modelos y plantillas, y el software solo para estudios epidemiológicos o registros.

La guía añade dos criterios que se aplican a todo el análisis (sección 3.1):
- el software debe tener una finalidad médica por sí mismo para ser producto sanitario, y la finalidad que describe el fabricante es la que cuenta;
- el riesgo de daño, incluido un mal funcionamiento, no es un criterio para decidir si el software es producto sanitario.

## 4. Calificación de las funciones actuales

### 4.1 Preguntas sobre guías clínicas y fichas técnicas

EasyOptics recupera fragmentos de guías y fichas técnicas y genera una respuesta con un LLM, con citas de documento, sección y página (CMP-002).

- **Paso 3.** No es una búsqueda simple: el sistema procesa la pregunta en lenguaje natural y genera un texto nuevo a partir de las fuentes. Hay que pasar al paso 4.
- **Paso 4.** La información que da es el contenido de guías clínicas y fichas técnicas, es decir, literatura científica y pautas genéricas no dirigidas a un paciente concreto. La finalidad prevista excluye interpretar signos, síntomas o resultados de una persona (CMP-003), recomendar tratamientos o productos para un paciente concreto (CMP-004) y procesar datos de pacientes (CMP-005).

**Conclusión:** con su finalidad prevista, esta función no es producto sanitario.

Esta conclusión depende de que la finalidad declarada y el comportamiento del sistema coincidan. Un usuario podría describir un caso concreto en su pregunta aunque esté prohibido. Si el sistema respondiera adaptando la información a ese caso, haría en la práctica lo que excluye CMP-003 o CMP-004. Lo evita el requisito CMP-015 (sección 9).

### 4.2 Búsqueda paramétrica en catálogos

EasyOptics devuelve todos los productos cuyos parámetros publicados incluyen los valores consultados, sin ordenarlos por idoneidad para una persona ni seleccionar uno (CMP-002).

- **Paso 3.** Comparar los parámetros de cada producto con los criterios de búsqueda encaja con la búsqueda simple de la guía: recuperar registros comparando sus metadatos con unos criterios. No calcula, no interpreta y no ordena.
- **Paso 4.** Aunque se considerara que la búsqueda va más allá de lo simple, el resultado es la lista de productos que existen con esos parámetros, no una decisión sobre un paciente. Los valores se tratan como parámetros de búsqueda y no se asocian a ninguna persona (CMP-002).

**Conclusión:** con su finalidad prevista, esta función no es producto sanitario.

El límite está en CMP-007 b) y c): ordenar los resultados por idoneidad para un paciente, seleccionar uno o calcular los parámetros a partir de medidas de un paciente cambiaría la conclusión (sección 6).

## 5. Papel del autor

### 5.1 Definiciones

- **Comercialización** (artículo 2.27): todo suministro, remunerado o gratuito, en el transcurso de una actividad comercial, de un producto para su distribución, consumo o uso en el mercado de la Unión.
- **Introducción en el mercado** (artículo 2.28): la primera comercialización en la Unión.
- **Puesta en servicio** (artículo 2.29): la fase en la que un producto se pone a disposición del usuario final como producto listo para usarse en el mercado de la Unión por primera vez con arreglo a su finalidad prevista.
- **Fabricante** (artículo 2.30): la persona física o jurídica que fabrica un producto, o manda diseñarlo o fabricarlo, y lo comercializa con su nombre comercial o marca.

### 5.2 Situación actual: desarrollo, pruebas y portfolio

EasyOptics no es producto sanitario (sección 4), así que el MDR no se aplica. Además, nadie lo usa todavía para su finalidad prevista y no hay actividad comercial.

### 5.3 Situación futura: uso en la práctica profesional del autor

La calificación depende de la finalidad prevista, no de quién usa el sistema ni de si el uso es personal o profesional (sección 3.2). Con la finalidad actual, EasyOptics sigue sin ser producto sanitario y el MDR no se aplica.

Si algún día se añadiera una funcionalidad de CMP-007 que lo convirtiera en producto sanitario, no se podría dar por hecho que el uso propio queda fuera del MDR:
- El **artículo 6.2** obliga a cumplir el MDR a un producto no introducido en el mercado pero usado en el contexto de una actividad comercial, remunerada o gratuita, para prestar un servicio diagnóstico o terapéutico a personas de la Unión a través de servicios de la sociedad de la información o por otros medios de comunicación.
- La exención del **artículo 5.5** solo cubre los productos fabricados y utilizados exclusivamente en centros sanitarios establecidos en la Unión, y exige, entre otras condiciones, un sistema de gestión de la calidad, una justificación documentada de que no hay un producto equivalente en el mercado y una declaración pública.

Ese caso exigiría un análisis nuevo, que incluiría la normativa española.

## 6. Funcionalidades que convertirían EasyOptics en producto sanitario

Las clases de esta sección son **orientativas**. Se apoyan en la regla 11 del anexo VIII y en los ejemplos de MDCG 2019-11 rev.1, pero la clase real depende de la finalidad concreta y del impacto de una decisión equivocada. La propia guía dice que sus ejemplos de clasificación no confirman la clase final (anexo IV).

### 6.1 Regla 11 del anexo VIII

- El software destinado a proporcionar información que se usa para tomar decisiones con fines terapéuticos o de diagnóstico es de **clase IIa**, salvo que esas decisiones tengan un impacto que pueda causar:
  - la muerte o un deterioro irreversible del estado de salud de una persona: **clase III**;
  - un deterioro grave del estado de salud de una persona o una intervención quirúrgica: **clase IIb**.
- El software destinado a vigilar procesos fisiológicos es de **clase IIa**, o de **clase IIb** si vigila parámetros fisiológicos vitales cuyas variaciones puedan suponer un peligro inmediato para el paciente.
- Todos los demás programas informáticos son de **clase I**.

Según la guía (sección 4.2.1), la regla 11a describe el modo de acción característico de todo software que es producto sanitario, así que se aplica en general a todos ellos.

### 6.2 Análisis por funcionalidad

| CMP-007 | Funcionalidad | ¿Producto sanitario? | Clase orientativa | Apoyo |
|---|---|---|---|---|
| a) | Interpretar signos, síntomas o resultados de pruebas para orientar un diagnóstico o un cribado | Sí. Diagnóstico de una persona (artículo 2.1) | IIa como mínimo. IIb o III si un error puede causar un deterioro grave o irreversible, como no detectar una afección que amenaza la visión | Regla 11a. La guía califica los sistemas de detección asistida que sugieren o excluyen afecciones (anexo I, letra b) |
| b) | Recomendar, ordenar por idoneidad o seleccionar un tratamiento o producto para un paciente concreto | Sí. Información para una decisión terapéutica sobre un paciente | IIa como mínimo | Regla 11a. La guía clasifica como IIa un software que lista y ordena opciones terapéuticas para un profesional a partir de datos del paciente (anexo IV) |
| c) | Calcular parámetros de adaptación o de prescripción a partir de medidas de un paciente | Sí. Combina conocimiento general con datos de un paciente para una decisión terapéutica | IIa como mínimo | Regla 11a. La guía califica el software de apoyo a la decisión que combina bases de conocimiento con datos del paciente, como los que calculan una dosis para un paciente (anexo I, letra b) |
| d) | Predecir o seguir la evolución de una persona, como la progresión de la miopía | Sí. Predicción, pronóstico o seguimiento (artículo 2.1) | IIa como mínimo | Regla 11a |
| e) | Guardar o procesar historias clínicas o datos de pacientes, o integrarse con sistemas de gestión clínica o equipos de diagnóstico | Depende del módulo. Guardar o transferir datos no basta. Un módulo que analiza esos datos con finalidad médica, o que controla un equipo de diagnóstico, sí | La de la regla aplicable al módulo. El software que maneja un producto o influye en su uso tiene la misma clase que ese producto (anexo VIII, regla de aplicación 3.3) | Guía, anexo I, letras c) y c.1) |
| f) | Abrir el uso a pacientes o al público general | No por sí sola. Cambia el papel del autor (introducción en el mercado) y obliga a rehacer los análisis del AI Act y de protección de datos | No aplica | Artículos 2.27 y 2.28 |

### 6.3 Consecuencia práctica

Con cualquiera de las funcionalidades a) a d), EasyOptics sería producto sanitario de clase IIa o superior. En ese caso, la evaluación de la conformidad exige la intervención de un organismo notificado (artículos 52.3, 52.4 y 52.6). Los de clase I los declara conformes el propio fabricante, salvo los estériles, los que tienen función de medición y los instrumentos quirúrgicos reutilizables, en los que el organismo notificado interviene en esos aspectos (artículo 52.7). Añadir cualquiera de esas funcionalidades exige antes enmendar la constitución (artículo I).

## 7. Consecuencia para el AI Act

[AI-ACT.md](AI-ACT.md) dejó abierta la vía del anexo I: un sistema de IA es de alto riesgo por el artículo 6.1 del Reglamento (UE) 2024/1689 si es un producto regulado por el MDR, o un componente de seguridad de ese producto, y además ese producto requiere una evaluación de la conformidad por un tercero.

- **Con la finalidad actual:** EasyOptics no es producto sanitario. La vía del anexo I queda **descartada**.
- **Si se añadiera una funcionalidad de CMP-007 a) a d):** según MDCG 2025-6 (pregunta 2 y tabla 1), un producto sanitario con IA de clase IIa, IIb o III requiere organismo notificado y cumple las condiciones del artículo 6.1. Sería, por tanto, un sistema de IA de alto riesgo. Un producto de clase I no estéril, sin función de medición y que no es instrumento quirúrgico reutilizable no requiere organismo notificado y no las cumple.

MDCG 2025-6 recuerda también que el artículo 5 (prácticas prohibidas) y el artículo 50 (transparencia) del AI Act se aplican con independencia de la clase MDR (pregunta 4).

MDCG 2025-6 es de junio de 2025, anterior al Reglamento (UE) 2026/1744 («Ómnibus digital sobre IA»), que añadió los apartados 1 bis y 1 ter al artículo 6. Si se diera el caso, habría que contrastar la guía con la versión consolidada del AI Act vigente.

## 8. Disparadores de revisión

Hay que rehacer este análisis si ocurre cualquiera de estas cosas:

- **Cambio de finalidad:** cualquier funcionalidad de CMP-007 o cualquier cambio de [INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md).
- **Afirmaciones de finalidad médica** en la documentación, la interfaz, el README o cualquier material de presentación del proyecto (artículo 2.12).
- **Uso por terceros o actividad comercial** relacionada con EasyOptics. En ese caso, el análisis nuevo incluye la normativa española de productos sanitarios.
- **Adopción de la propuesta COM(2025) 1023**, o de cualquier otro acto que modifique el MDR, el anexo I del AI Act o la guía MDCG 2019-11.
- **Nueva versión consolidada** del Reglamento (UE) 2017/745 en EUR-Lex, posterior a la de 2026-11-09.

## 9. Requisitos

- **CMP-014.** La documentación, la interfaz y cualquier material de presentación de EasyOptics no atribuyen al sistema ninguna finalidad médica del artículo 2.1 del MDR. En particular, no dicen que diagnostique, prediga, haga seguimiento o recomiende tratamientos o productos para pacientes. La finalidad se deduce también de esos materiales (artículo 2.12).
- **CMP-015.** Cuando una consulta pida interpretar un caso concreto, decidir sobre un paciente o calcular valores a partir de sus medidas, EasyOptics no adapta la respuesta a ese caso. Se abstiene o responde solo con la información general de las fuentes y recuerda la finalidad del sistema. Se implementa con la abstención y los guardrails (F8) y se mide con las preguntas fuera de la finalidad prevista del dataset dorado (F4).
- **CMP-016.** Este análisis se revisa, en una issue propia, cuando ocurra cualquiera de los disparadores de la sección 8.

## 10. Documentos relacionados

- [Finalidad prevista](../INTENDED-PURPOSE.md).
- [Análisis del AI Act](AI-ACT.md).
- [Análisis de protección de datos](DPIA.md).
- [Ficha del sistema](../SYSTEM-CARD.md).
