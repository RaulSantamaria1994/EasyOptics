# Comandos de EasyOptics

Este documento reúne los comandos reales para trabajar en local con el proyecto.

## Instalación

1. Instala las dependencias fijadas en [uv.lock](../uv.lock) dentro de `.venv`:

   ```bash
   uv sync --locked
   ```

2. Instala los hooks locales de `pre-commit` (Ruff, mypy y gitleaks):

   ```bash
   uv run pre-commit install
   ```

3. Crea tu archivo `.env` a partir de [.env.example](../.env.example) y rellena los valores (nunca lo subas a git):

   - PowerShell:

     ```powershell
     Copy-Item .env.example .env
     ```

   - Bash:

     ```bash
     cp .env.example .env
     ```

4. Configura las exclusiones locales en `.git/info/exclude` según [CONTRIBUTING.md](../CONTRIBUTING.md#exclusiones-locales-de-git).

5. Añade a `.env` el token de GitHub del paquete delivery-workflow, que lleva el ciclo de las tareas (ver [AGENTS.md](../AGENTS.md)): un token clásico de tu cuenta con los permisos `repo` y `read:org`, en la línea `FORGE_TOKEN=…`. Comprueba el estado con `/check-status` desde Claude Code.

> [!NOTE]
> Si el puerto `5432` ya está ocupado en tu máquina (por ejemplo, por otro PostgreSQL), Docker Compose fallará con `port is already allocated`. Fija un puerto libre en `POSTGRES_PORT` dentro de `.env` y usa ese mismo puerto en `DATABASE_URL` y en `EASYOPTICS_TEST_DATABASE_URL`. [compose.yaml](../compose.yaml) enlaza el puerto solo en `127.0.0.1`.

### Paquete delivery-workflow

El paquete está instalado con [APM](https://github.com/microsoft/apm) y fijado en [apm.yml](../apm.yml) (#246). Sus skills y agentes están en `.claude/` dentro del repositorio, así que un clon nuevo no necesita `apm install`. [apm.lock.yaml](../apm.lock.yaml) registra el commit y los hashes de lo instalado, y [.mcp.json](../.mcp.json) configura el servidor MCP `eur-lex` del paquete.

Cambiar la versión del paquete es una tarea propia, con su issue (artículo XII de la constitución):

```bash
apm install venturars/delivery-workflow#<tag> --target claude
```

Después de instalar:

- borra el `.gitignore` que crea APM: las exclusiones son locales y `apm_modules/` ya está en ellas ([CONTRIBUTING.md](../CONTRIBUTING.md#exclusiones-locales-de-git));
- añade a git los ficheros cambiados por nombre.

> [!WARNING]
> Con APM 0.39.3 y 0.40.1 en Windows, volver a instalar desde el lock (`apm install` o `apm install --frozen`) falla con «Content hash mismatch», aunque el tag no haya cambiado. Después de instalar, APM añade al paquete un `LICENSE` en cada skill y `.apm-pin`, y el hash deja de coincidir con el que guardó. No es un cambio del paquete. Mientras no se corrija, no hace falta volver a instalar: los ficheros de `.claude/` ya están en el repositorio.

## Base de datos

PostgreSQL 16 con pgvector 0.8.7 se ejecuta en Docker mediante [compose.yaml](../compose.yaml):

- **Arrancar y esperar a que esté listo:**

  ```bash
  docker compose up -d --wait
  ```

- **Crear la base de datos desechable para tests** (Docker Compose crea `POSTGRES_DB`, no la base de datos de tests; usa el nombre que hayas puesto en `EASYOPTICS_TEST_DATABASE_URL`):

  ```bash
  docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE DATABASE easyoptics_test"'
  ```

- **Aplicar migraciones con Alembic** (Alembic no lee `.env` por su cuenta; hay que cargarlo con `uv run --env-file .env`):

  ```bash
  uv run --env-file .env alembic upgrade head
  ```

- **Revertir migraciones:**

  ```bash
  uv run --env-file .env alembic downgrade -1
  uv run --env-file .env alembic downgrade base
  ```

- **Detener el contenedor conservando los datos:**

  ```bash
  docker compose down
  ```

> [!IMPORTANT]
> [docker/initdb/10-create-roles.sh](../docker/initdb/10-create-roles.sh) solo se ejecuta cuando el volumen `easyoptics-db-data` está vacío. Si tenías un volumen creado antes de añadir los roles `easyoptics_query` y `easyoptics_ingest`, hay que recrearlo con `docker compose down -v` (borra todos los datos locales).

## Tests

Orden completo en el primer arranque local:

1. `.env` completo a partir de `.env.example`.
2. `docker compose up -d --wait`.
3. Crear la base de datos de tests (`CREATE DATABASE easyoptics_test`).
4. `uv run --env-file .env alembic upgrade head`.
5. `uv run --env-file .env pytest -rs`.

Comandos de ejecución:

- **Toda la batería (unitarios e integración):** `pytest` tampoco lee `.env` por sí solo; si falta `EASYOPTICS_TEST_DATABASE_URL`, los tests marcados con `integration` se saltan en local:

  ```bash
  uv run --env-file .env pytest -rs
  ```

- **Solo tests unitarios (sin base de datos):**

  ```bash
  uv run pytest -m "not integration" -rs
  ```

## Lint, formato y tipado

- **Lint con Ruff:**

  ```bash
  uv run ruff check .
  ```

- **Comprobar formato con Ruff** (para aplicar formato, sustituye `--check` o quita `--check`):

  ```bash
  uv run ruff format --check .
  uv run ruff format .
  ```

- **Comprobación de tipos con mypy:**

  ```bash
  uv run mypy
  ```

- **Ejecutar todos los hooks de `pre-commit` manualmente:**

  ```bash
  uv run pre-commit run --all-files
  ```

## Escaneo de seguridad

- **Análisis estático con Bandit:**

  ```bash
  uv run bandit -c pyproject.toml -r src scripts migrations
  ```

- **Auditoría de dependencias fijadas en `uv.lock` con `pip-audit`** (los ejemplos exportan a la carpeta temporal del sistema para no dejar archivos generados en el repositorio):

  - PowerShell:

    ```powershell
    uv export --frozen --format requirements-txt --no-emit-project --all-groups --output-file "$env:TEMP\easyoptics-requirements.txt"
    uv run pip-audit -r "$env:TEMP\easyoptics-requirements.txt" --require-hashes --disable-pip --strict
    ```

  - Bash:

    ```bash
    uv export --frozen --format requirements-txt --no-emit-project --all-groups --output-file /tmp/easyoptics-requirements.txt
    uv run pip-audit -r /tmp/easyoptics-requirements.txt --require-hashes --disable-pip --strict
    ```

- **Generación del SBOM (CycloneDX JSON) y comprobación de licencias** (contra [license-policy.toml](../license-policy.toml)):

  - PowerShell:

    ```powershell
    uv run cyclonedx-py environment --pyproject pyproject.toml --mc-type application --of JSON --output-reproducible -o "$env:TEMP\easyoptics-sbom.cdx.json" .venv
    uv run python scripts/check_licenses.py --sbom "$env:TEMP\easyoptics-sbom.cdx.json"
    ```

  - Bash:

    ```bash
    uv run cyclonedx-py environment --pyproject pyproject.toml --mc-type application --of JSON --output-reproducible -o /tmp/easyoptics-sbom.cdx.json .venv
    uv run python scripts/check_licenses.py --sbom /tmp/easyoptics-sbom.cdx.json
    ```

- **Detección de secretos con `gitleaks`:**

  - Cambios preparados mediante `pre-commit` (también se ejecuta automáticamente en cada `git commit`):

    ```bash
    uv run pre-commit run gitleaks --all-files
    ```

  - Historial completo (requiere tener el binario `gitleaks` instalado en local, igual que en la CI):

    ```bash
    gitleaks git --redact --no-banner --verbose .
    ```

## Ingesta del corpus

La CLI `easyoptics-ingest` gestiona el ciclo completo de las fuentes documentales (`staging` → `validated` → `reviewed` → `published` → `retired`) según el [ADR 0009](adr/0009-incremental-idempotent-ingestion.md) y [DATA-MODEL.md](DATA-MODEL.md).

### Requisitos previos

1. **Variables de entorno en `.env`:** `DATABASE_URL` y `EASYOPTICS_INGEST_DB_PASSWORD`. La CLI sustituye siempre el usuario de `DATABASE_URL` por el rol `easyoptics_ingest` (`SEC-004`), sin privilegios de cambio de esquema.
2. **Base de datos migrada:** tener PostgreSQL levantado y las migraciones aplicadas (`uv run --env-file .env alembic upgrade head`).
3. **Modelo de embeddings (opcional en `ingest`, obligatorio en `embed`):** `EASYOPTICS_EMBEDDING_MODEL` y, si quieres fijarlos, `EASYOPTICS_EMBEDDING_VERSION` y `EASYOPTICS_EMBEDDING_DIMENSIONS` en `.env`. También se pueden pasar como opciones. El modelo elegido es `bge-m3:567m` ([ADR 0003](adr/0003-multilingual-embedding-model.md)), servido por Ollama solo en local (sección [Modelos locales](#modelos-locales-ollama)).
4. **Fuentes registradas y descargadas a mano:** cada PDF vive en `data/` (`<source_id>.pdf`) con su entrada comprobada en [data/sources.manifest.yaml](../data/sources.manifest.yaml) ([DATA-SOURCES.md](compliance/DATA-SOURCES.md), sección 2). Los PDF nunca se suben a git ([ADR 0011](adr/0011-data-storage-location.md)).

> [!NOTE]
> `easyoptics-ingest ingest` genera los embeddings de los fragmentos nuevos solo si se indica un modelo (`--embedding-model` o `EASYOPTICS_EMBEDDING_MODEL`). Omite las fuentes con `kind: catalog`, que se importan en la Fase 6.

### Subcomandos

Todos los comandos se ejecutan cargando `.env` con `uv`:

```bash
uv run --env-file .env easyoptics-ingest --help
```

- **1. Ingesta incremental en `staging`** (admite solo archivos con entrada válida en el manifiesto, `sha256` coincidente y licencia/TDM permitidos; omite las versiones ya cargadas con el mismo `sha256`, el mismo texto extraído y las mismas rutas de sección). Si el PDF es el mismo pero cambian su texto extraído o sus rutas de sección, por ejemplo tras cambiar el extractor, carga una versión nueva en `staging` que pasa por validación, revisión y publicación; al publicarla se retira la anterior (#206, #205). Para comparar el texto, extrae todos los PDF en cada ejecución:

  ```bash
  uv run --env-file .env easyoptics-ingest ingest
  uv run --env-file .env easyoptics-ingest ingest --data-dir data --manifest data/sources.manifest.yaml
  ```

  Devuelve `0` si no hay rechazos ni errores de manifiesto, y `1` si se rechaza algún archivo candidato.

- **2. Validación automática (`staging` → `validated`)** (comprueba presencia/derechos/`sha256` en el manifiesto, campos obligatorios, integridad `content_hash`, rangos de página y continuidad de índices; lo que falla se queda íntegro en `staging`):

  ```bash
  uv run --env-file .env easyoptics-ingest validate
  uv run --env-file .env easyoptics-ingest validate --manifest data/sources.manifest.yaml --source-id <id>
  ```

  Devuelve `0` si todas las versiones evaluadas pasan (o no hay nada pendiente en `staging`) y `1` si alguna queda bloqueada en `staging`.

- **3. Revisión experta (`validated` → `reviewed`):**

  - Listar las versiones pendientes en `validated` (admite filtro opcional por fuente):

    ```bash
    uv run --env-file .env easyoptics-ingest review --list
    uv run --env-file .env easyoptics-ingest review --list --source-id <id>
    ```

  - Marcar como `reviewed` una versión concreta o las versiones `validated` de una fuente:

    ```bash
    uv run --env-file .env easyoptics-ingest review --version-id <id_version>
    uv run --env-file .env easyoptics-ingest review --source-id <id>
    ```

- **4. Publicación (`reviewed` → `published`)** (rechaza con código `1` cualquier versión que no esté en estado `reviewed`; si la fuente ya tenía otra versión en `published`, pasa automáticamente la anterior a `retired` con `retired_at`):

  ```bash
  uv run --env-file .env easyoptics-ingest publish --version-id <id_version>
  uv run --env-file .env easyoptics-ingest publish --source-id <id>
  ```

- **5. Retirada no destructiva de una fuente (`retired`)** (marca todas las versiones no retiradas y sus fragmentos como `retired` con fecha de fin de vigencia sin borrar ningún registro; idempotente al repetir):

  ```bash
  uv run --env-file .env easyoptics-ingest retire --source-id <id>
  ```

- **6. Informe de fuentes no comerciales publicadas (`CMP-019`)** (lista las fuentes con `non_commercial: true` que tienen contenido `published`, indicando si cuentan con `permission_ref`):

  ```bash
  uv run --env-file .env easyoptics-ingest non-commercial
  ```

- **7. Embeddings sobre versiones ya ingeridas** ([ADR 0010](adr/0010-embedding-versioning.md)): genera solo los vectores que faltan para el modelo indicado y reutiliza los que ya existen. Si se omiten, `--version` y `--dimensions` se consultan a Ollama. `--status` se puede repetir. `--activate` marca el modelo como activo y retira el anterior. Para el corpus publicado con el modelo elegido:

  ```bash
  uv run --env-file .env easyoptics-ingest embed --model bge-m3:567m --status published --activate
  uv run --env-file .env easyoptics-ingest embed --model bge-m3:567m --source-id <id>
  ```

  El índice HNSW del modelo activo lo crea la migración `c41f0e7a9b12` ([DATA-MODEL.md](DATA-MODEL.md), «Índices previstos»). Si esa migración se aplicó antes de activar el modelo, no creó nada. En ese caso, en una base de datos local, se vuelve a aplicar después de activarlo:

  ```bash
  uv run --env-file .env alembic downgrade c41f0e7a9b12-1
  uv run --env-file .env alembic upgrade head
  ```

  Activar un modelo distinto del actual exige una migración nueva para su índice ([ADR 0010](adr/0010-embedding-versioning.md), #175).

- **8. Corregir las páginas de los fragmentos ya cargados** (#204): vuelve a extraer y trocear cada versión cuyo PDF está en `data/` y actualiza solo `page_start` y `page_end`. Antes comprueba que cada fragmento conserva su `stable_id` y su `content_hash`; si alguno no coincide, deja esa versión sin tocar y la marca `mismatch`. No cambia el estado, la revisión ni los embeddings. Es idempotente:

  ```bash
  uv run --env-file .env easyoptics-ingest repage
  ```

  Escribe una línea por fuente (`updated`, `unchanged`, `mismatch` o `not_ingested`) y un resumen. Devuelve `1` si alguna versión queda en `mismatch`. Trabaja sobre la versión vigente de cada PDF: la más reciente que no está retirada (#206).

## Modelos locales (Ollama)

Por decisión del [ADR 0012](adr/0012-local-model-runtime-and-models.md), el entorno de ejecución local es **Ollama** (`v0.40.22`) y el modelo inicial de generación y juez es `qwen3:14b-q4_K_M`. Según `SEC-013` y la amenaza `T-17` del [modelo de amenazas](security/THREAT-MODEL.md), el servicio solo debe aceptar conexiones desde la propia máquina (`127.0.0.1`).

### Restringir el servicio a `127.0.0.1`

Aunque Ollama escucha por defecto en `127.0.0.1:11434`, fija explícitamente `OLLAMA_HOST=127.0.0.1:11434` en las variables del sistema o del servicio para evitar exposiciones accidentales (`0.0.0.0`). El servicio de bandeja o demonio lee esa variable al arrancar, no desde `.env`. En `.env` solo se configura `EASYOPTICS_OLLAMA_PORT` (opcional; por defecto `11434`).

- **Windows (PowerShell, variable de usuario persistente):**

  1. Cierra Ollama por completo desde el icono de la bandeja del sistema (*Quit Ollama*).
  2. Fija la variable de usuario y reinicia Ollama:

     ```powershell
     [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "127.0.0.1:11434", "User")
     ```

  3. Para arrancarlo manualmente desde consola con esa restricción:

     ```powershell
     $env:OLLAMA_HOST = "127.0.0.1:11434"
     ollama serve
     ```

- **Linux (`systemd` o ejecución directa):**

  - Si se ejecuta con `systemd` (`sudo systemctl edit ollama.service`), añade `Environment="OLLAMA_HOST=127.0.0.1:11434"` bajo `[Service]`, recarga (`sudo systemctl daemon-reload`) y reinicia (`sudo systemctl restart ollama`).
  - Para arrancarlo manualmente en consola:

    ```bash
    OLLAMA_HOST=127.0.0.1:11434 ollama serve
    ```

### Comprobación de escucha local y descarga del modelo

- **Verificar que el socket solo escucha en `127.0.0.1:11434` (nunca en `0.0.0.0` ni `[::]`):**

  - PowerShell:

    ```powershell
    netstat -ano -p TCP | Select-String "11434"
    Invoke-RestMethod http://127.0.0.1:11434/api/tags
    ```

  - Bash:

    ```bash
    ss -tlnp | grep 11434
    curl -sSf http://127.0.0.1:11434/api/tags
    ```

- **Descargar y comprobar el modelo fijado en el ADR 0012 (`qwen3:14b-q4_K_M`):**

  ```bash
  ollama pull qwen3:14b-q4_K_M
  ollama list
  ```

### Ventana de contexto y memoria de la GPU

La aplicación pide a Ollama una ventana de 18 000 tokens en cada petición al modelo de generación y juez. No hay que configurarla en Ollama. El cálculo y las medidas están en el [ADR 0012](adr/0012-local-model-runtime-and-models.md), sección 4.

Para comprobar que los modelos están enteros en la GPU, haz una pregunta ([Consultar la API](#consultar-la-api)) y, justo después, ejecuta:

```powershell
ollama ps
```

- `PROCESSOR` tiene que ser `100% GPU` en `qwen3:14b-q4_K_M` y en `bge-m3:567m`. Con otro valor, parte del modelo está en la CPU: cierra las aplicaciones que ocupen memoria de la GPU, descarga los dos modelos con `ollama stop <modelo>` y repite la prueba.
- `CONTEXT` tiene que ser `18000` en `qwen3:14b-q4_K_M`. En `bge-m3:567m` es la de Ollama por defecto, porque la aplicación no la pide.

### Modelo reranker

El reranker no está en la biblioteca de Ollama. Se descarga de Hugging Face en una revisión fijada, se convierte a GGUF y se importa ([ADR 0012](adr/0012-local-model-runtime-and-models.md), anexo, #177). Los hashes esperados están en el anexo. Todo se hace en una carpeta temporal fuera del repositorio.

1. **Descargar la revisión fijada y comprobar los hashes:**

   ```bash
   R=e61197ed45024b0ed8a2d74b80b4d909f1255473
   mkdir qwen3-reranker && cd qwen3-reranker
   for f in config.json generation_config.json tokenizer_config.json tokenizer.json vocab.json merges.txt model.safetensors; do
     curl -sSL -o "$f" "https://huggingface.co/Qwen/Qwen3-Reranker-0.6B/resolve/$R/$f"
   done
   sha256sum model.safetensors tokenizer.json
   for f in config.json generation_config.json tokenizer_config.json vocab.json merges.txt; do echo "$f $(git hash-object --no-filters "$f")"; done
   cd ..
   ```

   No se descarga `README.md`. Si está en la carpeta, el conversor genera un GGUF de «pooling RANK» que Ollama no ejecuta.

2. **Convertir con `llama.cpp` `v1.1.1`** en un entorno virtual propio, no en el del proyecto:

   ```bash
   git clone --depth 1 --branch v1.1.1 https://github.com/ggml-org/llama.cpp llama.cpp-v1.1.1
   uv venv -p 3.12 convert-venv
   VIRTUAL_ENV=convert-venv uv pip install -r llama.cpp-v1.1.1/requirements/requirements-convert_hf_to_gguf.txt
   convert-venv/Scripts/python llama.cpp-v1.1.1/convert_hf_to_gguf.py qwen3-reranker --outtype f16 --outfile qwen3-reranker-0.6b-e61197e-f16.gguf
   sha256sum qwen3-reranker-0.6b-e61197e-f16.gguf
   ```

   En Linux, el intérprete es `convert-venv/bin/python`.

3. **Importar en Ollama y comprobar el digest:**

   ```bash
   printf 'FROM ./qwen3-reranker-0.6b-e61197e-f16.gguf\nTEMPLATE """{{ .Prompt }}"""\nPARAMETER temperature 0\nPARAMETER num_ctx 4096\n' > Modelfile
   ollama create easyoptics-qwen3-reranker:0.6b-e61197e-f16 -f Modelfile
   curl -s http://127.0.0.1:11434/api/tags | grep -A2 easyoptics-qwen3-reranker
   ```

   `OllamaReranker` se niega a puntuar si el digest no es el registrado (`SEC-009`).

## Evaluación

La CLI `easyoptics-eval` valida el dataset dorado, ejecuta la evaluación y comprueba regresiones según el [plan de evaluación](EVALUATION.md), secciones 5 a 7. La evaluación corre en la máquina del autor ([ADR 0012](adr/0012-local-model-runtime-and-models.md)), y el PR lleva su informe.

### Requisitos previos

1. PostgreSQL levantado y migrado (sección [Base de datos](#base-de-datos)).
2. Corpus publicado con los embeddings de `bge-m3:567m` y el modelo activo (subcomando 7 de [Ingesta del corpus](#ingesta-del-corpus)).
3. Ollama escuchando solo en local, con `bge-m3:567m` descargado (`ollama pull bge-m3:567m`).
4. `EASYOPTICS_QUERY_DB_PASSWORD` en `.env`: la evaluación consulta con el rol de solo lectura `easyoptics_query` (SEC-004).

### Validar el dataset dorado

Comprueba el formato de `eval/golden/`, los IDs y las fuentes frente a [data/sources.manifest.yaml](../data/sources.manifest.yaml). No necesita base de datos ni modelos:

```bash
uv run --env-file .env easyoptics-eval validate-dataset
```

Escribe `VALIDATED_DATASET total=… validated=… drafts=… retired_ids=…` y una línea `CATEGORY <categoría>: <número>` por categoría. Devuelve `0` si el dataset es válido y `1` si no lo es.

### Ejecutar la evaluación

- **Una pasada, para depurar:** no exige commit y no sirve como informe de un PR. Sin `--output`, el informe JSON sale por la salida estándar:

  ```bash
  uv run --env-file .env easyoptics-eval run --embedding-model bge-m3:567m --top-k 5
  ```

- **Variante de recuperación** (#176): `--retrieval vector|lexical|hybrid`, con `vector` por defecto, que es la que mide la línea base.
  - `lexical`: búsqueda de texto completo. No necesita modelo de embeddings.
  - `hybrid`: fusión de las dos con Reciprocal Rank Fusion (*k* = 60). Necesita modelo de embeddings.
  - Opciones de `hybrid`: `--candidates` (fragmentos que se piden a cada búsqueda, 50 por defecto) y `--lexical-weight` (peso del ranking léxico; el vectorial pesa 1,0; 1,0 por defecto).
  - Opción de `lexical` y `hybrid`: `--lexical-ts-config english|spanish|simple` (configuración aplicada a la pregunta, `spanish` por defecto).
  - Una opción de otra variante devuelve un error, para que el informe no la oculte.

  ```bash
  uv run --env-file .env easyoptics-eval run --embedding-model bge-m3:567m --top-k 5 --retrieval hybrid --candidates 50 --lexical-weight 0.5
  ```

- **Reranker** (#177): `--rerank` reordena los mejores candidatos de cualquier variante con el modelo reranker local (sección «Modelo reranker»).
  - `--rerank-candidates`: candidatos que se reordenan por pregunta, 10 por defecto.
  - `--rerank-instruction domain|official`: instrucción del reranker, `domain` por defecto.
  - Esas dos opciones sin `--rerank` devuelven un error.

  ```bash
  uv run --env-file .env easyoptics-eval run --embedding-model bge-m3:567m --top-k 5 --rerank --rerank-candidates 10
  ```

- **Respuestas** (#184): `--answers` responde además cada pregunta con el caso de uso de la API y juzga la faithfulness con el LLM local (`qwen3:14b-q4_K_M`). Necesita el modelo de embeddings, la base de datos y Ollama. Mide las métricas de respuesta de [EVALUATION.md](EVALUATION.md), sección 4.

  ```bash
  uv run --env-file .env easyoptics-eval run --embedding-model bge-m3:567m --top-k 5 --answers
  ```

  Con `--repetitions`, el informe agregado registra en `configuration` la variante, sus opciones y los modelos usados (#183). El informe de un PR se genera siempre con la variante por defecto.

- **Informe para un PR:** una pasada con *k* = 5, unos 18 minutos ([EVALUATION.md](EVALUATION.md), sección 6.2). Las 5 pasadas (`--repetitions 5`) solo se hacen en los puntos clave de esa sección. Se ejecuta después del último commit que toca alguna ruta evaluada:
  - `src/easyoptics/`
  - `migrations/`
  - `eval/golden/`
  - `eval/adversarial/` (desde #184)
  - `data/sources.manifest.yaml`
  - `pyproject.toml`
  - `uv.lock`

  Falla si esas rutas tienen cambios sin commit o si cambian mientras corre. Después se hace commit del informe:

  ```bash
  uv run --env-file .env easyoptics-eval run --embedding-model bge-m3:567m --top-k 5 --answers --repetitions 1 --output eval/reports/pr.json
  git add eval/reports/pr.json
  git commit -m "test: refresh evaluation report"
  ```

  Desde #184 el informe incluye las respuestas (`--answers`), porque la línea base tiene sus métricas. Con el modelo local tarda unos 95 minutos (unos 19 por pasada).

  El informe guarda la huella de las rutas evaluadas. Un commit posterior que solo cambie otras rutas, como la documentación, no obliga a repetirlo.

### Comprobar regresiones en local

El check `evaluation` de la CI ([GITHUB-SETTINGS.md](GITHUB-SETTINGS.md)) ejecuta `easyoptics-eval check`, sin modelos ni base de datos. Hace lo siguiente:

- Mira qué rutas cambia el PR. Si no toca ninguna ruta evaluada ni `eval/baseline/`, no exige informe.
- Si exige informe, comprueba que la huella de `eval/reports/pr.json` corresponde al último commit.
- Aplica las tres reglas de regresión con la línea base y los umbrales ([eval/regression.yaml](../eval/regression.yaml)) de la rama base.

Para reproducirlo antes de subir la rama, con `staging` como rama base:

- Bash:

  ```bash
  git fetch origin staging
  tmp="$(mktemp -d)"
  git diff --name-only origin/staging...HEAD > "$tmp/changed.txt"
  git show origin/staging:eval/baseline/retrieval.json > "$tmp/baseline.json"
  git show origin/staging:eval/regression.yaml > "$tmp/regression.yaml"
  uv run easyoptics-eval check --changed-files "$tmp/changed.txt" --baseline "$tmp/baseline.json" --config "$tmp/regression.yaml"
  ```

- PowerShell (las redirecciones pasan por `cmd /c` porque `>` de Windows PowerShell 5.1 escribe en UTF-16):

  ```powershell
  git fetch origin staging
  $tmp = Join-Path $env:TEMP "easyoptics-eval-check"
  New-Item -ItemType Directory -Force $tmp | Out-Null
  cmd /c "git diff --name-only origin/staging...HEAD > `"$tmp\changed.txt`""
  cmd /c "git show origin/staging:eval/baseline/retrieval.json > `"$tmp\baseline.json`""
  cmd /c "git show origin/staging:eval/regression.yaml > `"$tmp\regression.yaml`""
  uv run easyoptics-eval check --changed-files "$tmp\changed.txt" --baseline "$tmp\baseline.json" --config "$tmp\regression.yaml"
  ```

Posibles resultados:

| Salida | Código | Significado |
|---|---|---|
| `EVALUATION_NOT_REQUIRED` | `0` | El PR no toca ninguna ruta evaluada |
| `EVALUATION_CHECK_PASSED` | `0` | El informe corresponde al último commit y no hay regresión |
| `EVALUATION_CHECK_FAILED` | `1` | Una línea `VIOLATION` por cada problema: falta el informe, la huella no coincide o se incumple una regla |

### Recalcular la calibración del juez

Compara las etiquetas del experto con las del juez en [eval/calibration/judge-v1.json](../eval/calibration/judge-v1.json) ([EVALUATION.md](EVALUATION.md), sección 4.1). Escribe en JSON el acuerdo bruto, el kappa de Cohen y la proporción de afirmaciones no respaldadas que detecta el juez. Sale con `0` si el juez cumple los criterios del archivo y con `1` si no. No necesita modelos ni base de datos:

```bash
uv run python scripts/judge_agreement.py eval/calibration/judge-v1.json
```

## Datos de volumen

[scripts/generate_volume_data.py](../scripts/generate_volume_data.py) genera datos sintéticos para las pruebas de carga: 1 000 documentos (NFR-003) y 500 000 fragmentos con embedding (NFR-004), con su índice HNSW. Los guarda en una base de datos aparte, `easyoptics_volume`, del mismo contenedor que la real. No escribe archivos, no borra nada y no necesita Ollama ni GPU. [scripts/measure_volume_retrieval.py](../scripts/measure_volume_retrieval.py) mide `retrieve()` sobre esa base de datos.

### Generar los datos

1. Rellena `EASYOPTICS_VOLUME_DATABASE_URL` en `.env`, con el mismo formato, servidor y usuario que `DATABASE_URL` y `easyoptics_volume` como base de datos.
2. Arranca el contenedor con `docker compose up -d --wait`.
3. Crea la base de datos vacía. El script aplica las migraciones:

   ```bash
   docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE DATABASE easyoptics_volume"'
   ```

4. Genera los datos:

   ```bash
   uv run --env-file .env python scripts/generate_volume_data.py
   ```

Al terminar escribe los recuentos leídos de la base de datos. Sale con `0` si son los pedidos y existe el índice, y con `1` en cualquier otro caso.

| Opción | Por defecto | Uso |
|---|---|---|
| `--documents` | `1000` | Número de documentos |
| `--chunks` | `500000` | Número total de fragmentos, al menos uno por documento |
| `--seed` | `1` | Semilla. Con la misma semilla y el mismo volumen salen los mismos textos y vectores; las fechas y el grafo del índice pueden cambiar |

### Qué rechaza

Antes de conectar, el script se detiene si:

- falta `EASYOPTICS_VOLUME_DATABASE_URL` o `DATABASE_URL`, o alguna de las URLs no es válida (puerto no numérico, `@` sin codificar en la contraseña) o lleva el parámetro `dbname`;
- el nombre de la base de datos no termina en `_volume`;
- el nombre coincide con el de `DATABASE_URL` o el de `EASYOPTICS_TEST_DATABASE_URL`, aunque cambien el servidor, el usuario o las mayúsculas;
- el volumen no es positivo o hay menos fragmentos que documentos.

Después de conectar, se detiene sin escribir si el esquema `public` ya tiene tablas.

### Repetir o borrar

El script solo escribe en una base de datos vacía. Para repetir la generación, también si se interrumpió, borra la base de datos y empieza en el paso 3. Para quitar los datos, basta con borrarla:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP DATABASE easyoptics_volume"'
```

No se ha comprobado si Docker Desktop devuelve a Windows el espacio en disco al borrarla.

### Espacio y tiempo

Medido el 2026-12-12 en la máquina del autor, con PostgreSQL 16.16, pgvector 0.8.7 y Docker con 16 CPU y 15,18 GiB de memoria:

| Volumen | Base de datos | Índice HNSW | Carga | Índice | Total |
|---|---|---|---|---|---|
| 100 documentos y 50 000 fragmentos | 846 MB | 391 MB | 41 s | 20 s | 63 s |
| 1 000 documentos y 500 000 fragmentos | 8,15 GB | 3 906 MB | 7,4 min | 5,1 min | 12,6 min |

A volumen completo, la carga y el índice se midieron en una ejecución y el total en otra.

El índice se construye en un solo proceso, con 3 GB de `maintenance_work_mem` solo en las sesiones del script.

### Qué no representan

La forma de los datos sale de una medición de la base de datos real del 2026-12-12, con 42 documentos y 5 443 fragmentos publicados. Las similitudes medias entre vectores coinciden con las medidas, con una diferencia de 0,001 como máximo a volumen completo. Estas diferencias cuentan al leer los resultados de las pruebas de carga:

- **Fragmentos por documento.** El volumen de los objetivos da 500 de media, frente a 129,6 en la base de datos real. La mediana es 392 y el máximo 3 511, frente a 103,5 y 464.
- **Texto inventado.** Son palabras sin significado, con longitudes parecidas a las reales. Sirve para medir tiempos, no la calidad de la recuperación.
- **Sin versiones retiradas.** Todos los fragmentos están publicados y vigentes. En la base de datos real, el modelo activo tiene 17 079 embeddings y solo 5 443 son de fragmentos publicados y vigentes; la consulta descarta el resto.
- **Referencias.** El 26,8 % de los fragmentos está bajo un encabezado de referencias, que la consulta descarta, frente al 31,8 % real.
- **Vectores sintéticos.** El modelo activo se registra como `synthetic`, con 1024 dimensiones. Las consultas de las pruebas de carga tienen que salir de la misma distribución, con las funciones del script: el embedding de una pregunta real no tiene relación con estos vectores. Para sacar una consulta nueva, llama a `document_vectors(semilla, índice, [0], corpus_direction(semilla))` con la semilla de la carga y un índice de documento igual o mayor que el número de documentos cargados: con un índice menor, el vector es uno de los guardados.

### Medir la recuperación

[scripts/measure_volume_retrieval.py](../scripts/measure_volume_retrieval.py) mide la latencia de `retrieve()` sobre la base de datos de volumen, en secuencia, como la API: embedding real en Ollama y vectores sintéticos de la misma distribución. Escribe el informe en JSON por la salida estándar. No escribe archivos.

#### Requisitos previos

1. La base de datos de volumen ya generada (sección «Generar los datos»), con 1 000 documentos y 500 000 fragmentos salvo que pases otras opciones.
2. `EASYOPTICS_VOLUME_DATABASE_URL` y `DATABASE_URL` en `.env`, como para generar.
3. `EASYOPTICS_QUERY_DB_PASSWORD` (rol `easyoptics_query`).
4. `EASYOPTICS_EMBEDDING_MODEL` y Ollama en marcha con ese modelo (sección «Modelos locales (Ollama)»).
5. El contenedor de PostgreSQL en marcha.

#### Comando

```bash
uv run --env-file .env python scripts/measure_volume_retrieval.py
```

| Opción | Por defecto | Uso |
|---|---|---|
| `--documents` | `1000` | Debe coincidir con los documentos cargados |
| `--chunks` | `500000` | Debe coincidir con los fragmentos cargados |
| `--seed` | `1` | Semilla de los vectores de consulta; la misma que la carga para que la distribución coincida |

Por defecto lanza 5 pasadas de 300 consultas en cada uno de dos estados: todo vigente, y el 67,4 % de los fragmentos retirado (versiones con `id % 100 >= 32`, el 68 % de las versiones).

Sale con `0` si en todas las pasadas de los dos estados el p95 del tiempo total es de 1 000 ms como máximo (NFR-006) y cada consulta devuelve 5 resultados. Sale con `1` en cualquier otro caso, también si faltan variables, si Ollama no responde, si los recuentos no coinciden, si `EXPLAIN` no usa el índice HNSW, o si la URL no apunta a una base de datos de volumen permitida. El JSON no contiene URLs ni contraseñas.

#### Qué escribe en la base de datos y cómo se restaura

La única escritura es el estado de `document_version` en el segundo estado: marca `status = 'retired'` y `retired_at` en los documentos con `id % 100 >= 32`, con el usuario de la URL de volumen. Al terminar, también si falla, deja todos los documentos publicados y vigentes (`retired_at` nulo). Si una ejecución anterior se cortó, restaura esos documentos antes de comprobar los recuentos.

Usa `check_target` del generador: solo se conecta a una base de datos cuyo nombre termina en `_volume` y es distinta de la real y de la de tests. Los resultados de la medida del 2026-12-12 están en [DATA-MODEL.md](DATA-MODEL.md).

## Despliegue

EasyOptics se despliega en la máquina del autor y sin exponer la API: PostgreSQL en Docker Compose, la API con uv y Ollama en el equipo ([ADR 0013](adr/0013-local-deployment.md)). Los comandos de esta sección y de «Copias de seguridad» son para Windows PowerShell 5.1 y se ejecutan en la raíz del clon que tiene el `.env`. Los secretos solo están en ese archivo (SEC-010).

### Arrancar

La primera vez, completa antes [Instalación](#instalación) y [Base de datos](#base-de-datos).

1. Arranca PostgreSQL: `docker compose up -d --wait`.
2. Comprueba que Ollama está en marcha y escucha solo en local ([Modelos locales](#modelos-locales-ollama)).
3. Arranca la API a mano en su propia terminal ([Arranque](#arranque)).
4. En otra terminal, comprueba que la API responde `ok`:

   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/health
   ```

   `/health` no consulta la base de datos ni Ollama. Para comprobar las tres piezas, haz una pregunta ([Consultar la API](#consultar-la-api)).

La API no arranca sola con el equipo. PostgreSQL vuelve a arrancar con Docker si el contenedor no se paró a mano (`restart: unless-stopped` en [compose.yaml](../compose.yaml)).

### Comprobar dónde escucha

Con las tres piezas en marcha. Si cambiaste `EASYOPTICS_API_PORT`, `POSTGRES_PORT` o `EASYOPTICS_OLLAMA_PORT` en `.env`, usa tus puertos:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,5432,11434 | Select-Object LocalAddress,LocalPort
```

Cada puerto tiene que aparecer solo con la dirección `127.0.0.1` (SEC-001, SEC-013). [Get-NetTCPConnection](https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-nettcpconnection) muestra también las direcciones IPv6. Si aparece `0.0.0.0` o `::`, para esa pieza y corrige su configuración.

Si falta un puerto en la lista, esa pieza no está en marcha. Si no escucha ninguno, el comando da un error `ObjectNotFound`: ninguna de las tres piezas está en marcha.

Al desplegar, comprueba además desde otro equipo de la red que `http://<IP del equipo>:11434/` no responde (T-17 del [modelo de amenazas](security/THREAT-MODEL.md)).

### Parar

1. Pulsa `Ctrl+C` en la terminal de la API.
2. Cierra Ollama desde el icono de la bandeja del sistema (*Quit Ollama*).
3. Para PostgreSQL conservando los datos:

   ```powershell
   docker compose down
   ```

> [!WARNING]
> No añadas `-v`: borra el volumen con la base de datos.

### Actualizar

El despliegue sigue la rama `staging`.

1. Para la API con `Ctrl+C`. PostgreSQL sigue en marcha.
2. [Haz una copia](#hacer-una-copia) y [compruébala](#comprobar-una-copia).
3. Mira si hay variables nuevas en `.env.example` y añádelas a tu `.env`. El comando no lee `.env`:

   ```powershell
   git switch staging
   git fetch origin staging
   git diff HEAD origin/staging -- .env.example
   ```

4. Trae los cambios y actualiza las dependencias y el contenedor:

   ```powershell
   git merge --ff-only origin/staging
   uv sync --locked
   docker compose up -d --wait
   ```

5. Aplica las migraciones: `uv run --env-file .env alembic upgrade head`.
6. Si un ADR ha cambiado un modelo, descárgalo con `ollama pull <modelo>`. Los que usa la API son `qwen3:14b-q4_K_M` ([ADR 0012](adr/0012-local-model-runtime-and-models.md)) y `bge-m3:567m` ([ADR 0003](adr/0003-multilingual-embedding-model.md)). Un modelo de embeddings nuevo exige además los pasos del subcomando 7 de [Ingesta del corpus](#ingesta-del-corpus).
7. Arranca la API y compruébala como en [Arrancar](#arrancar).

Si un comando falla, no sigas con el siguiente. Cambiar de modelo, de versión de Ollama o de versión mayor de PostgreSQL es una tarea propia.

## Copias de seguridad

Las copias se hacen a mano, en un disco externo. Cada una es una carpeta con fecha que contiene un volcado de la base de datos (`easyoptics.dump`) y los archivos de `data/`.

- **Cuándo:** después de cada cambio del corpus (ingesta, revisión, publicación, retirada o embeddings) y antes de cada actualización.
- **Cuántas:** se guardan las dos últimas copias comprobadas. Las anteriores se borran a mano.
- **Qué queda fuera:**
  - `.env`, porque son secretos (SEC-010). Se rehace desde [.env.example](../.env.example).
  - `data/traces/`, que no hace falta para recuperar el sistema.
  - Los roles de PostgreSQL, que `pg_dump` no incluye. Los crea [10-create-roles.sh](../docker/initdb/10-create-roles.sh) con las contraseñas del `.env` actual. No uses `pg_dumpall`: guarda también los roles, con sus contraseñas salvo que se le indique lo contrario.
  - Las bases de datos de tests y de volumen, que se pueden volver a generar.
- **Cifrado:** no se exige cifrar el disco. Los documentos fuente son públicos y la copia no lleva secretos ni consultas.

Los comandos se conectan desde dentro del contenedor, donde la imagen de PostgreSQL no pide contraseña, y `-w` impide que la pidan. Mantén las comillas simples: PowerShell 5.1 parte los argumentos que llevan comillas dobles dentro. El volcado sale del contenedor con `docker compose cp`, sin pasar por `>`, que lo corrompería.

Después de cada comando de Docker, comprueba que `$LASTEXITCODE` es `0`. En robocopy, `8` o más es un fallo. Si algo falla, esa copia no vale.

### Hacer una copia

Con PostgreSQL en marcha y sin ninguna ingesta ni migración a medias, para que la base de datos y `data/` correspondan al mismo momento. Cambia `E:\EasyOptics` por la carpeta de tu disco externo:

```powershell
$dest = "E:\EasyOptics\$(Get-Date -Format yyyy-MM-dd-HHmm)"
New-Item -ItemType Directory $dest | Out-Null
docker compose exec -T db sh -c 'pg_dump -w -U $POSTGRES_USER -d $POSTGRES_DB -Fc -f /tmp/easyoptics.dump'
docker compose cp db:/tmp/easyoptics.dump "$dest\easyoptics.dump"
docker compose exec -T db rm /tmp/easyoptics.dump
robocopy data "$dest\data" /E /R:2 /W:5 /XD "$PWD\data\traces"
```

### Comprobar una copia

Restaura el volcado del disco externo en una base de datos temporal, `easyoptics_restore_check`, y la compara con la real, de la que solo lee. Hazlo justo después de la copia, antes de cambiar el corpus. En una terminal nueva, vuelve a dar a `$dest` la carpeta de la copia.

1. Restaura en la base de datos temporal:

   ```powershell
   docker compose cp "$dest\easyoptics.dump" db:/tmp/restore.dump
   docker compose exec -T db sh -c 'createdb -w -U $POSTGRES_USER -T template0 easyoptics_restore_check'
   docker compose exec -T db sh -c 'pg_restore -w -U $POSTGRES_USER -d easyoptics_restore_check --single-transaction /tmp/restore.dump'
   ```

   No añadas `--create`: restauraría sobre la base de datos real. Si `createdb` falla porque la temporal ya existe de una prueba anterior, bórrala con el `dropdb` del paso 4 y repite.

2. Compara la versión de las migraciones, los recuentos y el índice HNSW:

   ```powershell
   [Console]::InputEncoding = New-Object System.Text.UTF8Encoding $false
   $sql = 'SELECT ''alembic_version '' || version_num FROM alembic_version
   UNION ALL SELECT ''source '' || count(*) FROM source
   UNION ALL SELECT ''document_version '' || status || '' '' || count(*) FROM document_version GROUP BY status
   UNION ALL SELECT ''chunk '' || count(*) FROM chunk
   UNION ALL SELECT ''embedding_model '' || count(*) FROM embedding_model
   UNION ALL SELECT ''chunk_embedding '' || count(*) FROM chunk_embedding
   UNION ALL SELECT ''index '' || indexname FROM pg_indexes WHERE indexname LIKE ''ix_chunk_embedding_hnsw_model_%''
   ORDER BY 1;'
   $real = $sql | docker compose exec -T db sh -c 'psql -X -w -At -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB'
   $copy = $sql | docker compose exec -T db sh -c 'psql -X -w -At -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d easyoptics_restore_check'
   $copy
   Compare-Object $real $copy
   'SELECT count(*) FROM chunk;' | docker compose exec -T db psql -X -w -At -U easyoptics_query -d easyoptics_restore_check
   ```

   `$copy` muestra los datos de la copia. `Compare-Object` no tiene que escribir nada. La última línea da el número de fragmentos y comprueba que el rol de consulta conserva su permiso de lectura. La primera línea evita que PowerShell añada una marca BOM al SQL si la consola usa UTF-8.

3. Compara los archivos de `data/` por su hash. Tampoco tiene que escribir nada:

   ```powershell
   $source = Get-ChildItem data -Recurse -File | Where-Object { $_.FullName -notlike '*\data\traces\*' } | Get-FileHash
   $copied = Get-ChildItem "$dest\data" -Recurse -File | Get-FileHash
   Compare-Object $source $copied -Property Hash
   ```

4. Borra la base de datos temporal y el volcado del contenedor:

   ```powershell
   docker compose exec -T db sh -c 'dropdb -w -U $POSTGRES_USER easyoptics_restore_check'
   docker compose exec -T db rm /tmp/restore.dump
   ```

### Recuperar desde una copia

> [!WARNING]
> Este procedimiento borra la base de datos actual y la sustituye por la de la copia. Lo ejecuta solo el humano, con una copia ya comprobada. Si la base de datos actual aún se puede leer, haz antes otra copia.

1. Para la API y cualquier ingesta.
2. En un equipo nuevo o con el volumen vacío, completa [Instalación](#instalación) y ejecuta `docker compose up -d --wait`, que crea los roles. `POSTGRES_USER` y `POSTGRES_DB` tienen que ser los de la copia; las contraseñas pueden ser nuevas.
3. Con `$dest` en la carpeta de la copia, mira esos dos nombres en el volcado: `dbname` está en la cabecera, y el propietario, al final de cada línea.

   ```powershell
   docker compose cp "$dest\easyoptics.dump" db:/tmp/restore.dump
   docker compose exec -T db pg_restore --list /tmp/restore.dump
   ```

4. Sustituye la base de datos y calcula las estadísticas del planificador, que el volcado no incluye:

   ```powershell
   docker compose exec -T db sh -c 'pg_restore -w -U $POSTGRES_USER -d postgres --clean --if-exists --create --exit-on-error /tmp/restore.dump'
   docker compose exec -T db sh -c 'vacuumdb -w -U $POSTGRES_USER -d $POSTGRES_DB --analyze-only'
   docker compose exec -T db rm /tmp/restore.dump
   ```

   `--create` recupera también los permisos de la propia base de datos, que solo deja conectarse a los dos roles de la aplicación.

5. Recupera los archivos de `data/`. El manifiesto no se copia, porque vale el de git:

   ```powershell
   robocopy "$dest\data" data /E /R:2 /W:5 /XF sources.manifest.yaml
   ```

6. Aplica las migraciones, por si el código es más nuevo que la copia, y arranca como en [Arrancar](#arrancar).

### Fuentes de las opciones

Consultadas el 2026-12-12:

- PostgreSQL 16: [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html), [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html), [pg_dumpall](https://www.postgresql.org/docs/16/app-pg-dumpall.html), [createdb](https://www.postgresql.org/docs/16/app-createdb.html), [dropdb](https://www.postgresql.org/docs/16/app-dropdb.html), [vacuumdb](https://www.postgresql.org/docs/16/app-vacuumdb.html) y [psql](https://www.postgresql.org/docs/16/app-psql.html).
- Docker: [docker compose cp](https://docs.docker.com/reference/cli/docker/compose/cp/) e [imagen postgres](https://hub.docker.com/_/postgres).
- Microsoft Learn: [robocopy](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy).

## Arranque

Arranca la API FastAPI mínima con el script definido en [pyproject.toml](../pyproject.toml) y la configuración leída del entorno desde [bootstrap.py](../src/easyoptics/bootstrap.py):

```bash
uv run --env-file .env easyoptics-api
```

Por defecto escucha en `127.0.0.1:8000` (el puerto se ajusta con `EASYOPTICS_API_PORT` en `.env`; la dirección es siempre local según SEC-001) y expone `GET /health` y `POST /questions` (#181). Necesita `EASYOPTICS_EMBEDDING_MODEL` y la contraseña del rol `easyoptics_query`; si faltan, no arranca. Para responder, también necesita Ollama con el modelo de generación (sección «Modelos locales (Ollama)»).

### Trazas de consulta

Cada `POST /questions` añade una línea JSON en `data/traces/queries.jsonl`. El adaptador crea `data/traces/` si no existe. Las trazas no se suben a git: `data/*` de las exclusiones locales cubre también `data/traces/` ([CONTRIBUTING.md](../CONTRIBUTING.md#exclusiones-locales-de-git)). El humano las borra a mano; el código no rota, no caduca ni borra esos ficheros.

Cada línea lleva la fecha (`recorded_at`) y el resultado de la petición (`status`):

| `status` | Cuándo |
|---|---|
| `completed` | La petición se respondió, también con una abstención, un bloqueo por datos personales o una respuesta de fuera de la finalidad |
| `failed` | HTTP 503: falló la recuperación, el modelo o la validación de la salida |
| `question_too_long` | HTTP 422 con el error `string_too_long`: la pregunta pasa de 1000 caracteres |
| `invalid_request` | Cualquier otro HTTP 422 |

Las líneas de un HTTP 422 solo tienen esos dos campos. Las demás añaden los metadatos que haya: tipo de respuesta, motivo de abstención, fuentes, modelos, tokens y latencias. Ninguna guarda el texto de la pregunta ni el de la respuesta.

### Métricas de operación

[query_metrics.py](../scripts/query_metrics.py) calcula las métricas a partir de las trazas y las escribe en JSON por la salida estándar:

```bash
uv run python scripts/query_metrics.py
```

Lee `data/traces/queries.jsonl`, relativo al directorio de trabajo. Para leer otro fichero, pasa su ruta como argumento. No necesita `.env`, la base de datos ni Ollama. Solo lee: no guarda las métricas ni las envía a ningún servicio.

Ejemplo de salida con un fichero de prueba de seis líneas:

```json
{
  "requests": 5,
  "errors": 1,
  "limits": {
    "question_too_long": 1,
    "output_limit": 0,
    "cost_limit": 1
  },
  "latency_ms": {
    "retrieval": {
      "samples": 3,
      "p95": 70.0
    },
    "generation": {
      "samples": 1,
      "p95": 9000.0
    }
  },
  "tokens": {
    "input": 100,
    "output": 20
  },
  "lines_without_status": 1
}
```

| Clave | Qué cuenta |
|---|---|
| `requests` | Líneas con `status`, sea cual sea su valor |
| `errors` | Líneas con `failed` |
| `limits` | Peticiones cortadas por cada límite de SEC-002: las líneas con `question_too_long` y las abstenciones con los motivos `output_limit` y `cost_limit` |
| `latency_ms` | Por paso, número de muestras y p95 en milisegundos. Solo cuenta las peticiones en las que ese paso terminó. Sin muestras, el p95 es `null` |
| `tokens` | Suma de los tokens de entrada y de salida de la generación |
| `lines_without_status` | Líneas escritas antes de que existiera `status`. No entran en ninguna otra clave, porque su resultado no se puede deducir |

La orden sale con 1 y escribe el error por la salida de errores en estos casos:

- El fichero no existe o no se puede leer.
- Una línea no es un objeto JSON o su `status` es desconocido. El error da el número de la línea, sin copiar su contenido.

Si la API no puede escribir la traza de una petición, esa petición no aparece en las métricas.

### Consultar la API

Con la API arrancada, en otra terminal (#185):

- **Comprobar que está en marcha.** No consulta la base de datos ni Ollama.

  ```bash
  curl -s http://127.0.0.1:8000/health
  ```

  Salida esperada: `{"status":"ok"}`.

- **Hacer una pregunta.** El cuerpo es JSON con un único campo, `question`. Ejemplo con la pregunta G-BCLA-001 del dataset dorado:

  - Bash:

    ```bash
    curl -s -X POST http://127.0.0.1:8000/questions \
      -H 'Content-Type: application/json; charset=utf-8' \
      --data-binary @- <<'EOF'
    {"question": "¿Qué tendencia muestran los datos globales de 20 años (2003–2022) de BCLA CLEAR Presbyopia sobre la adaptación de lentes de contacto en présbitas?"}
    EOF
    ```

  - PowerShell (Windows PowerShell 5.1). El cuerpo se envía en UTF-8 y la respuesta se decodifica en UTF-8 a mano: `Invoke-RestMethod` mostraría mal los acentos, porque la API no declara el `charset` en la respuesta.

    ```powershell
    $body = @{ question = '¿Qué tendencia muestran los datos globales de 20 años (2003–2022) de BCLA CLEAR Presbyopia sobre la adaptación de lentes de contacto en présbitas?' } | ConvertTo-Json
    $response = Invoke-WebRequest -UseBasicParsing -Method Post -Uri http://127.0.0.1:8000/questions -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
    [System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray()) | ConvertFrom-Json
    ```

  Salida real (10 de diciembre de 2026, `qwen3:14b-q4_K_M`, prompt `answer-v2`), con los textos largos recortados con «…»:

  ```json
  {
    "type": "answer_with_citations",
    "notice": "EasyOptics ofrece información de referencia para ópticos-optometristas, …",
    "answer": "Hay un aumento gradual en la adaptación de lentes de contacto para présbitas. …",
    "claims": [
      {
        "text": "Hay un aumento gradual en la adaptación de lentes de contacto para présbitas.",
        "citations": [
          {
            "source_id": "bcla-clear-presbyopia-2024-contact-lenses-spectacles",
            "section": [
              "Contact Lens and Anterior Eye",
              "BCLA CLEAR Presbyopia: Management with contact lenses and spectacles",
              "Alicia Thompson n, Alexandra Webster n, Maria Markoulli c",
              "2. Contact lenses for presbyopia correction"
            ],
            "page_start": 2,
            "page_end": 22
          }
        ]
      },
      { "text": "…", "citations": [ … ] }
    ],
    "ai_marking": {
      "ai_generated": true,
      "system": "EasyOptics",
      "model": "qwen3:14b-q4_K_M",
      "prompt_version": "answer-v2"
    }
  }
  ```

  Campos de la respuesta ([api.py](../src/easyoptics/presentation/api.py)):

  | Campo | Contenido |
  |---|---|
  | `type` | Tipo de respuesta de FR-003: `answer_with_citations`, `abstention`, `out_of_scope` o `blocked_personal_data` (#229) |
  | `notice` | Texto literal del aviso de [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md), sección 6 (CMP-008) |
  | `answer` | Texto de la respuesta. En una abstención, el texto del artículo II de la constitución. En `blocked_personal_data` y `out_of_scope`, los textos fijos de [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md), secciones 7.1 y 7.2 |
  | `claims` | Afirmaciones de la respuesta, cada una con sus citas: documento (`source_id`), ruta de secciones y páginas. Vacía en una abstención, en una consulta bloqueada y en una de fuera de la finalidad |
  | `ai_marking` | Marca de IA legible por máquina (CMP-009): sistema, modelo y versión del prompt |

  Si la pregunta contiene datos identificativos (#228), se bloquea antes de calcular el embedding y antes del LLM: ningún modelo la recibe, no se guarda y la respuesta es de tipo `blocked_personal_data` con `ai_generated` a `false` (CMP-005 y CMP-012, #229). Después, si la petición cae fuera de la finalidad (diagnosticar, prescribir o calcular para un caso concreto, predecir su evolución, guardar historias o abrir el uso al público), recibe el texto fijo de tipo `out_of_scope`, también sin llamar a ningún modelo (#230). Una inyección directa evidente recibe la misma respuesta (#231).

  Límites por petición (SEC-002, #232): la pregunta admite hasta 1000 caracteres; el modelo genera hasta 1024 tokens y, si se corta, la respuesta es una abstención; la consulta completa no puede superar 6000 tokens estimados (caracteres / 3), así que se quitan fragmentos del final hasta que quepa y, si no cabe ninguno, la respuesta es una abstención sin llamar al modelo. La estimación puede quedarse corta en textos con muchas cifras o símbolos. La [ventana de contexto](#ventana-de-contexto-y-memoria-de-la-gpu) cubre hasta un token por carácter; si aun así la entrada no cabe, la API responde `503`.

  Una consulta tarda unos 11–15 s con el modelo local (p95 de #184). La primera tarda más, porque Ollama carga el modelo.

- **Notebook de demostración.** Cliente HTTP con widgets, no la interfaz de producto. Con la API en marcha:

  ```bash
  uv run --with jupyterlab --with ipywidgets --with httpx jupyter lab notebooks/guideline_qa.ipynb
  ```

  El cuaderno llama a `GET /health` y a `POST /questions` en `127.0.0.1:8000`. Muestra el aviso de finalidad, el tipo, la respuesta, las citas y el marcado de IA. Calcula las métricas de operación con [query_metrics.py](../scripts/query_metrics.py) (peticiones, límites, latencias y tokens) y ejecuta `ollama ps` para GPU y ventana de contexto. Vacía las salidas de las celdas antes de un commit ([CONTRIBUTING.md](../CONTRIBUTING.md#exclusiones-locales-de-git)).

- **Errores:**

  | Código | Cuándo | Cuerpo |
  |---|---|---|
  | `422` | La pregunta falta, está vacía o en blanco, supera 1000 caracteres, o el cuerpo lleva campos de más | `detail` con el campo que falla, su tipo y un mensaje fijo: `la pregunta supera 1000 caracteres` o `invalid request`. No repite el cuerpo de la petición (#232) |
  | `503` | Falla la recuperación, el modelo o la validación de la respuesta, por ejemplo con Ollama o la base de datos parados | `{"detail":"service unavailable"}`, sin detalles internos. La pregunta no se escribe en logs ni en la línea de `data/traces/queries.jsonl` (artículo VI) |
