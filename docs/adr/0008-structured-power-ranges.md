---
status: accepted
date: 2026-12-03
decision-makers: RaulSantamaria1994
---

# Guardar los rangos de parámetros como filas de disponibilidad estructuradas

## Contexto y problema

Las hojas de catálogo actuales tienen los rangos en texto libre, por ejemplo «-6.00 a -0.25 (0.25)». Así no se puede responder «¿qué lentes llegan a -9.50 con cilindro -2.25 a 10°?». Un rango tiene un valor inicial, un valor final y un paso. En las lentes tóricas la disponibilidad combina esfera, cilindro y eje, y un mismo producto puede tener varios tramos con pasos distintos. Hay que decidir cómo se guardan.

## Factores de decisión

- Consultar si un valor concreto está disponible, respetando el paso.
- Representar combinaciones de varios parámetros (esfera × cilindro × eje, adición…).
- Exactitud decimal: los valores en dioptrías no deben sufrir errores de coma flotante.
- Rangos distintos por mercado y por versión del producto (artículo XIII de la [constitución](../CONSTITUTION.md)).
- Rendimiento con NFR-002 filas ([DATA-MODEL.md](../DATA-MODEL.md)).

## Opciones consideradas

- A. Filas de disponibilidad con `desde`, `hasta` y `paso` en `numeric`, agrupadas en bloques de disponibilidad.
- B. Tipo de rango de PostgreSQL (`numrange`) por parámetro.
- C. Texto libre, como en las hojas actuales.
- D. Enumerar cada valor disponible como una fila.

## Decisión

Se elige la **opción A**:

- **Bloque de disponibilidad** (`availability_block`): pertenece a un producto, un mercado y una versión de catálogo. Representa una combinación válida, por ejemplo «esfera -6.00 a -0.25 en pasos de 0.25, con cilindro -0.75 a -2.25 en pasos de 0.50 y ejes de 10° a 180° en pasos de 10°».
- **Fila de disponibilidad** (`availability_range`): pertenece a un bloque. Tiene el parámetro (esfera, cilindro, eje, adición, curva base, diámetro…), `desde`, `hasta` y `paso` en `numeric`, y la unidad. Un valor único se guarda con `desde` igual a `hasta`.
- **Consulta:** un producto cumple si existe un bloque en el que **todos** los parámetros pedidos caen dentro de su rango y coinciden con el paso, es decir, `(valor - desde)` es múltiplo de `paso`.
- **Optimización opcional:** una columna `numrange` generada a partir de `desde` y `hasta`, con índice GiST, para acelerar el filtro antes de comprobar el paso. Se decide en F6 o F9 según las pruebas de carga.

La conversión del texto de las hojas a esta estructura forma parte de F6 y pasa por la validación y la revisión del experto.

### Consecuencias

- Bueno: consultas exactas sobre combinaciones de parámetros, con su paso.
- Bueno: `numeric` evita los errores de redondeo.
- Malo: la conversión desde el texto necesita un parser y revisión humana. Un rango mal convertido daría resultados erróneos.

### Confirmación

- Tests en F6 con rangos de varios tramos, valores únicos y combinaciones tóricas.
- Comprobaciones de calidad en cada ingesta: `desde ≤ hasta`, `paso > 0`, `hasta` alcanzable desde `desde` con ese paso, y unidad presente.

## Pros y contras de las opciones

### A. Filas de disponibilidad con bloques

- Bueno: expresa el paso y las combinaciones.
- Malo: necesita más tablas y consultas con `EXISTS`.

### B. `numrange`

- Bueno: es un tipo nativo con operadores de contención e índices GiST.
- Malo: no guarda el paso ni, por sí solo, las combinaciones entre parámetros. Se aprovecha como optimización dentro de la opción A.

### C. Texto libre

- Malo: no se puede consultar. Lo descarta el plan del proyecto.

### D. Un valor por fila

- Bueno: la consulta es trivial.
- Malo: el número de filas crece en combinaciones (esfera × cilindro × eje) y supera con mucho NFR-002.
