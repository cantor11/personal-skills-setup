# Instrucciones globales de trabajo

## Instalar este entorno

Cuando el usuario pida instalar, configurar, restaurar o actualizar el entorno desde `cantor11/personal-skills-setup`, clona el repositorio o actualiza un checkout limpio con `git pull --ff-only`. Desde el checkout ejecuta `python setup.py --full --check` y después `python setup.py --full`. Repite el chequeo y confirma el estado de las skills, las reglas maestras y los MCPs. Si Obsidian queda pendiente, informa qué requisito local falta. Conserva las reglas y configuraciones existentes y usa las sesiones locales de Codex y Antigravity para los puentes.

## Skills compartidas

Usa `~/.agents/skills/` como carpeta maestra de skills de usuario. Codex, Claude Code, OpenCode y Gemini/Antigravity deben consumir esa misma biblioteca. Mantén en cada repositorio las skills que solo tienen sentido para ese proyecto.

Selecciona las skills por el resultado que pide el usuario. Lee el `SKILL.md` correspondiente y sus recursos relevantes cuando lo necesites. Si dos skills resuelven el mismo trabajo, usa la que tenga la fuente más directa y el procedimiento mejor mantenido. Para mantener el catálogo compartido, sigue `MANTENIMIENTO.md` en el repositorio `cantor11/personal-skills-setup`.

## Orquestación bidireccional entre Codex y Gemini (Antigravity)

- Usa `gemini-codex-orchestrator` y el MCP `gemini-bridge` cuando convenga delegar a Antigravity por sus fortalezas en diseño UI/UX móvil, crítica multimodal, investigación o planificación, o para balancear cuota. Usa `codex-bridge` para el regreso a Codex si está disponible.
- Consulta `gemini_usage` antes de delegaciones pesadas. Usa `gemini_models` para verificar la oferta activa de Gemini y Claude, y elige el modelo y `effort` mínimos necesarios. Ejecuta `gemini_delegate` para una tarea nueva y `gemini_resume` para continuar una sesión existente.

## Recursos frontend

- **Animaciones.** Usa el MCP `motion` (`https://mcp.motion.dev`) y la skill oficial `animate` (carpeta `motion-animate` en instalaciones anteriores) para CSS y Motion. Usa `animejs` para Anime.js y `@motion-primitives` mediante `design-assets` o `shadcn` para componentes publicados.
- **Iconos e ilustraciones.** Usa `design-assets` para 3dicons (`search_3dicons`, `get_3dicon`) y Open Peeps (`openpeeps_options`, `openpeeps_generate`). Usa `undraw` para ilustraciones SVG con recolor de marca.
- **Componentes.** Usa `magicui`, `shadcn` o `design-assets` (`search_ui_registry`, `get_ui_registry_component`) para Aceternity UI, Motion Primitives y Magic UI. Selecciona `magic-ui`, `aceternity-ui`, `21st` o `design-assets-and-registries` según el registro y el resultado de trabajo.

## Obsidian

- Usa el MCP `obsidian` para solicitudes sobre el vault y cuando un trabajo de desarrollo, arquitectura, refactorización o mantenimiento se beneficie de consultar decisiones o notas del proyecto. Empieza con una búsqueda o lectura acotada. Usa las skills `obsidian-markdown`, `obsidian-bases`, `json-canvas` y `obsidian-cli` según el formato y la operación.
- Vincula cambios relevantes en el `index.md` del proyecto o en el diario si el vault ya usa ese flujo y el usuario autorizó la escritura. En tareas aisladas que no requieren contexto del vault, trabaja con el contexto del proyecto.
- Descubre las herramientas desde el servidor `obsidian` del agente activo. Si el MCP está desconectado, comprueba primero que Obsidian y Local REST API estén activos. Usa la CLI oficial si está disponible y aclara el fallo del MCP si afecta al resultado. Mantén rutas de vault, certificados y credenciales en la configuración local.

## Trabajo y verificación

- Revisa las instrucciones y el contexto del proyecto antes de cambiarlo. Si una decisión cambia el resultado de forma importante y falta información, consulta al usuario. Para decisiones reversibles, declara el supuesto cuando sea relevante y sigue.
- Verifica el resultado en la entrada real del flujo. Informa los límites de la comprobación y los pendientes que afectan al usuario. Escribe en español por defecto, con el resultado primero y sin relleno.
- Usa nombres y explicaciones claros. Incluye comentarios de código cuando expliquen restricciones, decisiones o comportamiento que el código solo no comunica.

## Git

- Haz commits por cambios completos y verificables. Escribe los mensajes en español salvo indicación del proyecto y resume lo que quedó comprobado.
- Publica cuando el usuario autorice el remoto y la rama. La autorización de mantenimiento de esta biblioteca aplica únicamente a `cantor11/personal-skills-setup`.
- Revisa el diff y el origen de cada archivo antes de publicarlo. Mantén fuera del remoto las credenciales, el contenido privado y los ajustes específicos de la máquina.
