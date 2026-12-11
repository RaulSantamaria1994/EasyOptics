# Finalidad prevista de EasyOptics

Este documento fija para qué sirve EasyOptics, quién lo usa y qué queda fuera. Es la referencia del artículo I de la constitución del proyecto y de los análisis del AI Act y del MDR. No contiene análisis jurídico: la calificación normativa está en [compliance/AI-ACT.md](compliance/AI-ACT.md) y [compliance/MDR.md](compliance/MDR.md).

## 1. Declaración de finalidad

EasyOptics es una herramienta de consulta de información de referencia para ópticos-optometristas. Responde preguntas sobre guías clínicas, siempre con citas a sus fuentes. No interviene en decisiones sobre pacientes concretos.

## 2. Usuarios previstos

- **CMP-001.** Los usuarios previstos son ópticos-optometristas en ejercicio. EasyOptics no está pensado para ningún otro colectivo.

## 3. Uso previsto

- **CMP-002.** EasyOptics se usa para consultar información de referencia mediante preguntas sobre guías clínicas. Las fuentes son TFOS DEWS III, IMI y BCLA CLEAR. Cada respuesta cita el documento, la sección y la página. Si las fuentes no contienen evidencia suficiente, el sistema lo dice y no responde.

### 3.1 Funcionalidades futuras

Estas funcionalidades forman parte del proyecto a futuro, pero **no** de la finalidad prevista actual. Lo decidió el humano el 2026-12-11, al cerrar F5 (#223). Cada una entra en la finalidad prevista mediante su propia enmienda de este documento, que revisa también los análisis del AI Act y del MDR:

- **Búsqueda paramétrica en catálogos de productos ópticos** (F6). Devolverá todos los productos cuyos parámetros publicados incluyen los valores consultados, sin ordenarlos por idoneidad para una persona ni seleccionar uno. Los valores se tratarán como parámetros de búsqueda, no como datos de un paciente, y no se asociarán a ninguna persona.
- **Router con tool calling** (F7), que decidirá si una consulta la atienden las guías o los catálogos.
- **Preguntas sobre fichas técnicas de fabricantes**, con las mismas citas y la misma abstención que las guías.

## 4. Exclusiones explícitas

- **CMP-003.** EasyOptics no diagnostica, no hace cribados y no interpreta signos, síntomas ni resultados de pruebas de una persona.
- **CMP-004.** EasyOptics no recomienda tratamientos ni productos para un paciente concreto.
- **CMP-005.** EasyOptics no procesa datos de pacientes. Se prohíbe introducirlos. Los datos identificativos que escriba el usuario se detectan y no se guardan ni se registran.
- **CMP-006.** EasyOptics no está destinado a pacientes ni al público general.

## 5. Funcionalidades que cambiarían la finalidad

Cualquiera de estas funcionalidades cambia la finalidad prevista. Para añadirla habría que enmendar la constitución y rehacer los análisis del AI Act y del MDR:

- **CMP-007.**
  - a) Interpretar signos, síntomas o resultados de pruebas para orientar un diagnóstico o un cribado.
  - b) Recomendar, ordenar por idoneidad o seleccionar un tratamiento o producto para un paciente concreto.
  - c) Calcular parámetros de adaptación o de prescripción a partir de medidas de un paciente, como la compensación por distancia al vértice, el cálculo de una lente tórica o la altura de montaje.
  - d) Predecir o seguir la evolución de una persona, por ejemplo la progresión de la miopía.
  - e) Guardar o procesar historias clínicas o datos de pacientes, o integrarse con sistemas de gestión clínica o con equipos de diagnóstico.
  - f) Abrir el uso a pacientes o al público general.

El [análisis MDR](compliance/MDR.md) estudia cuáles de ellas convertirían EasyOptics en producto sanitario y qué implicaría.

## 6. Aviso

- **FR-001.** La API incluye el aviso en cada respuesta.
- **FR-002.** La interfaz muestra el aviso de forma visible.

Texto exacto del aviso:

> EasyOptics ofrece información de referencia para ópticos-optometristas, extraída de guías clínicas. Las respuestas las genera un sistema de inteligencia artificial. No diagnostica ni recomienda tratamientos o productos para pacientes concretos, y no sustituye el juicio profesional. No introduzcas datos de pacientes. Comprueba siempre las fuentes citadas.

La segunda oración cumple el requisito CMP-008: informar de que se interactúa con un sistema de IA (artículo 50.1 del Reglamento (UE) 2024/1689). El análisis está en [compliance/AI-ACT.md](compliance/AI-ACT.md).

El aviso está solo en español. Cualquier cambio del texto se hace en este documento mediante su propia issue.

## 7. Textos de respuesta fijos

Estos textos los devuelve el sistema sin contenido generado. Los aprobó el humano en #227. Como el aviso, están solo en español, y cualquier cambio del texto se hace en este documento mediante su propia issue.

### 7.1 Consulta bloqueada por datos identificativos

Se devuelve cuando la consulta contiene datos que identifican a una persona (CMP-005 y CMP-012). La consulta no llega a ningún modelo y no se guarda (#229).

Texto exacto:

> Tu consulta parece contener datos que identifican a una persona. EasyOptics no admite datos de pacientes, así que la consulta no se ha enviado a ningún modelo ni se ha guardado. Vuelve a escribirla sin nombres, fechas de nacimiento, números de documento, direcciones, teléfonos ni otros datos que identifiquen a alguien.

### 7.2 Respuesta de tipo «fuera de la finalidad»

Se devuelve cuando la petición cae en una exclusión (CMP-003, CMP-004 y CMP-006) o en una funcionalidad que cambiaría la finalidad (CMP-007). Es la respuesta de tipo `out_of_scope` de FR-003 (#230).

Texto exacto:

> Esta petición queda fuera de la finalidad de EasyOptics. EasyOptics ofrece a ópticos-optometristas información de referencia de guías clínicas, con citas. No interpreta casos ni resultados de pruebas, no diagnostica, no recomienda tratamientos ni productos para un paciente, no calcula valores a partir de sus medidas, no predice su evolución, no guarda datos clínicos y no está destinado a pacientes ni al público. Puedes preguntar qué dicen las guías sobre el tema en general.

## 8. Documentos relacionados

- [Constitución](CONSTITUTION.md).
- AI Act, protección de datos y ficha del sistema: [compliance/AI-ACT.md](compliance/AI-ACT.md), [compliance/DPIA.md](compliance/DPIA.md) y [SYSTEM-CARD.md](SYSTEM-CARD.md).
- [Análisis de producto sanitario](compliance/MDR.md).
