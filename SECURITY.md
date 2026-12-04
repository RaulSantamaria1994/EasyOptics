# Política de seguridad

## Cómo informar de una vulnerabilidad

No abras una issue pública ni un PR para informar de una vulnerabilidad. Usa el aviso privado de vulnerabilidades de GitHub, que está activado en este repositorio:

1. En la página principal del repositorio, abre la pestaña **Security and quality**.
2. Pulsa **Report a vulnerability**.
3. Rellena el formulario y pulsa **Submit report**.

Los pasos siguen la documentación de GitHub «Privately reporting a security vulnerability» (`https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability`, consultada el 2026-12-04).

## Qué incluir

- Qué parte del proyecto está afectada: archivo, módulo, endpoint o flujo de trabajo de la CI.
- Cómo reproducir el problema, paso a paso.
- Qué impacto tiene, según tu análisis.

**No incluyas** datos de pacientes, datos personales reales ni secretos reales (claves, tokens o el contenido de un `.env`). Si hacen falta para reproducir el problema, usa datos inventados.

## Alcance

**Dentro del alcance:**

- El código, la configuración, la CI y la documentación de este repositorio.
- Fallos de seguridad propios de un asistente con LLM, como la inyección de prompt, la fuga del prompt del sistema o la salida de datos personales. El [modelo de amenazas](docs/security/THREAT-MODEL.md) los describe.

**Fuera del alcance:**

- Vulnerabilidades de servicios de terceros, como el proveedor de LLM o GitHub. Infórmalas a su responsable.
- Respuestas incorrectas sin impacto de seguridad. Para eso, abre una issue de bug.

## Versiones soportadas

Todavía no hay ninguna versión publicada. Las correcciones se hacen sobre la rama `staging`, siguiendo el proceso de [CONTRIBUTING.md](CONTRIBUTING.md).

## Respuesta

EasyOptics es un proyecto personal con un único mantenedor. Los avisos se atienden en cuanto es posible, sin un plazo comprometido.
