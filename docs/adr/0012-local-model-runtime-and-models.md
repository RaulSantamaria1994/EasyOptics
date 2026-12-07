---
status: accepted
date: 2026-12-07
decision-makers: RaulSantamaria1994
---

# Entorno de ejecución local, modelos de generación y juez y lugar de la evaluación

## Contexto y problema

Por decisión provisional del [ADR 0006](0006-llm-provider-abstraction.md) (#29 y #31), EasyOptics ejecuta el LLM en local tanto para la generación de respuestas (F5) como para el papel de juez en la evaluación ([EVALUATION.md](../EVALUATION.md), sección 2). Para implantar la evaluación de F4 y preparar los adaptadores detrás de `LLMClient` y `EmbeddingModel`, hace falta decidir:

- el entorno de ejecución local;
- el modelo de generación y el modelo juez, con su origen verificable, versión fijada, hash y licencia (`SEC-009` y `CMP-023`);
- si la evaluación corre en el runner de la CI o en la máquina del autor (`EVALUATION.md`, sección 7).

## Factores de decisión

- **Ejecución local en el hardware disponible:** el equipo de desarrollo dispone de una GPU `NVIDIA GeForce RTX 4060 Ti` (`16380 MiB` VRAM) y no envía datos a terceros ([DPIA.md](../compliance/DPIA.md), sección 6).
- **Licencia compatible (`CMP-023`):** prioridad a licencias aceptadas sin restricciones en [LICENSING.md](../compliance/LICENSING.md) (`MIT`, `BSD` o `Apache-2.0`).
- **Trazabilidad e integridad (`SEC-009`):** origen oficial verificable, etiqueta o versión fijada y digest SHA-256 registrado.
- **Capacidades:** soporte multilingüe (español e inglés), *tool calling* y seguimiento de instrucciones dentro de `16 GiB` de VRAM, dejando margen para la ventana de contexto y el modelo de embeddings local ([ADR 0003](0003-multilingual-embedding-model.md)).
- **Viabilidad de la evaluación (`EVALUATION.md`, sección 7):** el corpus no está en git ([ADR 0011](0011-data-storage-location.md)) y los runners gratuitos de GitHub Actions (`ubuntu-latest`) no tienen GPU.

## Opciones consideradas

### Entorno local

- **A. Ollama** (licencia `MIT`, servidor HTTP local en `127.0.0.1`).
- **B. `llama.cpp` / `vLLM` gestionados aparte.**

### Modelos de generación y juez

- **A. Modelo único `qwen3:14b-q4_K_M`** (`14.8B`, GGUF `Q4_K_M`, licencia `Apache-2.0`), usado como modelo de generación y como juez inicial.
- **B. Modelo único más pequeño (`qwen3:8b`, `8.2B`, `Apache-2.0`) o generación previa (`qwen2.5:14b`, `14.8B`, `Apache-2.0`).**
- **C. Modelo `llama3.2` ya descargado en local o dos modelos distintos desde el inicio** (`llama3.2` usa *Llama 3.2 Community License*, que requiere revisión en [LICENSING.md](../compliance/LICENSING.md)).

### Dónde corre la evaluación

- **A. En la máquina del autor**, con comprobación del informe en la CI (`#143`).
- **B. En el runner de GitHub Actions (`ubuntu-latest`).**

## Decisión

Decisiones confirmadas por el humano en la issue #125:

### 1. Entorno de ejecución local: Ollama (`v0.40.21`)

Se elige **Ollama** (`ollama/ollama`, versión `v0.40.21`, ya instalada en el equipo del autor):

- **Origen:** lanzamiento oficial en GitHub `https://github.com/ollama/ollama/releases/tag/v0.40.21` (publicado el `2026-12-04T03:20:31Z`).
- **Licencia (`CMP-023`):** `MIT` (verificada en el repositorio `ollama/ollama`); **se acepta** según [LICENSING.md](../compliance/LICENSING.md), sección 2.
- **Hashes SHA-256 verificados (`SEC-009`):**
  - `OllamaSetup.exe` (instalador Windows): `sha256:613c3d713a2b2e40a24782a96a36748260e147c847d7be2d38a1666752db5cd2`
  - `sha256sum.txt` de la release: `sha256:cf145626ee790b61dd1bfc468a3e3573399a33d6fb82ba1284fd160aed331724`
- **Aislamiento de red (`SEC-013`):** la restricción del servicio a `127.0.0.1` y su comprobación desde otra máquina se realizan en la issue #126.

### 2. Modelo de generación y modelo juez: `qwen3:14b-q4_K_M`

Se elige un **único modelo** para generación y juez inicial: **`qwen3:14b-q4_K_M`** (Qwen3-14B de Alibaba `Qwen`, `14.8B` parámetros, formato `gguf`, cuantización `Q4_K_M`, capa de pesos de `9 276 184 896` bytes):

- **Origen:** biblioteca oficial de Ollama (`https://ollama.com/library/qwen3`, manifiesto OCI en `https://registry.ollama.ai/v2/library/qwen3/manifests/14b-q4_K_M`), verificado el `2026-12-07`.
- **Versión fijada:** etiqueta `qwen3:14b-q4_K_M` (coincide en la fecha de verificación con el alias `qwen3:14b`).
- **Hashes SHA-256 verificados (`SEC-009`):**
  - Manifiesto OCI (`14b-q4_K_M`): `sha256:bdbd181c33f2ed1b31c972991882db3cf4d192569092138a7d29e973cd9debe8`
  - Capa de pesos (`model`): `sha256:a8cc1361f3145dc01f6d77c6c82c9116b9ffe3c97b34716fe20418455876c40e`
  - Capa de licencia (`license`): `sha256:d18a5cc71b84bc4af394a31116bd3932b42241de70c77d2b76d69a314ec8aa12`
- **Licencia (`CMP-023`):** `Apache-2.0` (`Apache License, Version 2.0, January 2004`, verificada directamente en la capa de licencia del manifiesto OCI). **Se acepta** sin restricciones adicionales según [LICENSING.md](../compliance/LICENSING.md), sección 2.
- **Calibración (`NFR-011`):** la capacidad del modelo como juez se calibrará en F5 frente a las notas del experto. Si no alcanza el acuerdo mínimo aceptable, no bloqueará fusiones y se ajustará o se sustituirá por un modelo juez dedicado en una actualización de este ADR.

### 3. Lugar de ejecución de la evaluación: máquina del autor

La evaluación real corre **en la máquina del autor** ([EVALUATION.md](../EVALUATION.md), sección 7):

- Los runners estándar de GitHub Actions (`ubuntu-latest`) carecen de GPU para ejecutar modelos locales de `14.8B` en tiempo razonable y no contienen ni las descargas locales ni los PDFs del corpus ([ADR 0011](0011-data-storage-location.md)).
- En cada PR afectado, el autor ejecuta la evaluación en local y adjunta el informe de resultados; el check requerido de CI (#143) comprueba de forma determinista que el informe corresponde al último commit del PR y que cumple las tres reglas de regresión de [EVALUATION.md](../EVALUATION.md), sección 6.3 (incluida `NFR-008` sin tolerancia).

### Consecuencias

- **Bueno:** entorno (`MIT`) y pesos (`Apache-2.0`) sin restricciones comerciales ni de atribución adicionales; `qwen3:14b-q4_K_M` (`~8.64 GiB` de pesos) deja margen en `16 GiB` de VRAM para contexto y embeddings; el runner de CI sigue siendo rápido y sin secretos ni descargas pesadas.
- **Malo:** la evaluación real depende de la disponibilidad de la máquina del autor, y actualizar la versión del runtime o del modelo exige verificar y registrar los nuevos hashes en este ADR.

### Confirmación

- En #126: comprobación de escucha exclusiva en `127.0.0.1` (`SEC-013`).
- En #143: check de CI que valida la correspondencia del informe con el último commit y las reglas de regresión.
- En F5: calibración del modelo juez frente al experto (`NFR-011`) y registro de las capacidades y limitaciones observadas en [SYSTEM-CARD.md](../SYSTEM-CARD.md), sección 6.

## Pros y contras de las opciones

### Entorno local

- **Ollama (elegida):** ya instalado en el equipo, licencia `MIT`, API local unificada para LLM y embeddings (`#139`) y manifiestos con digest SHA-256 por capa. Contras: depende de fijar etiquetas y hashes para evitar derivas silenciosas.
- **`llama.cpp` / `vLLM` aparte:** más control de bajo nivel sobre servidores y parámetros, pero añade operación innecesaria en esta fase (YAGNI).

### Modelos

- **`qwen3:14b-q4_K_M` único (elegida):** licencia `Apache-2.0`, `14.8B` parámetros en `Q4_K_M` dentro de `16 GiB` VRAM, soporte nativo de *tool calling* y multilingüe español/inglés, y un solo modelo que cargar en memoria. Contras: si en F5 no alcanza el acuerdo mínimo como juez, habrá que separarlo o ajustarlo.
- **`qwen3:8b` o `qwen2.5:14b`:** ambos `Apache-2.0`; el de `8.2B` sacrifica capacidad en español y razonamiento sobre citas, y `qwen2.5` es la generación previa.
- **`llama3.2` o dos modelos distintos:** `llama3.2` (`3B`) es más limitado y su licencia requiere aprobación específica en [LICENSING.md](../compliance/LICENSING.md); mantener dos modelos distintos desde F4 complica la gestión de VRAM antes de tener datos de calibración.

### Lugar de la evaluación

- **Máquina del autor + validación en CI (elegida):** aprovecha la GPU local y el corpus local sin costes de runners con GPU ni exponer documentos de terceros. Contras: exige adjuntar el informe en cada PR afectado.
- **Runner de CI:** inviable sin GPU dedicada ni corpus disponible en GitHub.
