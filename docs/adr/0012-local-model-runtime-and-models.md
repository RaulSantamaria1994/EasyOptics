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

### 1. Entorno de ejecución local: Ollama (`v0.40.22`)

Se elige **Ollama** (`ollama/ollama`), ya instalado en el equipo del autor. La versión fijada es la `v0.40.22`, que sustituye a la `v0.40.21` desde el 2026-12-12:

- **Origen:** lanzamiento oficial en GitHub `https://github.com/ollama/ollama/releases/tag/v0.40.22` (publicado el `2026-12-05T16:41:42Z`).
- **Licencia (`CMP-023`):** `MIT` (verificada en el archivo `LICENSE` de la etiqueta `v0.40.22`); **se acepta** según [LICENSING.md](../compliance/LICENSING.md), sección 2.
- **Hashes SHA-256 verificados el 2026-12-12 (`SEC-009`):**
  - `OllamaSetup.exe` (instalador Windows): `sha256:540e14f8a23d49aa0af3fdcd558e920834482b0c8dfcb8d61ae6356a923dd988`, igual en la API de GitHub y en `sha256sum.txt`.
  - `sha256sum.txt` de la release: `sha256:713fa2b0f5534b87a617839cc74f15a3a59cf6834225a03a761e55165095a0d6`, calculado sobre el archivo descargado e igual al de la API de GitHub.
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

### 4. Ventana de contexto: 18 000 tokens, pedida en cada petición

La aplicación pide la ventana a Ollama (`num_ctx`) en cada petición de generación y del juez. No usa la de por defecto. Es una decisión del humano del 2026-12-12.

