# Nombre del proyecto

<!-- Una o dos frases: qué hace el repo, para quién y cómo se lanza (CLI, notebooks, UI). Patrón: github.com/sergiocortessat/job-helper -->

## Requisitos

<!-- Herramientas y versiones mínimas. Enlaza instalación oficial (uv, Node, Docker…). Indica si hace falta un navegador, API keys o servicios locales. -->

## Arranque

<!-- Pasos numerados de puesta en marcha. Usa ### 1., ### 2., … como en el README de referencia. -->

### 1. Entorno de desarrollo

```bash
<!-- Comando de instalación de dependencias del manifiesto (p. ej. uv sync, npm ci). -->
```

### 2. Servicios locales

```bash
<!-- Si aplica: docker compose up -d u otro servicio; puerto en localhost y volumen de datos. -->
```

<!-- Comandos para descargar modelos, migrar BD, etc., si el proyecto lo necesita. -->

### 3. Variables de entorno

```bash
cp .env.example .env
```

| Variable | Valor de ejemplo | Para qué |
| --- | --- | --- |
| <!-- Nombre | ejemplo | una línea por variable relevante. --> |

<!-- Explica prioridad: .env vs entorno del proceso; que .env no va a git. Avisos en blockquote si hay telemetría o datos personales en la nube. -->

### 4. Configuración del proyecto

```bash
<!-- cp de plantillas a rutas locales ignoradas por git (config/, data/, etc.). -->
```

<!-- Pasos manuales (login en un navegador, permisos, CHROME_CDP_URL…). Tabla de variables opcionales del script de arranque si aplica. Uso diario: enlaza docs/USAGE.md y docs/COMMANDS.md si existen. -->

## Cuando algo falla

| Código | Qué hacer |
| --- | --- |
| <!-- CÓDIGO | acción breve; enlaza docs/USAGE.md#errores para la lista completa. --> |

## Documentación

<!-- Lista con guiones y enlaces relativos; una línea de propósito por documento. -->

- [`docs/CONSTITUTION.md`](docs/CONSTITUTION.md): objetivo, alcance, principios y datos personales.
- [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md): cómo proponer cambios.
- [`AGENTS.md`](AGENTS.md): reglas para agentes de IA.
<!-- Añade CONFIGURATION, USAGE, COMMANDS, ARCHITECTURE, STYLE, etc. según existan o vayan a crearse con otras skills. -->

## Desarrollo con agentes

<!-- AGENTS.md, paquete en apm.yml (p. ej. venturars/delivery-workflow), /delivery-workflow, rama de integración (staging) y docs/COMMANDS.md#calidad. -->