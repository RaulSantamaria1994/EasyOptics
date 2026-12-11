## Qué cambia

<!-- Resumen de los cambios. -->

## Por qué

<!-- Motivo y decisiones aprobadas en la issue. -->

## Issue

Closes #

## Requisitos cubiertos

<!-- IDs FR-, NFR-, SEC- o CMP- que este PR implementa o documenta. «Ninguno» si no aplica. -->

## Checklist de la constitución

<!-- Marca cada punto o explica por qué no aplica. -->

- [ ] **I. Finalidad prevista:** el cambio no altera la finalidad de `docs/INTENDED-PURPOSE.md`.
- [ ] **II. Fundamentación:** toda afirmación clínica lleva una cita verificable.
- [ ] **III. Evaluación primero:** si toca la recuperación, los prompts o los modelos, la evaluación pasa sin regresión (desde F4).
- [ ] **IV. SQL parametrizado:** no hay text-to-SQL libre ni SQL construido con cadenas.
- [ ] **V. Seguridad por diseño:** los documentos ingeridos y las salidas del LLM se tratan como no confiables.
- [ ] **VI. Privacidad:** no se guardan ni se registran datos personales ni de salud.
- [ ] **VII. Fuentes:** todo documento o dato nuevo tiene su entrada en el manifiesto y no se sube a git.
- [ ] **VIII. Humano en el bucle:** la spec está en la issue y el agente no ha fusionado ni ha hecho push a `main` ni a `staging`.
- [ ] **IX. Una issue, una rama, un PR:** la rama sigue el formato `número-tipo-descripcion`, la base del PR es `staging` y la fase es la actual. Si es el PR de `staging` a `main`, el humano lo ha pedido.
- [ ] **X. Arquitectura en capas:** se respetan las capas y no se añade nada innecesario (YAGNI).
- [ ] **XI. Calidad:** tests, tipado, lint y escaneo de seguridad en verde (desde F2).
- [ ] **XII. Independencia del agente:** las reglas propias del proyecto están en `AGENTS.md` y el ciclo sigue el paquete delivery-workflow.
- [ ] **XIII. Datos escalables:** los datos nuevos guardan fuente, versión, mercado y estado de revisión, y la ingesta es idempotente.
- [ ] **XIV. Nada inventado:** ningún dato, cifra, referencia legal, parámetro ni decisión carece de fuente o de confirmación humana.
- [ ] La documentación afectada está actualizada.
