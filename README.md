# Skills globales compartidas

Instala una biblioteca común para Codex, Claude Code, OpenCode y Gemini/Antigravity. `skills.lock.json` fija el repositorio, el commit completo y la carpeta de cada skill. `AGENTS.md` contiene las instrucciones maestras portables.

## Pedir la instalación a un agente

> Instala mi entorno global desde https://github.com/cantor11/personal-skills-setup y verifica que quede listo.

El repositorio incluye esa instrucción en `AGENTS.md`. La entrada completa es `python setup.py --full`. Usa Git, Python 3.11 o posterior y Node.js 22 o posterior con npm. Conecta las skills y el Markdown maestro, configura los puentes y `design-assets` para los clientes correspondientes y añade Motion, shadcn, Magic UI y unDraw en Codex y Antigravity. También configura Obsidian si el vault local tiene Local REST API activo. Si el plugin aún no está disponible, el instalador informa el pendiente y puedes volver a ejecutar el mismo comando cuando esté listo.

Instala los clientes y sus CLIs desde sus fuentes oficiales e inicia sesión localmente. Para replicar también la CLI `21st`, usa `npm install -g @21st-dev/cli@1.19.6`. Los vaults, plugins privados, preferencias particulares y credenciales se recuperan en el equipo de destino. [Guía de MCPs](MCP.md)

## Instalar o actualizar

Necesitas Git y Python 3.10 o posterior. Usa `py -3` en Windows si tu instalación registra `py` en lugar de `python`.

```sh
git clone https://github.com/cantor11/personal-skills-setup.git
cd personal-skills-setup
python setup.py
```

Para actualizar, ejecuta `git pull --ff-only` y vuelve a ejecutar `python setup.py`. El setup descarga las revisiones fijadas en un directorio temporal, comprueba cada `SKILL.md` y conserva los recursos de su carpeta. La instalación se limita a copiar esos archivos y conectar las rutas de los agentes. Una segunda ejecución con el mismo catálogo reutiliza las instalaciones válidas y evita descargar los repositorios otra vez.

```sh
python setup.py --check
python setup.py --verify-catalog
python setup.py --home ./perfil-de-prueba
```

`--check` inspecciona el perfil sin escribir ni descargar. `--verify-catalog` vuelve a obtener las revisiones fijadas y detecta nombres, descripciones o cuerpos repetidos. `--home` prueba el instalador en un perfil aislado e ignora las rutas globales personalizadas del entorno.

## Conectar cada agente

| Agente | Markdown global | Descubrimiento de skills |
| --- | --- | --- |
| Codex | `$CODEX_HOME/AGENTS.md`, por defecto `~/.codex/AGENTS.md` | `~/.agents/skills/` |
| Claude Code | `$CLAUDE_CONFIG_DIR/CLAUDE.md`, por defecto `~/.claude/CLAUDE.md` | `~/.claude/skills/` |
| OpenCode | `~/.config/opencode/AGENTS.md`, o bajo `$XDG_CONFIG_HOME` | `~/.config/opencode/skills/` y la ruta compartida |
| Gemini CLI / Antigravity CLI | `~/.gemini/GEMINI.md` | `~/.gemini/skills/` |
| Antigravity App / IDE | `~/.gemini/GEMINI.md` | `~/.gemini/config/skills/` y, en el App, la ruta compartida |

El setup conecta los Markdown nuevos a `~/.agents/AGENTS.md`, con enlaces duros en Windows y simbólicos en macOS/Linux. Si el sistema de archivos impide crear un enlace, escribe una referencia explícita a la ruta maestra. Los alias de las skills son junctions en Windows y enlaces simbólicos en macOS/Linux. Vuelve a abrir el agente para recargar instrucciones y skills. Un `AGENTS.override.md` de Codex tiene precedencia sobre el enlace.

En una instalación existente, el setup conserva tus Markdown y las carpetas de skills independientes. Si quieres que el Markdown maestro de este repositorio sustituya los Markdown globales, revisa sus diferencias y ejecuta `python setup.py --adopt-rules`. El instalador respalda los archivos de reglas reemplazados en `~/.agents/.personal-skills-setup/backups/`. También puedes combinar tus reglas en `~/.agents/AGENTS.md` y usar un enlace al archivo desde cada una de las rutas de la tabla. Claude Code admite `@~/.agents/AGENTS.md`, y Gemini CLI admite `@../.agents/AGENTS.md` desde `~/.gemini/GEMINI.md`.

Si ya tienes una carpeta de skills independiente, compara cada skill por nombre y propósito, mueve únicamente las seleccionadas a la maestra y renombra la carpeta anterior como respaldo fuera de las rutas de descubrimiento. Ejecuta el setup otra vez para que cree el alias. Las skills que ya existen en la maestra, incluso en colecciones anidadas, se conservan. Las que el setup instaló y luego retiró el catálogo se guardan fuera de la biblioteca activa. Si editas una skill instalada, el setup conserva tu versión y avisa si impide aplicar el catálogo.

Consulta la documentación de [Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [Claude Code](https://code.claude.com/docs/en/memory), [OpenCode](https://opencode.ai/docs/skills/), [Gemini CLI](https://geminicli.com/docs/cli/gemini-md/) y [Antigravity](https://antigravity.google/docs/skills/).

## MCPs de Obsidian, Gemini y frontend

Para instalar las skills y registrar los puentes y `design-assets` en Codex y Antigravity, usa Python 3.11 o posterior y Node.js 22 o posterior.

```sh
python setup.py --mcp
```

En un perfil que ya tiene las skills, `python configure_mcp.py` instala únicamente esos MCPs. Puedes elegir Claude Code, OpenCode o Gemini CLI con `--client claude`, `--client opencode` o `--client gemini`. La opción `--client all` registra los cinco clientes.

Con Obsidian y el plugin Local REST API activos, ejecuta `python configure_obsidian.py` con Python 3.11 o posterior. El configurador prueba el MCP por HTTPS antes de conectar los agentes. La [guía de MCPs](MCP.md) documenta la configuración local, la prueba de solo lectura y las herramientas de orquestación y frontend.

## Alcance del catálogo

La selección inicial parte de la biblioteca compartida de usuario. Los upstreams quedan referenciados en el manifiesto y conservan sus licencias. Las skills propias de plugins, las integraciones ligadas a una cuenta, el material local o sincronizado sin origen público verificable y los ajustes de cada máquina se recuperan desde sus canales originales. Algunas skills requieren su CLI, plugin, API o conector en el momento de usarlas.

El catálogo elige una edición por ID y elimina copias de distintas plataformas de una misma fuente. También evita solapamientos confirmados, como las variantes de Obsidian, las guías de React de Vercel replicadas en colecciones generales y las variantes de instalación de Claude Mem o Ponytail. Motion se instala una sola vez con el ID oficial `animate`. `animejs` cubre su API y motor específicos. `bundled/` contiene las guías de orquestación y de los registros elegidos. Consulta la [guía de mantenimiento](MANTENIMIENTO.md) para actualizar, revisar y publicar el catálogo.
