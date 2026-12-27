# Cómo contribuir a EasyOptics

EasyOptics se construye con agentes de IA bajo supervisión humana. Estas normas valen igual para personas y agentes. Los agentes, además, siguen [AGENTS.md](AGENTS.md). Por encima de todo está la [constitución](docs/CONSTITUTION.md).

## Ramas de larga duración

| Rama | Papel | Quién fusiona en ella |
|---|---|---|
| `staging` | Rama de trabajo e integración y rama por defecto del repositorio. Todas las ramas de issue salen de aquí. | El humano, desde los PR de las tareas. |
| `main` | Versión estable. Solo recibe `staging`. | El humano, cuando decide pasar `staging` a `main`. |

```
staging ──┬──────────────┬──────────► (PR a main solo cuando el humano lo pide)
          └─ 12-feat-x ──┘ PR → staging
```

## Ciclo de una tarea

Los agentes llevan el ciclo con el paquete [delivery-workflow](https://github.com/venturars/delivery-workflow) en team mode (ver [AGENTS.md](AGENTS.md)).

1. **Issue.** Va al milestone de la fase actual y lleva la etiqueta de su tipo. La spec, el plan y las tareas van en la issue.
2. **Rama.** Se crea desde `staging` actualizada (ver la convención más abajo).
3. **PR en borrador.** Se abre al empezar, contra `staging` y con `Closes #<número>`.
4. **Commits.** Son pequeños y siguen Conventional Commits.
5. **Petición de revisión.** El PR sale de borrador con la plantilla rellena.
6. **Revisión y fusión.** Solo el humano fusiona, en `staging`. `staging` y `main` están protegidas: el PR es obligatorio y no se admite push directo.
7. **Paso a `main`.** Cuando el humano lo decide, se abre un PR de `staging` a `main` y lo fusiona el humano. Ninguna otra rama se fusiona en `main`.

Cada tarea tiene una issue, una rama y un PR, también los cambios no planificados. Las fases son secuenciales (ver [ROADMAP.md](ROADMAP.md)).

## Exclusiones locales de git

El repositorio no incluye `.gitignore`. Cada copia local configura sus exclusiones en `.git/info/exclude`, que git no versiona. Después de clonar, añade al final de ese archivo:

```gitignore
# Secretos
.env
.env.*
!.env.example

# Datos: solo el manifiesto entra en git; `data/traces/` queda fuera con el resto de `data/`
data/*
!data/sources.manifest.yaml

# Entornos virtuales
.venv/
venv/

# Cachés de Python y herramientas
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/

# Copia de trabajo de APM (delivery-workflow)
apm_modules/
```

La exclusión `data/*` cubre también `data/traces/`.

Comprueba que funciona: `git check-ignore -v .env data/prueba` debe mostrar las dos rutas, y `git check-ignore data/sources.manifest.yaml .env.example` no debe mostrar nada.

Como estas reglas no viajan con el repositorio, antes de cada commit revisa `git status` y añade los archivos por nombre. Nunca uses `git add -A` ni `git add .`.

Los cuadernos de `notebooks/` sí entran en git. Antes de cada commit, vacía las salidas de las celdas para que el texto de las preguntas no quede en el repositorio.

## Ramas

Formato: `<número de issue>-<tipo>-<descripción-corta>`, en inglés y en kebab-case.

| Tipo | Uso |
|---|---|
| `feat` | Funcionalidad nueva |
| `fix` | Corrección de un error |
| `docs` | Documentación |
| `refactor` | Cambio de código sin cambio de comportamiento |
| `test` | Tests y evaluación |
| `chore` | Herramientas, configuración y mantenimiento |

Ejemplos: `12-feat-pdf-loader`, `15-fix-range-parsing`, `9-docs-agents-contributing`.

## Commits

Los commits siguen [Conventional Commits](https://www.conventionalcommits.org/) y van en inglés:

```
<tipo>(<ámbito opcional>): <descripción en imperativo>

<cuerpo opcional: qué y por qué>

Refs #<número>
```

Ejemplos:

- `docs: add threat model`
- `feat(ingestion): skip unchanged sources by hash`
- `fix(catalog): reject ranges with zero step`

## Idiomas

- **En inglés:** títulos de issue, ramas, commits e identificadores de código.
- **En español:** la prosa de la documentación.

## Añadir un agente de IA nuevo

Solo se admiten los agentes que admite el paquete delivery-workflow: Claude Code, Cursor, Codex y opencode (artículo XII de la constitución).

1. Comprueba si el agente lee `AGENTS.md` de forma nativa. Si lo hace, no hace falta nada más.
2. Si no, crea su archivo de instrucciones (el adaptador) con una única remisión a `AGENTS.md`, usando la sintaxis de importación del agente si la tiene. El adaptador no lleva reglas propias, para que no se desincronice.
3. Añádelo a la tabla de abajo en la misma issue `docs`.

| Agente | Adaptador |
|---|---|
| Claude Code | `CLAUDE.md` (`@AGENTS.md`) |
| Cursor, Codex y opencode | Ninguno: leen `AGENTS.md` |

## Más información

- Estilo de código y de documentación: [docs/STYLE.md](docs/STYLE.md).
- Comandos: [docs/COMMANDS.md](docs/COMMANDS.md).
- Configuración de GitHub: [docs/GITHUB-SETTINGS.md](docs/GITHUB-SETTINGS.md).
