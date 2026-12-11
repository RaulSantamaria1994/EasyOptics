# Análisis de derechos de autor y de bases de datos

Este análisis no constituye asesoramiento jurídico.

> **Nota (#223, 2026-12-11).** La búsqueda en catálogos, el router y las fichas técnicas de fabricantes son ahora funcionalidades futuras, fuera de la finalidad prevista actual ([INTENDED-PURPOSE.md](../INTENDED-PURPOSE.md), sección 3.1). Lo que este análisis dice de ellas se aplicará cuando se incorporen, y la enmienda que las incorpore lo revisará.

Este documento analiza en qué condiciones EasyOptics puede usar las guías clínicas, las fichas técnicas y los datos de catálogo de terceros. El inventario de fuentes concretas y su licencia está en [DATA-SOURCES.md](DATA-SOURCES.md), y la política de licencias del código, los modelos y las dependencias está en [LICENSING.md](LICENSING.md).

## 1. Fuentes

Todas las fuentes se consultaron el 2026-12-03.

| Fuente | Identificador | Versión usada | Consulta |
|---|---|---|---|
| Directiva (UE) 2019/790, sobre los derechos de autor y derechos afines en el mercado único digital | CELEX 32019L0790, ELI `http://data.europa.eu/eli/dir/2019/790/oj` | Texto publicado. EUR-Lex la muestra en vigor y sin actos que la modifiquen, solo con correcciones de errores | EUR-Lex |
| Directiva 2001/29/CE, relativa a la armonización de determinados aspectos de los derechos de autor y derechos afines en la sociedad de la información | CELEX 32001L0029 | Versión consolidada de 2019-06-06, CELEX 02001L0029-20190606 | EUR-Lex |
| Directiva 96/9/CE, sobre la protección jurídica de las bases de datos | CELEX 31996L0009 | Versión consolidada de 2019-06-06, CELEX 01996L0009-20190606 | EUR-Lex |
| Real Decreto-ley 24/2021, que transpone la Directiva (UE) 2019/790 en España | BOE-A-2021-17910, ELI `https://www.boe.es/eli/es/rdl/2021/11/02/24/con` | Texto consolidado, última actualización publicada el 2023-06-29 | BOE |
| Real Decreto Legislativo 1/1996, texto refundido de la Ley de Propiedad Intelectual (LPI) | BOE-A-1996-8930, ELI `https://www.boe.es/eli/es/rdlg/1996/04/12/1/con` | Texto consolidado, última actualización publicada el 2022-03-30 | BOE |
| Creative Commons Attribution 4.0 International (CC BY 4.0) | `https://creativecommons.org/licenses/by/4.0/legalcode.en` | Versión 4.0 | creativecommons.org |
| Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0) | `https://creativecommons.org/licenses/by-nc-nd/4.0/legalcode.en` | Versión 4.0 | creativecommons.org |

## 2. Resumen

| Pregunta | Situación actual: desarrollo personal | Situación futura: uso profesional del autor |
|---|---|---|
| ¿Se pueden usar las fuentes con licencia CC BY 4.0? | Sí | Sí |
| ¿Se pueden usar las fuentes con licencia CC BY-NC-ND 4.0? | Sí | Solo con una condición previa (CMP-019) |
| ¿Se pueden usar las fuentes sin licencia abierta y con reserva de minería de textos? | No, sin permiso del titular | No, sin permiso del titular |
| ¿Se pueden compilar catálogos con datos de fabricantes? | Sí, con condiciones (sección 8) | Sí, con condiciones (sección 8) |
| ¿Se redistribuye el corpus? | No | No |

## 3. Hechos de partida

- El corpus y los datos completos de catálogo están fuera de git y no se redistribuyen (artículo VII de la [constitución](../CONSTITUTION.md) y [ADR 0011](../adr/0011-data-storage-location.md)).
- Hay un único usuario, el autor ([DPIA.md](DPIA.md)). Nadie más accede al corpus ni a las respuestas.
- El autor reside en España, donde se descargan y procesan las fuentes.
- El código del proyecto es MIT ([LICENSE](../../LICENSE)). Esa licencia no cubre el corpus ni los datos de terceros ([LICENSING.md](LICENSING.md)).

