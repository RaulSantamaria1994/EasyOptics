# Cómo contribuir a EasyOptics

EasyOptics se construye con agentes de IA bajo supervisión humana. Estas normas valen igual para personas y agentes. Los agentes, además, siguen [AGENTS.md](AGENTS.md). Por encima de todo está la [constitución](docs/CONSTITUTION.md).

## Ciclo de una tarea

1. **Issue.** Se abre con una de las plantillas: tarea o bug. Va al milestone de la fase actual y lleva la etiqueta de su tipo. La descripción es la spec: objetivo, alcance, criterios de aceptación y lo que queda fuera.
2. **Rama.** Se crea desde `main` actualizado (ver la convención más abajo).
3. **Plan.** Se publica como comentario en la issue. El trabajo no empieza hasta que el humano da el visto bueno.
4. **Commits.** Son pequeños y siguen Conventional Commits.
5. **PR en borrador.** Se abre con `Closes #<número>` y la plantilla rellena.
6. **Revisión y fusión.** Solo el humano fusiona. `main` está protegida: el PR es obligatorio y no se admite push directo.

Cada tarea tiene una issue, una rama y un PR, también los cambios no planificados. Las fases son secuenciales (ver [ROADMAP.md](ROADMAP.md)).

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

1. Comprueba si el agente lee `AGENTS.md` de forma nativa. Si lo hace, no hace falta nada más.
2. Si no, crea su archivo de instrucciones (el adaptador) con una única remisión a `AGENTS.md`, usando la sintaxis de importación del agente si la tiene. El adaptador no lleva reglas propias, para que no se desincronice.
3. Añádelo a la tabla de abajo en la misma issue `docs`.

| Agente | Adaptador |
|---|---|
| Claude Code | `CLAUDE.md` (`@AGENTS.md`) |
| Gemini CLI | `GEMINI.md` (`@./AGENTS.md`) |
| GitHub Copilot | `.github/copilot-instructions.md` |

## Más información

- Estilo de código y de documentación: [docs/STYLE.md](docs/STYLE.md).
- Comandos: [docs/COMMANDS.md](docs/COMMANDS.md).
- Configuración de GitHub: [docs/GITHUB-SETTINGS.md](docs/GITHUB-SETTINGS.md).
