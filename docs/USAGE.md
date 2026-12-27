# Uso diario de EasyOptics

Este documento recorre el uso diario: arrancar, comprobar la salud, hacer una pregunta, verificar la GPU, leer las trazas y calcular las métricas. El catálogo de comandos está en [COMMANDS.md](COMMANDS.md).

## Puesta en marcha

### PostgreSQL y migraciones

Levanta PostgreSQL y aplica las migraciones ([Base de datos](COMMANDS.md#base-de-datos)):

```bash
docker compose up -d --wait
uv run --env-file .env alembic upgrade head
```

### Ollama en 127.0.0.1 y modelos

El servicio solo acepta conexiones locales ([Modelos locales](COMMANDS.md#modelos-locales-ollama)). Fija `OLLAMA_HOST=127.0.0.1:11434`.

- Windows (PowerShell, variable de usuario persistente). Cierra Ollama desde la bandeja (*Quit Ollama*), fija la variable y reinicia:

  ```powershell
  [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "127.0.0.1:11434", "User")
  ```

  Para arrancarlo a mano:

  ```powershell
  $env:OLLAMA_HOST = "127.0.0.1:11434"
  ollama serve
  ```

- Linux, ejecución directa:

  ```bash
  OLLAMA_HOST=127.0.0.1:11434 ollama serve
  ```

Descarga `qwen3:14b-q4_K_M` ([Comprobación de escucha local y descarga del modelo](COMMANDS.md#comprobación-de-escucha-local-y-descarga-del-modelo)) y `bge-m3:567m` ([Evaluación](COMMANDS.md#evaluación)):

```bash
ollama pull qwen3:14b-q4_K_M
ollama pull bge-m3:567m
ollama list
```

### API

Arranca la API ([Arranque](COMMANDS.md#arranque)):

```bash
uv run --env-file .env easyoptics-api
```

Por defecto escucha en `127.0.0.1:8000`.

## Salud de la API

En otra terminal, comprueba que está en marcha ([Consultar la API](COMMANDS.md#consultar-la-api)):

```bash
curl -s http://127.0.0.1:8000/health
```

Salida esperada: `{"status":"ok"}`.

## Una pregunta

No introduzcas datos de pacientes. El aviso está en [INTENDED-PURPOSE.md](INTENDED-PURPOSE.md):

> EasyOptics ofrece información de referencia para ópticos-optometristas, extraída de guías clínicas. Las respuestas las genera un sistema de inteligencia artificial. No diagnostica ni recomienda tratamientos o productos para pacientes concretos, y no sustituye el juicio profesional. No introduzcas datos de pacientes. Comprueba siempre las fuentes citadas.

El cuerpo es JSON con un único campo, `question`. Ejemplo con la pregunta G-BCLA-001 del dataset dorado ([Consultar la API](COMMANDS.md#consultar-la-api)):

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

## Notebook de demostración

[`notebooks/guideline_qa.ipynb`](../notebooks/guideline_qa.ipynb) es un cliente de demostración: widgets que envían la pregunta a `POST /questions`, muestran el aviso, el tipo, la respuesta, las citas y el marcado de IA, calculan las métricas de operación (incluida la clave `tokens`) y comprueban GPU y ventana de contexto. No es la interfaz de producto (FR-002 sigue aplazado).

Con la API en marcha:

```bash
uv run --with jupyterlab --with ipywidgets --with httpx jupyter lab notebooks/guideline_qa.ipynb
```

JupyterLab, ipywidgets y httpx se instalan al vuelo; no entran en `uv sync --locked`. El detalle está en [Consultar la API](COMMANDS.md#consultar-la-api).

## GPU y ventana de contexto

Justo después de la pregunta, comprueba que los modelos están enteros en la GPU ([Ventana de contexto y memoria de la GPU](COMMANDS.md#ventana-de-contexto-y-memoria-de-la-gpu)):

```powershell
ollama ps
```

- `PROCESSOR` tiene que ser `100% GPU` en `qwen3:14b-q4_K_M` y en `bge-m3:567m`.
- `CONTEXT` tiene que ser `18000` en `qwen3:14b-q4_K_M`.

## Trazas

Cada `POST /questions` añade una línea JSON en `data/traces/queries.jsonl` ([Trazas de consulta](COMMANDS.md#trazas-de-consulta)). Ninguna línea guarda el texto de la pregunta ni el de la respuesta.

## Métricas

Calcula las métricas a partir de las trazas ([Métricas de operación](COMMANDS.md#métricas-de-operación)):

```bash
uv run python scripts/query_metrics.py
```

La clave `tokens` es la suma de los tokens de entrada y de salida de la generación.

## Otros procedimientos

El detalle de estos procedimientos está en [COMMANDS.md](COMMANDS.md):

- [Ingesta del corpus](COMMANDS.md#ingesta-del-corpus)
- [Evaluación](COMMANDS.md#evaluación)
- [Datos de volumen](COMMANDS.md#datos-de-volumen)
- [Copias de seguridad](COMMANDS.md#copias-de-seguridad)
