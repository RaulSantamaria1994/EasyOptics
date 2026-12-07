# Comandos de EasyOptics

Este documento reúne los comandos reales para trabajar en local con el proyecto, fijados en la Fase 2.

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

> [!NOTE]
> Si el puerto `5432` ya está ocupado en tu máquina (por ejemplo, por otro PostgreSQL), Docker Compose fallará con `port is already allocated`. Fija un puerto libre en `POSTGRES_PORT` dentro de `.env` y usa ese mismo puerto en `DATABASE_URL` y en `EASYOPTICS_TEST_DATABASE_URL`. [compose.yaml](../compose.yaml) enlaza el puerto solo en `127.0.0.1`.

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

## Evaluación

**Disponible desde la Fase 4.** El runner de evaluación llega en la Fase 4 (ver el [plan de evaluación](EVALUATION.md)).

## Arranque

Arranca la API FastAPI mínima con el script definido en [pyproject.toml](../pyproject.toml) y la configuración leída del entorno desde [bootstrap.py](../src/easyoptics/bootstrap.py):

```bash
uv run --env-file .env easyoptics-api
```

Por defecto escucha en `127.0.0.1:8000` (el puerto se ajusta con `EASYOPTICS_API_PORT` en `.env`; la dirección es siempre local según SEC-001) y expone únicamente `GET /health`.