- **De dónde sale:** el código multiplica el límite de 6000 tokens por consulta (`SEC-002`) por los 3 caracteres por token con que se estima la entrada (`LLM_CONTEXT_TOKENS`, en `answering.py`). Si cambia uno de los dos, la ventana cambia con él.
- **Qué cubre:** el peor caso previsto, un token por carácter. El límite admite como mucho 14 928 caracteres de entrada. Con los 1024 tokens de respuesta son 15 952, y quedan 2048 para la plantilla de chat.
- **Por qué no la de por defecto:** con menos de 24 GiB de VRAM es de 4096 tokens ([documentación de Ollama](https://docs.ollama.com/context-length), consultada el 2026-12-12), menos que el límite por consulta. Si la entrada no cabe, Ollama la recorta sin devolver error: conserva los primeros tokens, 4 en los registros de este equipo, y la mitad final del resto. Así se pierde casi todo el prompt del sistema.
- **Por qué no 6000 ni 8192:** la estimación de 3 caracteres por token puede quedarse corta. De 113 fragmentos del corpus medidos con el tokenizador de Qwen3-14B, 5 tienen menos de 3 caracteres por token, con un mínimo de 2,18. La entrada más larga de los registros tiene 8219 tokens.
- **Si la entrada no cabe:** la petición lleva `truncate` y `shift` a `false`. Ollama responde HTTP 400, el cliente lanza `OllamaError` y la API devuelve `503`. Sin esos campos valen `true`, y Ollama recorta la entrada o descarta parte de ella mientras genera.
- **Fuente del recorte y de los dos campos:** la documentación no explica el recorte en `/api/chat`. Está en el código de la etiqueta `v0.40.22`, en `api/types.go` y `llm/llama_server.go`, consultado el 2026-12-12.

Medidas del 2026-12-12 en el equipo del autor, con Ollama `0.40.22` y la ventana de 18 000 tokens:

| Medida | Resultado |
|---|---|
| Entradas de 5027 y de 14 927 tokens | Procesadas completas, sin avisos de recorte ni de desplazamiento del contexto en el registro |
| Entrada de 20 000 cifras | `OllamaError` (HTTP 400) |
| `qwen3:14b-q4_K_M` y `bge-m3:567m` cargados a la vez | Los dos al 100 % en la GPU |
| Memoria de la GPU con los dos modelos | 14 966 MiB usados y 1142 MiB libres, de 16 380 MiB. Antes de cargarlos, otras aplicaciones ocupaban 2553 MiB |
| Velocidad de generación | 28,2 tokens por segundo |

### Consecuencias

- **Bueno:** entorno (`MIT`) y pesos (`Apache-2.0`) sin restricciones comerciales ni de atribución adicionales; `qwen3:14b-q4_K_M` (`~8.64 GiB` de pesos) deja margen en `16 GiB` de VRAM para contexto y embeddings; el runner de CI sigue siendo rápido y sin secretos ni descargas pesadas.
- **Malo:** la evaluación real depende de la disponibilidad de la máquina del autor, y actualizar la versión del runtime o del modelo exige verificar y registrar los nuevos hashes en este ADR. Con la ventana de 18 000 tokens, el margen de memoria de la GPU es estrecho y depende de lo que ocupen otras aplicaciones.

### Confirmación

- En #126: comprobación de escucha exclusiva en `127.0.0.1` (`SEC-013`).
- En #143: check de CI que valida la correspondencia del informe con el último commit y las reglas de regresión.
- En F5: calibración del modelo juez frente al experto (`NFR-011`) y registro de las capacidades y limitaciones observadas en [SYSTEM-CARD.md](../SYSTEM-CARD.md), sección 6.
- Al cambiar la versión de Ollama: repetir las medidas de la sección 4. `truncate` y `shift` no están en la documentación de `/api/chat`, y otra versión podría ignorarlos.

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

## Anexo: modelo reranker importado (#177, 2026-12-09)

El [ADR 0004](0004-hybrid-search-with-reranker.md) prevé un reranker local. Se registra aquí, y no en un ADR nuevo, porque **el entorno de ejecución no cambia**: era el mismo Ollama, entonces en la `v0.40.21` (decisión humana en #177).

- **Por qué se importa:**
  - Ollama `v0.40.21` no tiene un endpoint de reranking: no hay ruta `rerank` en `server/routes.go` ni la capacidad correspondiente en `types/model/capability.go`.
  - Su biblioteca oficial no publica modelos reranker.
  - Sí devuelve logprobs en `/api/generate`, así que se usa un reranker basado en LLM.
- **Modelo:** `Qwen/Qwen3-Reranker-0.6B` (Hugging Face), revisión `e61197ed45024b0ed8a2d74b80b4d909f1255473`, con 595,78 M de parámetros. Cada archivo usado se verificó contra la API de Hugging Face:
  - `model.safetensors` (`1 191 588 280` bytes): `sha256:27cd75a405b9c1b46b59abfd88aaa209e6fed2a1972cde9b70e7659537c5e65b`
  - `tokenizer.json`: `sha256:aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4`
  - Objetos git: `config.json` `39784456e9de7a06590f8a4a38760ac1fb38d65e`, `generation_config.json` `e4f1d3193e99a3e5d7047edf56e93a6e933fa31b`, `tokenizer_config.json` `7345216a0785dc7086e8c245b2a9d3896ce2b756`, `vocab.json` `4783fe10ac3adce15ac8f358ef5462739852c569`, `merges.txt` `31349551d90c7606f325fe0f11bbb8bd5fa0d7c7` y `README.md` `b8bfdef6c3cd9297bf8f5965c87edbee65a444aa`.
- **Licencia (`CMP-023`):** `apache-2.0`, según la cabecera del README de la revisión, que no incluye un archivo LICENSE. **Se acepta** según [LICENSING.md](../compliance/LICENSING.md), sección 2.
- **Conversión a GGUF:**
  - **Por qué hace falta:** en este equipo con Windows, `ollama create` sobre *safetensors* falla con «MLX runtime is not available».
  - **Herramienta:** `llama.cpp` en la etiqueta `v1.1.1` (commit `1579b02545274244eb159d204218d8dfab37baf0`, licencia MIT). Se ejecutó `convert_hf_to_gguf.py --outtype f16` en un entorno virtual temporal fuera del proyecto (Python 3.12, `torch==2.11.0+cpu`, `transformers==4.57.6`). **El proyecto no gana dependencias.**
  - **Entrada:** los archivos listados, salvo `README.md`. Con el README, el conversor detecta «# Qwen3-Reranker» y genera un GGUF de «pooling RANK» para `llama-server --reranking`, que Ollama no ejecuta. Sin él, convierte los mismos pesos como `Qwen3ForCausalLM`, que es como los usa el ejemplo oficial de la ficha: logits de «yes» y «no» en el último token.
  - **Resultado:** GGUF de `1 197 629 248` bytes, `sha256:74b79f13b4296bff8b9964b878f0dbd5b9b478377b74d5de3783b21a8ad7ef3a`. **Es reproducible:** una segunda conversión dio el mismo hash.
- **Modelo en Ollama:** `easyoptics-qwen3-reranker:0.6b-e61197e-f16`, con digest `b7648cc79829666b374ee71c7ccf0c4a466bc45ac43664fc80a66c26c65e6d3d`. Modelfile: `FROM` el GGUF, `TEMPLATE """{{ .Prompt }}"""`, `temperature 0` y `num_ctx 4096`. `OllamaReranker` comprueba este digest antes del primer uso (`SEC-009`).
- **Uso:**
  - Una llamada a `/api/generate` por candidato, con el prompt oficial en modo `raw`, `num_predict: 1` y `top_logprobs: 20`.
  - **Puntuación:** `softmax(logprob_yes, logprob_no)`.
  - Las marcas `<|` y `|>` de la pregunta y del fragmento se neutralizan para que no puedan cerrar la plantilla.
  - **Instrucción configurable:** la del dominio por defecto (decisión humana en #177) o la oficial de la ficha.
  - **10 candidatos por defecto** (decisión humana en #177): con 20, la p95 de la recuperación superaba NFR-006 en este equipo.
  - Los valores finales se fijan en #178.
- **Pasos para reproducirlo:** [COMMANDS.md](../COMMANDS.md), «Modelo reranker».