## 4. Qué hace EasyOptics con cada fuente

| Acto | Derecho afectado | Base que lo cubre |
|---|---|---|
| Descargar el documento y guardar una copia local | Reproducción (artículo 2 de la Directiva 2001/29/CE) | La licencia de la fuente o la excepción de minería de textos y datos (sección 5) |
| Extraer el texto, trocearlo y guardar los fragmentos | Reproducción | Igual que el anterior |
| Calcular embeddings e índices de búsqueda | Reproducción y análisis automatizado | Igual que el anterior |
| Enviar fragmentos al LLM para generar una respuesta | Reproducción. Con el modelo local actual ([ADR 0006](../adr/0006-llm-provider-abstraction.md)), las copias son provisionales y se hacen en la máquina del autor. Con un proveedor externo, habría copias provisionales en el proveedor | La licencia de la fuente. Con un proveedor externo: el artículo 5.1 de la Directiva 2001/29/CE exime las copias provisionales transitorias o accesorias que forman parte de un proceso tecnológico para una utilización lícita, pero no cubriría las copias que el proveedor conserve más allá de ese proceso |
| Mostrar en la respuesta fragmentos literales o reformulados, con su cita | Reproducción y, si se reformula, transformación | La licencia de la fuente (secciones 6 y 7) |

## 5. Minería de textos y datos

### 5.1 Definición

El artículo 2.2 de la Directiva (UE) 2019/790 define la **minería de textos y datos** como toda técnica analítica automatizada destinada a analizar textos y datos en formato digital a fin de generar información que incluye, sin carácter exhaustivo, pautas, tendencias o correlaciones.

### 5.2 Excepción para la investigación científica (artículo 3)

Solo cubre las reproducciones y extracciones que hacen los organismos de investigación y las instituciones responsables del patrimonio cultural. El artículo 2.1 define el organismo de investigación como una universidad, un instituto de investigación u otra entidad cuyo principal objetivo sea la investigación científica. El autor, como particular, no lo es. **No se aplica.**

### 5.3 Excepción general (artículo 4 y artículo 67 del Real Decreto-ley 24/2021)

- El artículo 4.1 de la Directiva permite las reproducciones y extracciones de obras accesibles de forma legítima para fines de minería de textos y datos. El artículo 4.2 permite conservarlas el tiempo necesario para esos fines.
- El artículo 4.3 condiciona la excepción a que el titular no haya reservado expresamente ese uso de manera adecuada, como medios de lectura mecánica en el caso del contenido puesto a disposición del público en línea.
- En España, el artículo 67 del Real Decreto-ley 24/2021 transpone esta excepción: no hace falta autorización para las reproducciones de obras accesibles de forma legítima hechas con fines de minería de textos y datos (apartado 1), salvo que los titulares hayan reservado expresamente el uso de las obras a medios de lectura mecánica u otros medios adecuados (apartado 3).
- El artículo 7.1 de la Directiva declara inaplicables los contratos contrarios a las excepciones de los artículos 3, 5 y 6, pero **no** menciona el artículo 4. Los términos de uso de un editor pueden, por tanto, limitar la excepción general.

### 5.4 Qué cubre y qué no

- **Cubre** con razonable claridad la copia, la extracción y el análisis automatizado de los documentos para construir los índices de búsqueda, siempre que el acceso sea lícito y no haya reserva.
- **No está claro que cubra** la generación de respuestas que reproducen o reformulan fragmentos para el usuario. La definición habla de analizar para generar información como pautas, tendencias o correlaciones, no de reproducir el contenido. Este análisis no da por cubierta esa parte con la excepción.

**Conclusión:** la excepción de minería de textos y datos sirve como base complementaria para la ingesta, pero el uso completo de una fuente en EasyOptics tiene que estar cubierto por su licencia. Una fuente con reserva de minería de textos y sin licencia abierta no entra en el corpus sin permiso del titular (CMP-018).

### 5.5 Reserva de Elsevier en ScienceDirect

