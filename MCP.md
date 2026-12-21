# Configuración global de MCP

## Obsidian

1. Abre el vault en Obsidian y activa Local REST API. Usa su servidor HTTPS local con MCP. El transportador lee la clave de API y el certificado público desde la configuración del plugin. La conexión HTTPS confía específicamente en ese certificado, comprueba el nombre del host y restringe el destino a `127.0.0.1`. [Plugin Local REST API](https://github.com/coddingtonbear/obsidian-local-rest-api)
2. Con Python 3.11 o posterior, ejecuta `python configure_obsidian.py`. Si hay varios vaults activos, pásale `--plugin-config` con la ruta local al `data.json` de Local REST API del vault deseado. Usa `--home` para probar las configuraciones en un perfil aislado.
3. Abre una sesión nueva en cada agente. Comprueba que aparezca `obsidian` y prueba una búsqueda o listado acotado autorizado. `python obsidian_stdio.py --probe` comprueba TLS, inicializa MCP, descubre herramientas y, con el esquema compatible, hace una llamada de solo lectura sin mostrar datos del vault.

El configurador registra un único servidor `obsidian` por cliente, mediante stdio. La clave y el certificado del vault se leen desde el plugin al arrancar el servidor. Conserva los archivos de configuración del vault y de los agentes en la máquina.

| Cliente | Archivo de usuario | Forma de la entrada `obsidian` |
| --- | --- | --- |
| Codex | `~/.codex/config.toml` o `$CODEX_HOME/config.toml` | Tabla `[mcp_servers.obsidian]` con `command` y `args` |
| Claude Code | `~/.claude.json` | `mcpServers` con `type: "stdio"`, `command` y `args` |
| OpenCode | `~/.config/opencode/opencode.json` o `.jsonc` | `mcp` con `type: "local"`, `command` como lista y `enabled: true` |
| Gemini CLI | `~/.gemini/settings.json` | `mcpServers` con `command` y `args` |
| Antigravity App, CLI e IDE | `~/.gemini/config/mcp_config.json` | `mcpServers` con `command` y `args` |

Si el archivo usa una variante con comentarios que el configurador no procesa, combina la entrada de forma manual con el esquema de la tabla. Usa como `command` el ejecutable de Python y como primer argumento la ruta absoluta a `obsidian_stdio.py`. Confirma que el `AGENTS.md` maestro se cargue según la guía del README. Referencias de [Codex](https://learn.chatgpt.com/docs/extend/mcp), [Claude Code](https://code.claude.com/docs/en/mcp), [OpenCode](https://opencode.ai/docs/mcp-servers/), [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) y [Antigravity](https://antigravity.google/docs/mcp/).

## Orquestación y frontend

Para stdio, indica el ejecutable apropiado para el sistema, como `npx.cmd` en Windows o `npx` en macOS/Linux. Para Streamable HTTP usa `url` en Codex, Claude Code y OpenCode, `httpUrl` en Gemini CLI y `serverUrl` en Antigravity. En OpenCode, una entrada remota usa `type: "remote"`.

| Servidor | Configuración | Función |
| --- | --- | --- |
| `gemini-bridge` | `node` y el script local `~/.agents/mcp-servers/agent-bridge/gemini-bridge.mjs` en Codex | Cuota, modelos, delegación y reanudación en Antigravity |
| `codex-bridge` | `node` y `~/.agents/mcp-servers/agent-bridge/codex-bridge.mjs` en Antigravity | Delegación desde Antigravity hacia Codex |
| `motion` | Streamable HTTP, `https://mcp.motion.dev` | Documentación y ejemplos de Motion |
| `shadcn` | `npx -y shadcn@latest mcp` | Componentes y registros según `components.json` del proyecto |
| `magicui` | `npx -y @magicuidesign/mcp@latest` | Componentes del registro Magic UI |
| `undraw` | `npx -y @saastemly/undraw-mcp` | Catálogo de ilustraciones SVG y recolor |
| `design-assets` | `node` y `~/.agents/mcp-servers/design-assets/server.mjs` | 3dicons, Open Peeps y registros de Motion Primitives, Magic UI y Aceternity UI |

Los puentes y `design-assets` usan módulos locales de la estación. En otro equipo restaura sus carpetas completas desde tu copia local, incluidas las dependencias y el catálogo que acompaña a `design-assets`. Inicia sesión en Codex y Antigravity con sus CLIs para habilitar los puentes. Para reproducir el acceso a los registros sin `design-assets`, configura los registros habilitados en el `components.json` del proyecto y usa el MCP `shadcn`. `21st` es una CLI aparte. Consulta [Motion](https://github.com/motiondivision/ai-kit), [shadcn](https://ui.shadcn.com/docs/mcp), [Magic UI](https://magicui.design/docs/mcp) y [21st](https://github.com/21st-dev/cli).
