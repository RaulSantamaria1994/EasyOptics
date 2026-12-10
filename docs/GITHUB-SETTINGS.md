# Configuración de GitHub

Este documento recoge la configuración del repositorio [RaulSantamaria1994/EasyOptics](https://github.com/RaulSantamaria1994/EasyOptics) que hace cumplir las reglas del proyecto. Las reglas se aplican con git, GitHub y la CI, no con funciones de un agente concreto (artículo XII de la [constitución](CONSTITUTION.md)).

Cualquier cambio de esta configuración se hace en su propia issue y se refleja aquí.

## Ramas protegidas

| Rama | Papel |
|---|---|
| `staging` | Rama de trabajo e integración y **rama por defecto**. Las ramas de issue salen de ella y sus PR van contra ella. |
| `main` | Versión estable. Solo recibe la fusión de `staging`, cuando el humano la pide. |

`staging` es la rama por defecto por dos motivos:
- GitHub solo cierra automáticamente las issues con «Closes #» cuando el PR se fusiona en la rama por defecto.
- Los PR, incluidos los creados con `gh pr create`, usan `staging` como base sin tener que indicarlo.

Las dos ramas tienen la misma protección base, más los checks requeridos propios de cada rama. Estado comprobado el 2026-12-07, y los checks requeridos el 2026-12-09:

| Ajuste | Valor | Motivo |
|---|---|---|
| PR obligatorio para fusionar | Sí | Toda fusión pasa por revisión (artículos VIII y IX). |
| Aprobaciones mínimas | 0 | El repositorio tiene un único humano y GitHub no permite que el autor apruebe su propio PR. La revisión la hace el humano que fusiona. |
| Aplicar también a administradores | Sí | Nadie, tampoco el propietario, hace push directo. |
| Force-push | No permitido | Protege el historial. |
| Borrado de la rama | No permitido | Protege la rama. |
| Checks requeridos | Activados (9 en `staging`, 10 en `main`; rama actualizada obligatoria antes de fusionar, comprobado el 2026-12-07 vía API) | Lista exacta detallada en la sección siguiente (artículos VIII y XI). |

## Ramas de tarea

- **Borrado automático de las ramas fusionadas:** activado.
- **Convención de nombres:** `<número de issue>-<tipo>-<descripción-corta>` (ver [CONTRIBUTING.md](../CONTRIBUTING.md)).
- **Origen y destino:** se crean desde `staging` y su PR va contra `staging`.

## Checks requeridos (desde la Fase 2)

Los nombres exactos comprobados en los PRs de GitHub (por ejemplo, PR #88 y, para `evaluation`, PR #168) para los checks de GitHub Actions que deben marcarse como requeridos son los siguientes. Están todos marcados como requeridos, según la comprobación del 2026-12-09 con `gh api repos/<propietario>/<repositorio>/branches/<rama>/protection/required_status_checks`:

### En `staging` y en `main`

| Check | Workflow | Qué comprueba |
|---|---|---|
| `tests` | `.github/workflows/ci.yml` | Suite `pytest -rs` contra PostgreSQL 16 + pgvector |
| `ruff` | `.github/workflows/ci.yml` | `ruff check .` y `ruff format --check .` |
| `mypy` | `.github/workflows/ci.yml` | Tipado estricto con `mypy` |
| `gitleaks` | `.github/workflows/ci.yml` | Escaneo de secretos en todo el historial |
| `pip-audit` | `.github/workflows/ci.yml` | Vulnerabilidades en dependencias fijadas de `uv.lock` |
| `bandit` | `.github/workflows/ci.yml` | Análisis estático de seguridad en `src`, `scripts` y `migrations` |
| `sbom-licenses` | `.github/workflows/ci.yml` | Generación del SBOM CycloneDX y comprobación contra `license-policy.toml` |
| `evaluation` | `.github/workflows/ci.yml` | Solo en PRs. Si el PR toca una ruta evaluada, exige `eval/reports/pr.json`, comprueba que su huella corresponde al último commit del PR y aplica las tres reglas de regresión de [EVALUATION.md](EVALUATION.md), sección 6.3, frente a la línea base y los umbrales de la rama base (#143). Con la etiqueta `baseline-change`, que solo pone el humano, usa los del propio PR y muestra en su resumen qué cambia (#208) |
| `codeql (python)` | `.github/workflows/codeql.yml` | Análisis CodeQL de código Python (`security-extended`) |
| `codeql (actions)` | `.github/workflows/codeql.yml` | Análisis CodeQL de workflows de GitHub Actions (`security-extended`) |

### Adicional solo en `main`

| Check | Workflow | Qué comprueba |
|---|---|---|
| `source-branch` | `.github/workflows/branch-policy.yml` | Rechaza todo PR a `main` cuya rama de origen no sea `staging` del propio repositorio (artículo VIII) |

El check `evaluation` (artículo III) existe desde la Fase 4 (#143) y el humano lo marcó como requerido en `staging` y en `main` (comprobado el 2026-12-09, #145).

> [!NOTE]
> En los PRs también pueden aparecer checks externos no definidos en los workflows del repositorio (`CodeQL` de `github-advanced-security` y `Socket Security: ...` de `socket-security`); no forman parte de los checks requeridos de la Fase 2. Los agentes no modifican la protección de ramas ([AGENTS.md](../AGENTS.md)): el humano activa estos checks como requeridos en **Settings** → **Branches**.

## Aviso privado de vulnerabilidades

El aviso privado de vulnerabilidades (*private vulnerability reporting*) está activado. Estado comprobado el 2026-12-04 con la API de GitHub. Es el canal que indica [SECURITY.md](../SECURITY.md).

Se gestiona en **Settings** → **Advanced Security** → **Private vulnerability reporting**, según la documentación de GitHub «Configuring private vulnerability reporting for a repository» (`https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository`, consultada el 2026-12-04).

## Etiquetas de tipo

`feat`, `fix`, `docs`, `refactor`, `test` y `chore`. Cada issue lleva una.

## Plantillas

- **Issues:** formularios de tarea y de bug en `.github/ISSUE_TEMPLATE/`. Las issues en blanco están desactivadas.
- **PR:** `.github/pull_request_template.md`, con el checklist de la constitución.

## Milestones

| Fase | Milestone |
|---|---|
| F0 | [F0 Documentación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/1) |
| F1 | [F1 Desglose](https://github.com/RaulSantamaria1994/EasyOptics/milestone/2) |
| F2 | [F2 Cimientos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/3) |
| F3 | [F3 Ingesta](https://github.com/RaulSantamaria1994/EasyOptics/milestone/4) |
| F4 | [F4 Evaluación](https://github.com/RaulSantamaria1994/EasyOptics/milestone/5) |
| F5 | [F5 RAG de guías](https://github.com/RaulSantamaria1994/EasyOptics/milestone/6) |
| F6 | [F6 Catálogos](https://github.com/RaulSantamaria1994/EasyOptics/milestone/7) |
| F7 | [F7 Router](https://github.com/RaulSantamaria1994/EasyOptics/milestone/8) |
| F8 | [F8 Guardrails](https://github.com/RaulSantamaria1994/EasyOptics/milestone/9) |
| F9 | [F9 Observabilidad](https://github.com/RaulSantamaria1994/EasyOptics/milestone/10) |