El pie de las páginas de ScienceDirect, consultado el 2026-12-03, dice: «All rights are reserved, including those for text and data mining, AI training, and similar technologies. For all open access content, the relevant licensing terms apply». Crossref registra además, para los artículos de Elsevier sin licencia abierta, una licencia `https://www.elsevier.com/legal/tdmrep-license`. Este análisis trata esa declaración como una reserva expresa en el sentido del artículo 4.3 para el contenido sin licencia abierta. Por eso, BCLA CLEAR 2021 queda excluido ([DATA-SOURCES.md](DATA-SOURCES.md)). El contenido de acceso abierto se rige por su licencia, como dice la propia frase.

## 6. Fuentes con licencia CC BY 4.0

- **Concesión (sección 2.a.1):** reproducir y compartir el material, en todo o en parte, y producir, reproducir y compartir material adaptado.
- **Excepciones legales (sección 2.a.2):** cuando se aplica una excepción o limitación legal, la licencia no se aplica a ese uso.
- **Condición (sección 3.a):** el reconocimiento solo es obligatorio al **compartir**, y la licencia define compartir como proporcionar el material al público (sección 1). Con un único usuario no hay puesta a disposición del público, pero las respuestas citan siempre su fuente (artículo II de la constitución) y [NOTICE](../../NOTICE) recoge la atribución.

**Conclusión:** se pueden usar en las dos situaciones.

## 7. Fuentes con licencia CC BY-NC-ND 4.0

- **Concesión (sección 2.a.1):** reproducir y compartir el material, en todo o en parte, solo para fines no comerciales, y producir y reproducir material adaptado, **sin compartirlo**, también solo para fines no comerciales.
- **No comercial (sección 1):** «not primarily intended for or directed towards commercial advantage or monetary compensation».
- **Material adaptado (sección 1):** el material derivado en el que el original se traduce, altera, ordena, transforma o modifica de forma que requiere permiso. Una respuesta que reformula fragmentos puede serlo. La licencia permite producirlo; lo que prohíbe es compartirlo.

### 7.1 Situación actual

El desarrollo personal y no comercial encaja en «no comercial». Las respuestas solo las ve el autor, así que no se comparte material adaptado. **Conclusión:** se pueden usar.

### 7.2 Situación futura

El uso en la actividad profesional del autor como óptico-optometrista puede estar dirigido a obtener una ventaja comercial. Este análisis no puede afirmar que encaje en «no comercial». La excepción de minería de textos y datos no resuelve la cuestión, porque no cubre con claridad la generación de respuestas (sección 5.4).

**Conclusión:** antes del uso profesional, las fuentes CC BY-NC-ND se retiran del corpus activo, salvo que haya un permiso del titular o un análisis aprobado por el humano en su propia issue que cubra ese uso (CMP-019).

## 8. Catálogos y fichas técnicas de fabricantes

### 8.1 Derecho *sui generis* sobre bases de datos

- La Directiva 96/9/CE considera base de datos la recopilación de obras, datos u otros elementos independientes dispuestos de manera sistemática o metódica y accesibles individualmente (artículo 1.2). Un catálogo de productos con sus parámetros puede serlo.
- El fabricante de la base de datos puede prohibir la **extracción** o la reutilización de la totalidad o de una parte sustancial de su contenido cuando su obtención, verificación o presentación haya requerido una inversión sustancial (artículo 7.1). La extracción es la transferencia a otro soporte (artículo 7.2.a). Tampoco se permite la extracción repetida o sistemática de partes no sustanciales que perjudique la explotación normal de la base (artículo 7.5).
- El usuario legítimo puede extraer partes no sustanciales (artículo 8.1).
- El artículo 67.7 del Real Decreto-ley 24/2021 permite extraer una parte sustancial, pero solo para minería de textos y datos. Compilar un catálogo consultable no es, con claridad, minería de textos y datos (sección 5.4).

### 8.2 Excel propios de catálogo

El autor compila los datos publicados por los fabricantes en hojas Excel propias. Copiar a otro soporte una parte sustancial del catálogo de un fabricante puede ser una extracción del artículo 7.1, aunque no se publique nada. Este análisis no puede descartarlo sin conocer cada fuente.

