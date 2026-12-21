---
name: gemini-codex-orchestrator
description: Divide work between Codex and Antigravity through the configured local agent bridges, or resume a delegated session with the right model and effort.
---

# Delegación entre Codex y Antigravity

1. Aísla una tarea con entregable, contexto mínimo y criterios de verificación. Coordina las escrituras para que un solo agente edite cada archivo a la vez.
2. Desde Codex, consulta `gemini_usage` antes de una delegación pesada y `gemini_models` para ver los modelos disponibles. Usa la opción de menor esfuerzo que pueda completar el trabajo. Desde Antigravity, descubre las herramientas del MCP `codex-bridge` antes de elegir la dirección inversa.
3. Inicia con `gemini_delegate` y conserva el identificador de sesión para `gemini_resume`. Transmite solo información necesaria y autorizada. Aplica las restricciones del usuario a la tarea delegada.
4. Verifica los archivos, fuentes y resultados que devolvió el agente antes de integrarlos. Si el puente no está disponible, completa las partes posibles desde la sesión activa.
