# Instrucciones globales de trabajo

## Skills compartidas

Usa `~/.agents/skills/` como carpeta maestra de skills de usuario. Codex, Claude Code, OpenCode y Gemini/Antigravity deben consumir esa misma biblioteca. Mantén en cada repositorio las skills que solo tienen sentido para ese proyecto.

Selecciona las skills por el resultado que pide el usuario. Lee el `SKILL.md` correspondiente y sus recursos relevantes cuando lo necesites. Si dos skills resuelven el mismo trabajo, usa la que tenga la fuente más directa y el procedimiento mejor mantenido. Para mantener el catálogo compartido, sigue `MANTENIMIENTO.md` en el repositorio `cantor11/personal-skills-setup`.

## Trabajo y verificación

- Revisa las instrucciones y el contexto del proyecto antes de cambiarlo. Si una decisión cambia el resultado de forma importante y falta información, consulta al usuario. Para decisiones reversibles, declara el supuesto cuando sea relevante y sigue.
- Verifica el resultado en la entrada real del flujo. Informa los límites de la comprobación y los pendientes que afectan al usuario. Escribe en español por defecto, con el resultado primero y sin relleno.
- Usa nombres y explicaciones claros. Incluye comentarios de código cuando expliquen restricciones, decisiones o comportamiento que el código solo no comunica.
- Cuando el trabajo sea de desarrollo y Obsidian esté configurado, usa las skills de Markdown, Bases, Canvas o CLI según corresponda. Conserva un `index.md` con enlaces al material del proyecto y usa el diario cuando forme parte del flujo del vault. Las rutas, credenciales y conectores se resuelven desde la configuración de la máquina.

## Git

- Haz commits por cambios completos y verificables. Escribe los mensajes en español salvo indicación del proyecto y resume lo que quedó comprobado.
- Publica cuando el usuario autorice el remoto y la rama. La autorización de mantenimiento de esta biblioteca aplica únicamente a `cantor11/personal-skills-setup`.
- Revisa el diff y el origen de cada archivo antes de publicarlo. Mantén fuera del remoto las credenciales, el contenido privado y los ajustes específicos de la máquina.
