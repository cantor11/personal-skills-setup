# Configuración global de MCP

`python setup.py --full` reproduce la configuración compartida de los cinco clientes. Incluye los MCP complementarios de frontend en Codex y Antigravity. Si hay varios vaults con Local REST API, selecciona el correcto con `--obsidian-plugin-config`. El modo `--check` muestra los cambios previstos de skills y del perfil MCP, y deja la comprobación del servicio de Obsidian para la instalación.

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

`python setup.py --mcp` instala una copia compartida de los módulos incluidos en `mcp/` y registra los servidores en Codex y Antigravity. También puedes ejecutar el configurador por separado.

```sh
python configure_mcp.py
python configure_mcp.py --client claude --client opencode
python setup.py --home ./perfil-de-prueba --mcp --mcp-client all
```

| Cliente | Servidores registrados |
| --- | --- |
| Codex | `gemini-bridge`, `design-assets` |
| Antigravity / Gemini CLI | `codex-bridge`, `design-assets` |
| Claude Code / OpenCode | Ambos puentes y `design-assets` |

Usa `python configure_mcp.py --check` para ver los cambios previstos y agrega `--client` para seleccionar los mismos clientes que usaste al instalar. Cada cliente usa las rutas globales de la tabla de Obsidian. Si tu configuración contiene comentarios JSONC que el instalador no puede procesar, agrega las entradas stdio según esa tabla y usa como primer argumento la ruta del servidor instalado. Conserva las demás entradas MCP del cliente.

Los módulos se instalan en `~/.agents/.personal-skills-setup/mcp/` y funcionan directamente con Node. Los puentes usan las sesiones de las CLI de destino. Inicia sesión con `agy login` y `codex login` en el equipo donde vayas a delegar. Si el ejecutable de una CLI está fuera de `PATH` y de la ruta de instalación conocida, define `AGY_CLI_PATH` o `CODEX_CLI_PATH` en el entorno local del cliente. El modo predeterminado de Gemini es `plan` con sandbox terminal. Codex usa `read-only` para análisis, reanudación y revisión. El límite de delegación anidada por defecto es dos.

Para stdio, indica el ejecutable apropiado para el sistema, como `npx.cmd` en Windows o `npx` en macOS/Linux. Para Streamable HTTP usa `url` en Codex, Claude Code y OpenCode, `httpUrl` en Gemini CLI y `serverUrl` en Antigravity. En OpenCode, una entrada remota usa `type: "remote"`.

| Servidor | Configuración | Función |
| --- | --- | --- |
| `gemini-bridge` | `node` y `agent-bridge/gemini-bridge.mjs` | Cuota, modelos, delegación y reanudación en Antigravity |
| `codex-bridge` | `node` y `agent-bridge/codex-bridge.mjs` | Delegación, reanudación y revisión con Codex |
| `motion` | Streamable HTTP, `https://mcp.motion.dev` | Documentación y ejemplos de Motion |
| `shadcn` | `npx -y shadcn@4.24.1 mcp` | Componentes y registros según `components.json` del proyecto |
| `magicui` | `npx -y @magicuidesign/mcp@2.1.2` | Componentes del registro Magic UI |
| `undraw` | `npx -y @saastemly/undraw-mcp@1.0.0` | Catálogo de ilustraciones SVG y recolor |
| `design-assets` | `node` y `design-assets/server.mjs` | 3dicons, Open Peeps y registros de Motion Primitives, Magic UI y Aceternity UI |

`design-assets` incluye el índice de iconos y consulta fuentes públicas para recuperar PNG, SVG y datos de los registros. Al pedir un archivo, elige un destino nuevo dentro de una carpeta existente del workspace del MCP. Los servidores npm del perfil completo descargan su paquete en el primer arranque. La CLI `21st` se instala por separado. Referencias de [3dicons](https://github.com/realvjy/3dicons), [Open Peeps en DiceBear](https://www.dicebear.com/styles/open-peeps/), [shadcn](https://ui.shadcn.com/docs/mcp), [Magic UI](https://magicui.design/docs/mcp), [unDraw MCP](https://www.npmjs.com/package/@saastemly/undraw-mcp), [Antigravity CLI](https://antigravity.google/docs/cli/headless/) y [Codex CLI](https://learn.chatgpt.com/docs/cli/reference).