**Conclusión:** se pueden compilar con condiciones (CMP-021):
- cada fila guarda la fuente de la que procede ([DATA-MODEL.md](../DATA-MODEL.md));
- antes de compilar datos de un fabricante se revisan y registran sus condiciones de uso;
- si esas condiciones prohíben la extracción, sus datos no se compilan sin su permiso;
- los Excel y las cargas completas no se redistribuyen ([ADR 0011](../adr/0011-data-storage-location.md)).

### 8.3 Fichas técnicas

Una ficha técnica es un documento del fabricante protegido como cualquier otro texto. Entra en el corpus con el mismo procedimiento que las guías: licencia o condiciones de uso comprobadas, reserva de minería de textos comprobada y entrada en el manifiesto ([DATA-SOURCES.md](DATA-SOURCES.md)).

## 9. Citas en las respuestas

- El artículo 5.3.d de la Directiva 2001/29/CE permite a los Estados miembros una excepción de cita con fines como la crítica o la reseña, indicando la fuente y en la medida que exija el objetivo.
- En España, el artículo 32.1 de la LPI limita la cita a fines docentes o de investigación.

El uso profesional del autor no es docente ni de investigación, así que este análisis no se apoya en la excepción de cita. La base para mostrar fragmentos es la licencia de cada fuente. Aun así, los fragmentos literales se limitan a lo necesario para fundamentar la respuesta y van siempre con su cita (CMP-020).

## 10. Requisitos

- **CMP-017.** Ninguna fuente entra en el manifiesto sin comprobar antes, en la web del titular, su licencia y si hay reserva de minería de textos y datos. Ambas cosas se registran en el manifiesto con su URL y la fecha de comprobación ([DATA-SOURCES.md](DATA-SOURCES.md)).
- **CMP-018.** Una fuente sin licencia que cubra su uso en EasyOptics, o con reserva de minería de textos y datos, no entra en el corpus sin un permiso escrito del titular, guardado como prueba y referenciado en el manifiesto.
- **CMP-019.** Antes de la primera puesta en servicio, es decir, antes de cualquier uso profesional, las fuentes con licencia no comercial se retiran del corpus activo, salvo que un permiso del titular o un análisis aprobado por el humano en su propia issue cubra ese uso.
- **CMP-020.** Las respuestas muestran fragmentos literales solo en la medida necesaria para fundamentar la respuesta, siempre con su cita. EasyOptics no ofrece la descarga ni la consulta completa de los documentos del corpus. Desde F5 (#182), una afirmación no puede copiar más de 50 palabras seguidas de un fragmento; si lo hace, el sistema se abstiene. La API no devuelve el texto de los fragmentos ([004-guideline-qa.md](../features/004-guideline-qa.md)).
- **CMP-021.** Antes de compilar en los catálogos datos de un fabricante, se revisan y registran sus condiciones de uso. Si prohíben la extracción, sus datos no se compilan sin su permiso. Cada fila guarda su fuente.
- **CMP-022.** Este análisis, el inventario de fuentes y la política de licencias se revisan, en una issue propia, cuando ocurra cualquiera de los disparadores de la sección 11.

## 11. Disparadores de revisión

- **Primera puesta en servicio:** el autor empieza a usar EasyOptics en su práctica profesional. Antes, CMP-019 debe estar cumplido.
- **Uso por terceros o actividad comercial.** Las respuestas pasarían a mostrarse a otras personas, lo que en las licencias CC es compartir.
- **Redistribución** de cualquier parte del corpus o de los catálogos, o un cambio del [ADR 0011](../adr/0011-data-storage-location.md).
- **Cambio de licencia o de condiciones** de una fuente, o una reserva de minería de textos nueva.
- **Cambio normativo:** modificación de la Directiva (UE) 2019/790 o de su transposición española.

## 12. Documentos relacionados

- [Inventario de fuentes de datos](DATA-SOURCES.md).
- [Política de licencias](LICENSING.md).
- [NOTICE](../../NOTICE).
- [Finalidad prevista](../INTENDED-PURPOSE.md).
- [Ficha del sistema](../SYSTEM-CARD.md).
